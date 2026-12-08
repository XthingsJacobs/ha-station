"""Xthings Station integration for Home Assistant."""

import time

from homeassistant.const import CONF_TOKEN, __version__ as HA_VERSION
from homeassistant.config_entries import ConfigEntryNotReady
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.instance_id import async_get as async_get_instance_id
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_CLOUD_BOUND,
    CONF_DEVICE_API_URL,
    CONF_DEVICE_TOKEN,
    CONF_DEVICE_TOKEN_EXPIRES_IN,
    CONF_DEVICE_TOKEN_EXPIRES_OUT,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    LOGGER,
    MODEL,
)
from .coordinator import XthingsCloudConfigEntry, XthingsCloudRuntimeData
from .ha_xthings_station import XthingsCloudApiClient, XthingsCloudApiError
from .remote_access import async_disable_remote_access, async_enable_remote_access
from .sso import XthingsSsoView

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Xthings Station integration."""
    hass.http.register_view(XthingsSsoView)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: XthingsCloudConfigEntry
) -> None:
    """Set up config entry."""
    session = async_get_clientsession(hass)
    client = XthingsCloudApiClient(
        session,
        token=entry.data[CONF_TOKEN],
        device_token=entry.data.get(CONF_DEVICE_TOKEN),
        device_api_url=entry.data.get(CONF_DEVICE_API_URL),
    )
    instance_id = await async_get_instance_id(hass)
    try:
        device_token_expired = False
        if client.is_token_expired():
            token_data = await client.async_refresh_token(
                entry.data[CONF_REFRESH_TOKEN],
                device_uuid=instance_id,
                device_version=HA_VERSION,
                device_model=MODEL,
            )
            hass.config_entries.async_update_entry(
                entry,
                data={
                    **entry.data,
                    CONF_TOKEN: token_data[CONF_TOKEN],
                    CONF_REFRESH_TOKEN: token_data[CONF_REFRESH_TOKEN],
                    CONF_DEVICE_TOKEN: token_data[CONF_DEVICE_TOKEN],
                    CONF_DEVICE_API_URL: token_data[CONF_DEVICE_API_URL],
                    CONF_DEVICE_TOKEN_EXPIRES_IN: token_data.get(
                        CONF_DEVICE_TOKEN_EXPIRES_IN
                    ),
                    CONF_DEVICE_TOKEN_EXPIRES_OUT: token_data.get(
                        CONF_DEVICE_TOKEN_EXPIRES_OUT
                    ),
                },
            )
        else:
            device_token_expires_out = entry.data.get(CONF_DEVICE_TOKEN_EXPIRES_OUT)
            device_token_expired = not isinstance(
                device_token_expires_out, (int, float)
            ) or device_token_expires_out <= time.time() + 60
        if not client.is_token_expired() and (
            not client.device_token or device_token_expired
        ):
            token_data = await client.async_get_device_token(
                instance_id, HA_VERSION, MODEL
            )
            hass.config_entries.async_update_entry(
                entry,
                data={
                    **entry.data,
                    CONF_DEVICE_TOKEN: token_data[CONF_DEVICE_TOKEN],
                    CONF_DEVICE_API_URL: token_data[CONF_DEVICE_API_URL],
                    CONF_DEVICE_TOKEN_EXPIRES_IN: token_data.get(
                        CONF_DEVICE_TOKEN_EXPIRES_IN
                    ),
                    CONF_DEVICE_TOKEN_EXPIRES_OUT: token_data.get(
                        CONF_DEVICE_TOKEN_EXPIRES_OUT
                    ),
                },
            )
    except (XthingsCloudApiError, TimeoutError) as err:
        LOGGER.warning("Xthings Station unavailable; Home Assistant will retry: %s", err)
        raise ConfigEntryNotReady from err

    runtime_data = XthingsCloudRuntimeData(
        hass, client, entry, instance_id, MODEL, HA_VERSION
    )
    entry.runtime_data = runtime_data

    try:
        await runtime_data.mqtt_manager.async_start()
    except (XthingsCloudApiError, TimeoutError):
        LOGGER.exception("Failed to start Xthings AWS IoT MQTT")

    if not entry.data.get(CONF_CLOUD_BOUND, False):
        if not await _async_bind(hass, client, entry):
            return

    instance_id = await async_get_instance_id(hass)
    await async_enable_remote_access(hass, client, instance_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: XthingsCloudConfigEntry
) -> None:
    """Unload config entry."""
    await async_disable_remote_access(hass)
    await entry.runtime_data.mqtt_manager.async_stop()
    await entry.runtime_data.sso_manager.async_revoke_sessions()


async def async_remove_entry(
    hass: HomeAssistant, entry: XthingsCloudConfigEntry
) -> None:
    """Unbind this Home Assistant instance when the entry is deleted."""
    session = async_get_clientsession(hass)
    client = XthingsCloudApiClient(session, token=entry.data[CONF_TOKEN])
    instance_id = await async_get_instance_id(hass)
    try:
        await client.async_unbind(instance_id)
    except (XthingsCloudApiError, TimeoutError):
        LOGGER.exception("Failed to unbind Home Assistant during removal")


async def _async_bind(
    hass: HomeAssistant,
    client: XthingsCloudApiClient,
    entry: XthingsCloudConfigEntry,
) -> bool:
    """Bind this instance once and persist the successful binding state."""
    instance_id = await async_get_instance_id(hass)
    try:
        owner = await hass.auth.async_get_owner()
        if owner is None:
            raise RuntimeError("Home Assistant owner is not available")
        await client.async_bind(
            instance_id,
            model=MODEL,
            sso_ha_user_id=owner.id,
        )
    except (XthingsCloudApiError, TimeoutError):
        await async_disable_remote_access(hass)
        LOGGER.exception("Failed to bind Home Assistant; remote access is stopped")
        return False

    hass.config_entries.async_update_entry(
        entry,
        data={**entry.data, CONF_CLOUD_BOUND: True},
    )
    return True
