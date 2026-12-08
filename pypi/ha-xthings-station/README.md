# ha-xthings-station

Async Python client and remote access helpers for Xthings Station, designed for Home Assistant integrations.

## Installation

```bash
pip install ha-xthings-station
```

## Usage

```python
import aiohttp
from ha_xthings_station import XthingsStationApiClient

async with aiohttp.ClientSession() as session:
    client = XthingsStationApiClient(session)
    result = await client.async_login(
        "user@example.com",
        "password",
        device_uuid="home-assistant-instance-id",
        device_version="2026.1.0",
        device_model="home-assistant",
    )
    devices = await client.async_get_devices()
```

The package also provides FRP remote access helpers and the AWS IoT MQTT status manager used by the Xthings Station Home Assistant integration.

## Contents

- Async cloud authentication, token refresh, device token and station binding APIs
- Device and service API requests through an injected `aiohttp.ClientSession`
- Signed FRP manifest verification, binary download, and TOML configuration helpers
- FRPC process lifecycle helpers
- AWS IoT Core MQTT authorization and status publishing

## License

Apache-2.0. See [LICENSE](LICENSE).
