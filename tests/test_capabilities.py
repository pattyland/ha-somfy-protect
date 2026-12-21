"""Device capability matrix for native discovery."""

from unittest.mock import Mock

import pytest
from homeassistant.const import Platform
from homeassistant.helpers import entity_registry as er

from custom_components.somfy_protect import async_migrate_entry
from custom_components.somfy_protect.const import DOMAIN
from custom_components.somfy_protect.coordinator import SomfyCoordinator

from .conftest import DEVICE_PAYLOAD, SITE, SITE_PAYLOAD, SNAPSHOT, requests
from .test_integration import DEVICE_SCOPE, SITE_ID, setup_entry


@pytest.fixture(autouse=True)
def mock_event_listener(monkeypatch):
    """Keep capability tests offline now that event listening starts automatically."""

    async def listen_for_events(self, session):
        self.event_stream = Mock()

    monkeypatch.setattr(SomfyCoordinator, "async_listen_for_events", listen_for_events)


@pytest.mark.parametrize(
    ("kind", "model", "has_shutter", "expected"),
    [
        ("camera", "Somfy Indoor Camera", True, True),
        ("allinone", "Somfy One", True, True),
        ("camera", "Unlisted Camera", True, True),
        ("camera", "Unlisted Camera", False, False),
        ("sensor", "Unlisted Sensor", True, False),
    ],
)
async def test_camera_entities_follow_capabilities(
    hass, entry, http, kind, model, has_shutter, expected
):
    """Discover the same stable entities for supported camera families."""
    http.get(SITE, payload={"items": [SITE_PAYLOAD]})
    http.get(f"{SITE}/{SITE_ID}", payload=SITE_PAYLOAD)
    device = {
        **DEVICE_PAYLOAD,
        "device_definition": {"type": kind, "label": model},
        "status": {"shutter_state": "opened"} if has_shutter else {},
    }
    http.get(f"{SITE}/{SITE_ID}/device", payload={"items": [device]})
    await setup_entry(hass, entry)
    registry = er.async_get(hass)
    for platform, key in (
        (Platform.CAMERA, "camera"),
        (Platform.COVER, "privacy_shutter"),
    ):
        entity = registry.async_get_entity_id(
            platform, DOMAIN, f"{entry.unique_id}:{DEVICE_SCOPE}:{key}"
        )
        assert bool(entity) is expected
    assert not requests(http, "POST", SNAPSHOT)


async def test_migration_removes_legacy_button_and_keeps_camera(hass, entry):
    """Remove only the retired button from this config entry's registry."""
    registry = er.async_get(hass)
    button_unique_id = f"{entry.unique_id}:{DEVICE_SCOPE}:refresh_snapshot"
    camera_unique_id = f"{entry.unique_id}:{DEVICE_SCOPE}:camera"
    registry.async_get_or_create(Platform.BUTTON, DOMAIN, button_unique_id, config_entry=entry)
    registry.async_get_or_create(Platform.CAMERA, DOMAIN, camera_unique_id, config_entry=entry)

    hass.config_entries.async_update_entry(entry, version=2)
    assert await async_migrate_entry(hass, entry)

    assert registry.async_get_entity_id(Platform.BUTTON, DOMAIN, button_unique_id) is None
    assert registry.async_get_entity_id(Platform.CAMERA, DOMAIN, camera_unique_id) is not None
    assert entry.version == 6


@pytest.mark.parametrize("status,expected", [({}, False), ({"rlink_quality_percent": 0}, True)])
async def test_radio_quality_requires_reported_metric(hass, entry, http, status, expected):
    """Preserve a reported zero and omit absent radio metrics."""
    http.get(SITE, payload={"items": [SITE_PAYLOAD]})
    http.get(f"{SITE}/{SITE_ID}", payload=SITE_PAYLOAD)
    device = {
        **DEVICE_PAYLOAD,
        "device_definition": {"label": "Somfy One"},
        "status": status,
    }
    http.get(f"{SITE}/{SITE_ID}/device", payload={"items": [device]})
    await setup_entry(hass, entry)
    entity = er.async_get(hass).async_get_entity_id(
        Platform.SENSOR, DOMAIN, f"{entry.unique_id}:{DEVICE_SCOPE}:rlink_quality_percent"
    )
    assert bool(entity) is expected
    assert not any(
        item.domain == "button"
        for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    )
    if expected:
        assert hass.states.get(entity).state == "0"
