"""AWS IoT Core MQTT connection for Xthings Station."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import ssl
from typing import Any

import aiomqtt

from .client import XthingsCloudApiClient
from .exceptions import XthingsCloudApiError

_LOGGER = logging.getLogger(__name__)


class XthingsMqttManager:
    """Maintain an authenticated MQTT connection to AWS IoT Core."""

    def __init__(
        self,
        client: XthingsCloudApiClient,
        uuid: str,
        model: str,
        version: str,
    ) -> None:
        """Initialize the manager."""
        self._client = client
        self._uuid = uuid
        self._model = model
        self._version = version
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()

    async def async_start(self) -> None:
        """Start authorization and MQTT connection in the background."""
        if self._task is not None:
            return
        self._stop.clear()
        self._task = asyncio.create_task(
            self._async_authorize_and_run(), name="xthings_station_mqtt"
        )

    async def _async_authorize_and_run(self) -> None:
        """Retry authorization with exponential backoff before connecting."""
        backoff = 1.0
        while not self._stop.is_set():
            try:
                credentials = await self._client.async_get_iot_authorize()
                self._validate_credentials(credentials)
                await self._async_run(credentials)
                return
            except asyncio.CancelledError:
                raise
            except (XthingsCloudApiError, TimeoutError, OSError) as err:
                delay = min(backoff, 60.0)
                delay += random.uniform(0.0, delay * 0.25)
                _LOGGER.warning(
                    "Xthings AWS IoT authorization failed; retrying in %.1fs: %s",
                    delay,
                    err,
                )
                backoff = min(backoff * 2.0, 60.0)
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=delay)
                except TimeoutError:
                    pass

    async def async_stop(self) -> None:
        """Stop the MQTT task and disconnect."""
        self._stop.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _async_run(self, credentials: dict[str, Any]) -> None:
        """Connect and keep the MQTT client alive until unload."""
        endpoint = credentials["endpoint"]
        # AWS IoT custom-authorizer MQTT requires TLS on 443 with ALPN=mqtt.
        port = int(credentials.get("port", 443))
        tls_context = await asyncio.to_thread(ssl.create_default_context)
        tls_context.set_alpn_protocols(["mqtt"])
        backoff = 1.0
        while not self._stop.is_set():
            try:
                async with aiomqtt.Client(
                    hostname=endpoint,
                    port=port,
                    identifier=credentials["clientid"],
                    username=credentials["username"],
                    password=credentials["password"],
                    protocol=aiomqtt.ProtocolVersion.V311,
                    keepalive=5,
                    tls_context=tls_context,
                ) as mqtt_client:
                    _LOGGER.info(
                        "Connected to Xthings AWS IoT MQTT endpoint %s with client_id %s",
                        endpoint,
                        credentials["clientid"],
                    )
                    backoff = 1.0
                    topic = f"utec/station/{self._model}/{self._uuid}/status"
                    payload = json.dumps(
                        {
                            "uuid": self._uuid,
                            "model": self._model,
                            "version": self._version,
                        },
                        separators=(",", ":"),
                    )
                    await mqtt_client.publish(topic, payload)
                    _LOGGER.debug(
                        "Published Xthings Station status: topic=%s, message=%s",
                        topic,
                        payload,
                    )
                    await self._stop.wait()
            except asyncio.CancelledError:
                raise
            except (aiomqtt.MqttError, OSError) as err:
                if self._stop.is_set():
                    break
                delay = min(backoff, 60.0)
                delay += random.uniform(0.0, delay * 0.25)
                _LOGGER.warning(
                    "Xthings AWS IoT MQTT connection failed; retrying in %.1fs: %s",
                    delay,
                    err,
                )
                backoff = min(backoff * 2.0, 60.0)
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=delay)
                except TimeoutError:
                    pass
        _LOGGER.debug("Xthings AWS IoT MQTT connection stopped")

    @staticmethod
    def _validate_credentials(credentials: dict[str, Any]) -> None:
        """Validate the authorization response without logging credentials."""
        required = ("clientid", "username", "password", "endpoint")
        if any(not isinstance(credentials.get(key), str) for key in required):
            raise XthingsCloudApiError("Incomplete AWS IoT authorization response")
        if credentials.get("protocol") not in (None, "mqtts"):
            raise XthingsCloudApiError(
                f"Unsupported MQTT protocol: {credentials.get('protocol')}"
            )
        if credentials.get("port", 443) != 443:
            raise XthingsCloudApiError(
                "AWS IoT custom-authorizer MQTT must use port 443"
            )
