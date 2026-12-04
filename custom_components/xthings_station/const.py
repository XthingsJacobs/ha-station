"""Constants for Xthings Cloud integration."""

import logging

DOMAIN = "xthings_station"
MODEL = "HA-Station"
LOGGER = logging.getLogger(__package__)

CONF_REFRESH_TOKEN = "refresh_token"
CONF_INSTANCE_ID = "instance_id"
CONF_CLOUD_BOUND = "cloud_bound"
CONF_DEVICE_TOKEN = "device_token"
CONF_DEVICE_API_URL = "device_api_url"
CONF_DEVICE_TOKEN_EXPIRES_IN = "device_token_expires_in"
CONF_DEVICE_TOKEN_EXPIRES_OUT = "device_token_expires_out"
# FRP artifact distribution base URL
FRP_S3_BASE_URL = "https://xthings-deploy-package.s3.us-west-2.amazonaws.com/Frp"
