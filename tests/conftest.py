"""Offline Home Assistant and Somfy HTTP fixtures."""

import hashlib
import time
from types import SimpleNamespace

import pytest
from aiohttp import ClientResponse
from aioresponses import aioresponses
from pytest_homeassistant.common import MockConfigEntry

from custom_components.somfy_protect.const import CONF_TOKEN, DOMAIN

ACCOUNT = "somfy-test@example.invalid"
ACCOUNT_ID = hashlib.sha256(ACCOUNT.encode()).hexdigest()
PASSWORD = "fixture-password"
SITE = "https://api.myfox.io/v3/site"
OAUTH = "https://sso.myfox.io/oauth/oauth/v2/token/jwt"
DEVICE = f"{SITE}/fixture-site/device/fixture-device"
SNAPSHOT = "https://api.myfox.io/video/site/fixture-site/device/fixture-device/snapshot"
REFRESH_SNAPSHOT = SNAPSHOT.removesuffix("/snapshot") + "/refresh-snapshot"
SITE_PAYLOAD = {
    "site_id": "fixture-site",
    "label": "Fixture Site",
    "security_level": "partial",
}
DEVICE_PAYLOAD = {
    "device_id": "fixture-device",
    "site_id": "fixture-site",
    "label": "Fixture Camera",
    "device_definition": {"type": "camera", "label": "Indoor Camera"},
    "version": "1.2.3",
    "status": {
        "shutter_state": "opened",
        "device_lost": False,
        "battery_low": True,
        "battery_level": 71,
        "wifi_level": -58,
        "wifi_level_percent": 108,
        "rlink_quality_percent": True,
        "lora_quality_percent": "usable",
    },
}


class MockClientResponse(ClientResponse):
    """Provide the stream writer required by HA's pinned aiohttp."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, stream_writer=SimpleNamespace(output_size=0), **kwargs)


class MockSomfyHTTP(aioresponses):
    """Build compatible synthetic responses for all mocked requests."""

    def add(self, url, method="GET", **kwargs):
        super().add(url, method, response_class=MockClientResponse, **kwargs)


@pytest.fixture
def http():
    """Intercept all Somfy HTTP calls, without falling back to the network."""
    with MockSomfyHTTP() as mock:
        yield mock


@pytest.fixture
def stored_token():
    """An authenticated account with synthetic credentials."""
    return {
        "access_token": "fixture-access",
        "refresh_token": "fixture-refresh",
        "expires_at": time.time() + 3600,
    }


@pytest.fixture
def fresh_token():
    """A synthetic token response from Somfy OAuth."""
    return {
        "access_token": "fixture-rotated-access",
        "refresh_token": "fixture-rotated-refresh",
        "expires_in": 3600,
    }


@pytest.fixture
def entry(hass, enable_custom_integrations, stored_token):
    """Add an account to the HA config entry manager."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Somfy Protect",
        unique_id=ACCOUNT_ID,
        data={CONF_TOKEN: stored_token},
    )
    config_entry.add_to_hass(hass)
    return config_entry


def mock_inventory(http, *, repeat=False, shutter="opened", model=None):
    """Queue account, site and inventory HTTP responses."""
    http.get(SITE, payload={"items": [SITE_PAYLOAD]}, repeat=repeat)
    site_url = f"{SITE}/{SITE_PAYLOAD['site_id']}"
    http.get(site_url, payload=SITE_PAYLOAD, repeat=repeat)
    payload = DEVICE_PAYLOAD
    if model is not None:
        payload = {
            **DEVICE_PAYLOAD,
            "device_definition": {**DEVICE_PAYLOAD["device_definition"], "label": model},
        }
    device = {**payload, "status": {**payload["status"], "shutter_state": shutter}}
    http.get(f"{site_url}/device", payload={"items": [device]}, repeat=repeat)


def mock_shutter(http, shutter, *, lost=False):
    """Queue a device response with the requested shutter and connection states."""
    status = {**DEVICE_PAYLOAD["status"], "shutter_state": shutter, "device_lost": lost}
    http.get(DEVICE, payload={**DEVICE_PAYLOAD, "status": status})


def requests(http, method, url):
    """Return HTTP calls matching a method and URL."""
    return next(
        (
            calls
            for (verb, target), calls in http.requests.items()
            if (verb, str(target)) == (method, url)
        ),
        [],
    )
