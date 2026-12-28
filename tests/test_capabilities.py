"""Device capability matrix for native discovery."""

from unittest.mock import Mock

import pytest
from homeassistant.const import EntityCategory, Platform
from homeassistant.helpers import entity_registry as er

from custom_components.somfy_protect import async_migrate_entry
from custom_components.somfy_protect.api import SirenSound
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
    ("kind", "model", "shutter_reported", "camera", "cover", "siren"),
    [
        ("camera", "Somfy Indoor Camera", True, True, True, False),
        ("allinone", "Somfy One", True, True, True, True),
        ("camera", "Unlisted Camera", True, True, True, False),
        ("camera", "Unlisted Camera", False, True, False, False),
        ("camera", "Somfy Outdoor Camera", False, True, False, False),
        ("siren", "Unlisted Device", False, False, False, True),
        ("sensor", "Unlisted Sensor", True, False, False, False),
    ],
)
async def test_entities_follow_capabilities(
    hass, entry, http, kind, model, shutter_reported, camera, cover, siren
):
    """Discover entities from the library's device capabilities."""
    http.get(SITE, payload={"items": [SITE_PAYLOAD]})
    http.get(f"{SITE}/{SITE_ID}", payload=SITE_PAYLOAD)
    device = {
        **DEVICE_PAYLOAD,
        "device_definition": {"type": kind, "label": model},
        "status": {"shutter_state": "opened"} if shutter_reported else {},
    }
    http.get(f"{SITE}/{SITE_ID}/device", payload={"items": [device]})
    await setup_entry(hass, entry)
    registry = er.async_get(hass)
    for platform, key, expected in (
        (Platform.CAMERA, "camera", camera),
        (Platform.COVER, "privacy_shutter", cover),
    ):
        entity = registry.async_get_entity_id(
            platform, DOMAIN, f"{entry.unique_id}:{DEVICE_SCOPE}:{key}"
        )
        assert bool(entity) is expected
    for sound in SirenSound:
        entity_id = registry.async_get_entity_id(
            Platform.BUTTON, DOMAIN, f"{entry.unique_id}:{DEVICE_SCOPE}:siren_{sound.name.lower()}"
        )
        assert bool(entity_id) is siren
        if entity_id is not None:
            entity = registry.async_get(entity_id)
            assert entity.entity_category is EntityCategory.DIAGNOSTIC
            assert entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION
            assert hass.states.get(entity_id) is None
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
    if expected:
        assert hass.states.get(entity).state == "0"
