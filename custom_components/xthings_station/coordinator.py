"""Runtime data for Xthings Cloud remote access and SSO."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .ha_xthings_cloud import XthingsCloudApiClient
from .sso import XthingsSsoManager

type XthingsCloudConfigEntry = ConfigEntry[XthingsCloudRuntimeData]


class XthingsCloudRuntimeData:
    """Runtime data used by the remote access and SSO features."""

    config_entry: XthingsCloudConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        client: XthingsCloudApiClient,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the coordinator."""
        self.config_entry = entry
        self.client = client
        self.sso_manager = XthingsSsoManager(hass, entry, client)
