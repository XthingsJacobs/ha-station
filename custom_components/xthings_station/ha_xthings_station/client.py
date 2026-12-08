"""Xthings Station cloud API client."""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path
from typing import Any

import aiohttp
import jwt

from .const import (
    API_BASE_URL,
    API_BIND,
    API_BRITE_BRIGHTNESS,
    API_BRITE_COLOR,
    API_BRITE_OFF,
    API_BRITE_ON,
    API_DEVICE_FRP,
    API_DEVICE_STATUS,
    API_IOT_AUTHORIZE,
    API_DEVICES,
    DEVICE_API_CLOUD_ROOT,
    DEVICE_TOKEN_URL,
    API_LOCK_LOCK,
    API_LOCK_UNLOCK,
    API_LOGIN,
    API_PLUG_OFF,
    API_PLUG_ON,
    API_REFRESH_TOKEN,
    API_SSO_EXCHANGE,
    API_SWITCH_BRIGHTNESS,
    API_SWITCH_OFF,
    API_SWITCH_ON,
    API_UNBIND,
    AUTH_ERROR_CODES,
)
from .exceptions import XthingsCloudApiError, XthingsCloudAuthError
from .frp import async_ensure_frpc, build_frpc_toml

_LOGGER = logging.getLogger(__name__)
_SENSITIVE_KEYS = {
    "password",
    "token",
    "refresh_token",
    "x-token",
    "ticket",
    "nonce",
    "auth_token",
    "metadatas_jwt",
    "username",
    "clientid",
}


def _redact_sensitive(value: Any) -> Any:
    """Redact credentials before writing request data to logs."""
    if isinstance(value, dict):
        return {
            key: "<redacted>" if key in _SENSITIVE_KEYS else _redact_sensitive(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_sensitive(item) for item in value]
    return value


class XthingsStationApiClient:
    """Async client for Xthings Station cloud APIs.

    Args:
        session: aiohttp.ClientSession instance (injected, not created internally).
        token: Optional pre-existing auth token.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token: str | None = None,
        device_token: str | None = None,
        device_api_url: str | None = None,
    ) -> None:
        self._session = session
        self._token = token
        self._device_token = device_token
        self._device_api_url = device_api_url

    @property
    def token(self) -> str | None:
        """Return current auth token."""
        return self._token

    @token.setter
    def token(self, value: str | None) -> None:
        """Set auth token."""
        self._token = value

    @property
    def device_token(self) -> str | None:
        """Return the current device token."""
        return self._device_token

    @property
    def device_api_url(self) -> str | None:
        """Return the device API base URL."""
        return self._device_api_url

    def _headers(self) -> dict[str, str]:
        """Build request headers with auth token."""
        headers = {"Content-Type": "application/json"}
        if self._token:
            headers["x-token"] = self._token
        return headers

    def _device_headers(self) -> dict[str, str]:
        """Build request headers with the device token."""
        headers = {"Content-Type": "application/json"}
        if self._device_token:
            headers["x-token"] = self._device_token
        return headers

    async def _request(
        self,
        url: str,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Send POST request and parse response.

        Xthings API always uses POST and returns {"code": int, "data": ...}.
        Success is indicated by code=200 in the response body (not HTTP status).
        """
        if headers is None:
            headers = self._headers()

        _LOGGER.debug("Request: POST %s, body=%s", url, _redact_sensitive(json))

        try:
            resp = await self._session.request("POST", url, json=json, headers=headers)
            resp.raise_for_status()
            result = await resp.json()
        except aiohttp.ClientError as err:
            raise XthingsCloudApiError(f"Request failed: {err}") from err

        code = result.get("code")
        data = result.get("data", {})

        _LOGGER.debug(
            "Response: POST %s, code=%s, body=%s",
            url,
            code,
            _redact_sensitive(result),
        )

        if code == 200:
            return data

        if code in AUTH_ERROR_CODES:
            raise XthingsCloudAuthError(f"Auth failed (code={code})", code=code)

        raise XthingsCloudApiError(f"API error (code={code})", code=code)

    async def _device_request(
        self, cloud_url: str, json: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Send a device API request using the device token and base URL."""
        if not self._device_token or not self._device_api_url:
            raise XthingsCloudApiError("Device token is not available")
        path = cloud_url.removeprefix(DEVICE_API_CLOUD_ROOT)
        url = f"{self._device_api_url.rstrip('/')}{path}"
        return await self._request(url, json=json, headers=self._device_headers())

    # ---- Auth ----

    def is_token_expired(self) -> bool:
        """Check if the current token is expired or about to expire (within 60s)."""
        if not self._token:
            return True
        try:
            payload = jwt.decode(self._token, options={"verify_signature": False})
            return payload.get("exp", 0) < time.time() + 60
        except jwt.DecodeError:
            return True

    async def async_get_device_token(
        self,
        uuid: str,
        version: str,
        model: str,
    ) -> dict[str, Any]:
        """Obtain a device token from the current user token."""
        if not self._token:
            raise XthingsCloudAuthError("User token is not available")
        data = await self._request(
            DEVICE_TOKEN_URL,
            json={"uuid": uuid, "version": version, "model": model},
            headers=self._headers(),
        )
        device_token = data.get("token")
        urls = data.get("urls", {})
        device_api_url = urls.get("default")
        if not device_token or not device_api_url:
            raise XthingsCloudApiError("Device token response is incomplete")
        self._device_token = device_token
        self._device_api_url = device_api_url
        return {
            "device_token": self._device_token,
            "device_api_url": self._device_api_url,
            "device_token_expires_in": data.get("expires_in"),
            "device_token_expires_out": data.get("expires_out"),
        }

    async def async_login(
        self,
        email: str,
        password: str,
        client_id: str | None = None,
        device_uuid: str | None = None,
        device_version: str = "",
        device_model: str = "",
    ) -> dict[str, Any]:
        """Login and obtain token.

        Returns {"token": str, "refresh_token": str, "client_id": str, "user_id": str} on success.
        """
        payload: dict[str, Any] = {"email": email, "password": password}
        if client_id:
            payload["client_id"] = client_id

        data = await self._request(
            API_LOGIN,
            json=payload,
            headers={"Content-Type": "application/json"},
        )

        self._token = data["token"]
        result = {
            "token": data["token"],
            "refresh_token": data.get("refresh_token", ""),
            "client_id": data.get("client_id", ""),
            "user_id": data["user_id"],
        }
        if device_uuid and device_model:
            result.update(
                await self.async_get_device_token(
                    device_uuid, device_version, device_model
                )
            )
        return result

    async def async_refresh_token(
        self,
        refresh_token: str,
        device_uuid: str | None = None,
        device_version: str = "",
        device_model: str = "",
    ) -> dict[str, Any]:
        """Refresh auth token using refresh_token."""
        data = await self._request(
            API_REFRESH_TOKEN,
            json={"refresh_token": refresh_token},
            headers={"Content-Type": "application/json"},
        )
        self._token = data["token"]
        result = {
            "token": data["token"],
            "refresh_token": data.get("refresh_token", ""),
        }
        if device_uuid and device_model:
            result.update(
                await self.async_get_device_token(
                    device_uuid, device_version, device_model
                )
            )
        return result

    async def async_exchange_sso_code(
        self, code: str, instance_id: str
    ) -> dict[str, Any]:
        """Exchange a one-time Cloud SSO code for the bound user."""
        return await self._request(
            API_SSO_EXCHANGE,
            json={"code": code, "instance_id": instance_id},
        )

    # ---- Devices ----

    async def async_get_devices(self) -> list[dict[str, Any]]:
        """Get device list."""
        data = await self._device_request(API_DEVICES)
        return data.get("devices", [])

    async def async_get_device_status(self, device_id: str) -> dict[str, Any]:
        """Get single device status."""
        return await self._device_request(API_DEVICE_STATUS, json={"id": device_id})

    # ---- Switch ----

    async def async_switch_on(self, device_id: str) -> dict[str, Any]:
        """Turn on switch."""
        return await self._device_request(API_SWITCH_ON, json={"uuid": device_id})

    async def async_switch_off(self, device_id: str) -> dict[str, Any]:
        """Turn off switch."""
        return await self._device_request(API_SWITCH_OFF, json={"uuid": device_id})

    async def async_switch_brightness(
        self, device_id: str, brightness: int
    ) -> dict[str, Any]:
        """Set switch brightness (0-100)."""
        return await self._device_request(
            API_SWITCH_BRIGHTNESS, json={"uuid": device_id, "brightness": brightness}
        )

    # ---- Plug ----

    async def async_plug_on(self, device_id: str) -> dict[str, Any]:
        """Turn on plug."""
        return await self._device_request(API_PLUG_ON, json={"uuid": device_id})

    async def async_plug_off(self, device_id: str) -> dict[str, Any]:
        """Turn off plug."""
        return await self._device_request(API_PLUG_OFF, json={"uuid": device_id})

    # ---- Light (Brite) ----

    async def async_brite_on(self, device_id: str) -> dict[str, Any]:
        """Turn on light."""
        return await self._device_request(API_BRITE_ON, json={"uuid": device_id})

    async def async_brite_off(self, device_id: str) -> dict[str, Any]:
        """Turn off light."""
        return await self._device_request(API_BRITE_OFF, json={"uuid": device_id})

    async def async_brite_brightness(
        self, device_id: str, brightness: int
    ) -> dict[str, Any]:
        """Set light brightness (0-100)."""
        return await self._device_request(
            API_BRITE_BRIGHTNESS, json={"uuid": device_id, "brightness": brightness}
        )

    async def async_brite_color(
        self, device_id: str, color: dict[str, Any]
    ) -> dict[str, Any]:
        """Set light color.

        Args:
            color: Dict with keys like colortype, hue, saturation, lightness,
                   brightness, temperature depending on color mode.
        """
        return await self._device_request(
            API_BRITE_COLOR, json={"uuid": device_id, "color": color}
        )

    # ---- Lock ----

    async def async_lock_lock(self, device_id: str) -> dict[str, Any]:
        """Lock the device."""
        return await self._device_request(API_LOCK_LOCK, json={"uuid": device_id})

    async def async_lock_unlock(self, device_id: str) -> dict[str, Any]:
        """Unlock the device."""
        return await self._device_request(API_LOCK_UNLOCK, json={"uuid": device_id})


    async def async_bind(
        self,
        uuid: str,
        version: str = "",
        model: str = "",
        sso_ha_user_id: str = "",
    ) -> dict[str, Any]:
        """Bind a Home Assistant instance to the cloud account."""
        return await self._request(
            API_BIND,
            json={
                "instance_id": uuid,
                "model": model,
                "sso_ha_user_id": sso_ha_user_id,
            },
        )

    async def async_unbind(self, uuid: str) -> dict[str, Any]:
        """Unbind a Home Assistant instance from the cloud account."""
        return await self._request(API_UNBIND, json={"uuid": uuid})

    # ---- FRP Remote Access ----

    async def async_get_frp_config(self, client_id: str) -> dict[str, Any]:
        """Get FRP configuration using the device token."""
        return await self._device_request(API_DEVICE_FRP, json={"uuid": client_id})

    async def async_get_iot_authorize(self) -> dict[str, Any]:
        """Get AWS IoT Core custom-authorizer MQTT credentials."""
        return await self._device_request(API_IOT_AUTHORIZE)

    async def async_ensure_frpc(self, save_dir: str) -> str | None:
        """Ensure the current platform's FRPC binary is available and current."""
        path = await async_ensure_frpc(self._session, save_dir)
        return str(path) if path else None

    async def async_create_frpc_config(
        self, client_id: str, save_path: str, ha_port: int = 8123
    ) -> dict[str, Any]:
        """Fetch FRP settings, write an FRPC TOML file, and return the settings."""
        data = await self.async_get_frp_config(client_id)
        path = Path(save_path)
        content = build_frpc_toml(data, ha_port, client_id)
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_text, content, encoding="utf-8")
        return data

    # ---- Utility ----

    async def async_get_snapshot(self, url: str) -> bytes | None:
        """Fetch image bytes from a snapshot URL.

        Args:
            url: The snapshot image URL (e.g. from device status).

        Returns:
            Image bytes, or None on failure.
        """
        try:
            resp = await self._session.get(url)
            if resp.status == 200:
                return await resp.read()
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Failed to fetch snapshot from %s", url)
        return None


# Backward-compatible name used by the Home Assistant integration.
XthingsCloudApiClient = XthingsStationApiClient
