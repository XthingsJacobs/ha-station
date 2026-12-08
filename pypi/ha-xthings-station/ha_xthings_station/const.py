"""Endpoints and constants for Xthings Station cloud APIs."""

API_BASE_URL = "https://api.cloud.xthings.com/ha"
STATION_API_BASE_URL = "https://api.cloud.xthings.com/api/device/station"
DEVICE_TOKEN_URL = "https://uemc.u-tec.com/device/token/ha"

# Auth endpoints
API_LOGIN = f"{STATION_API_BASE_URL}/auth/login"
API_REFRESH_TOKEN = f"{STATION_API_BASE_URL}/auth/refresh"

# Device endpoints
DEVICE_API_CLOUD_ROOT = f"{API_BASE_URL}/device"
API_DEVICES = DEVICE_API_CLOUD_ROOT
API_DEVICE_STATUS = f"{API_BASE_URL}/device/status"

# Switch control
API_SWITCH_ON = f"{API_BASE_URL}/device/switch/command/on"
API_SWITCH_OFF = f"{API_BASE_URL}/device/switch/command/off"
API_SWITCH_BRIGHTNESS = f"{API_BASE_URL}/device/switch/command/brightness"

# Plug control
API_PLUG_ON = f"{API_BASE_URL}/device/plug/command/on"
API_PLUG_OFF = f"{API_BASE_URL}/device/plug/command/off"

# Light (Brite) control
API_BRITE_ON = f"{API_BASE_URL}/device/brite/command/on"
API_BRITE_OFF = f"{API_BASE_URL}/device/brite/command/off"
API_BRITE_BRIGHTNESS = f"{API_BASE_URL}/device/brite/command/brightness"
API_BRITE_COLOR = f"{API_BASE_URL}/device/brite/command/color"

# Lock control
API_LOCK_LOCK = f"{API_BASE_URL}/device/lock/command/lock"
API_LOCK_UNLOCK = f"{API_BASE_URL}/device/lock/command/unlock"

# Home Assistant binding
API_BIND = f"{STATION_API_BASE_URL}/sso/bind"
API_UNBIND = f"{STATION_API_BASE_URL}/unbind"
API_SSO_EXCHANGE = f"{STATION_API_BASE_URL}/sso/exchange"

# FRP remote access
API_DEVICE_FRP = f"{DEVICE_API_CLOUD_ROOT}/hastation/frp"
API_IOT_AUTHORIZE = f"{DEVICE_API_CLOUD_ROOT}/iot/authorize/get"

# Auth error codes that trigger re-login
AUTH_ERROR_CODES = {20001, 20011, 20012, 21022}
