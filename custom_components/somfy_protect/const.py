"""Constants for the Somfy Protect integration."""

from homeassistant.const import Platform

DOMAIN = "somfy_protect"
PLATFORMS = (
    Platform.ALARM_CONTROL_PANEL,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CAMERA,
    Platform.COVER,
    Platform.SENSOR,
)
CONF_TOKEN = "token"
POLL_INTERVAL_SECONDS = 120
