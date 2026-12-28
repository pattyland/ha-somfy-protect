"""HA lifecycle, availability, stable entity registry entries, and diagnostics."""

import time

import pytest
from homeassistant.components.alarm_control_panel import AlarmControlPanelEntityFeature
from homeassistant.components.cover import CoverEntityFeature
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from somfy_protect_api import async_client

from custom_components.somfy_protect.api import SomfyError
from custom_components.somfy_protect.const import CONF_TOKEN, DOMAIN
from custom_components.somfy_protect.coordinator import SomfyCoordinator
from custom_components.somfy_protect.diagnostics import async_get_config_entry_diagnostics

from .conftest import (
    DEVICE,
    DEVICE_PAYLOAD,
    OAUTH,
    SITE,
    SITE_PAYLOAD,
    mock_inventory,
    mock_shutter,
    requests,
)


@pytest.fixture(autouse=True)
def mock_event_listener(monkeypatch):
    """Keep normal setup tests isolated from the real Somfy event service."""

    async def listen(coordinator, session):
        coordinator.event_stream = None

    monkeypatch.setattr(SomfyCoordinator, "async_listen_for_events", listen)


SITE_ID = "fixture-site"
DEVICE_ID = "fixture-device"
DEVICE_SCOPE = f"device:{SITE_ID}:{DEVICE_ID}"


async def setup_entry(hass, entry):
    """Load the integration through HA's normal setup entry point."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


@pytest.mark.parametrize(
    ("service", "level"),
    [("alarm_disarm", "disarmed"), ("alarm_arm_away", "armed"), ("alarm_arm_night", "partial")],
)
async def test_alarm_service_sends_one_security_command(hass, entry, http, service, level):
    """Map each HA alarm service to exactly one site security change."""
    mock_inventory(http, repeat=True)
    await setup_entry(hass, entry)
    alarm_id = er.async_get(hass).async_get_entity_id(
        Platform.ALARM_CONTROL_PANEL, DOMAIN, f"{entry.unique_id}:site:{SITE_ID}:alarm"
    )
    assert alarm_id
    state = hass.states.get(alarm_id)
    assert state.attributes["supported_features"] == (
        AlarmControlPanelEntityFeature.ARM_AWAY
        | AlarmControlPanelEntityFeature.ARM_NIGHT
        | AlarmControlPanelEntityFeature.TRIGGER
    )
    url = f"{SITE}/{SITE_ID}/security"
    http.put(url, status=204)
    await hass.services.async_call(
        "alarm_control_panel", service, {"entity_id": alarm_id}, blocking=True
    )
    (call,) = requests(http, "PUT", url)
    assert call.kwargs["json"] == {"status": level}
    assert not any(method == "POST" for method, _ in http.requests)


@pytest.mark.parametrize(
    ("platform", "service", "scope", "method", "path", "payload"),
    [
        (
            "alarm_control_panel",
            "alarm_trigger",
            f"site:{SITE_ID}:alarm",
            "POST",
            f"{SITE}/{SITE_ID}/panic",
            {"type": "alarm"},
        ),
        (
            "button",
            "press",
            f"site:{SITE_ID}:trigger_alarm",
            "POST",
            f"{SITE}/{SITE_ID}/panic",
            {"type": "alarm"},
        ),
        (
            "button",
            "press",
            f"site:{SITE_ID}:stop_alarm",
            "PUT",
            f"{SITE}/{SITE_ID}/alarm/stop",
            {},
        ),
        (
            "button",
            "press",
            f"{DEVICE_SCOPE}:siren_smoke",
            "POST",
            f"{DEVICE}/sound/smokeExtended",
            {},
        ),
        ("button", "press", f"{DEVICE_SCOPE}:siren_alarm", "POST", f"{DEVICE}/sound/siren1s", {}),
        ("button", "press", f"{DEVICE_SCOPE}:siren_arming", "POST", f"{DEVICE}/sound/armed", {}),
        (
            "button",
            "press",
            f"{DEVICE_SCOPE}:siren_disarming",
            "POST",
            f"{DEVICE}/sound/disarmed",
            {},
        ),
        (
            "button",
            "press",
            f"{DEVICE_SCOPE}:siren_intrusion",
            "POST",
            f"{DEVICE}/sound/intrusion",
            {},
        ),
        ("button", "press", f"{DEVICE_SCOPE}:siren_confirmation", "POST", f"{DEVICE}/sound/ok", {}),
    ],
)
@pytest.mark.parametrize("rate_limited", [False, True])
async def test_alarm_and_siren_actions(
    hass, entry, http, platform, service, scope, method, path, payload, rate_limited
):
    """Execute each native action once and respect a cloud rate limit."""
    mock_inventory(http, model="Somfy One", repeat=True)
    registry = er.async_get(hass)
    unique_id = f"{entry.unique_id}:{scope}"
    if scope.startswith("device:"):
        # Existing opt-in registry entries remain enabled when adding the entity.
        registry.async_get_or_create(platform, DOMAIN, unique_id, config_entry=entry)
    await setup_entry(hass, entry)
    entity = registry.async_get_entity_id(platform, DOMAIN, unique_id)
    assert entity
    if rate_limited:
        http.add(path, method=method, status=429, headers={"Retry-After": "120"})
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(platform, service, {"entity_id": entity}, blocking=True)
        assert hass.states.get(entity).state == STATE_UNAVAILABLE
        await hass.services.async_call(platform, service, {"entity_id": entity}, blocking=True)
    else:
        http.add(path, method=method, status=204)
        await hass.services.async_call(platform, service, {"entity_id": entity}, blocking=True)
    (call,) = requests(http, method, path)
    assert call.kwargs["json"] == payload
    assert not requests(http, "PUT", f"{SITE}/{SITE_ID}/security")


async def test_refresh_persists_in_config_entry_and_reload_reuses_token(
    hass, entry, http, stored_token, fresh_token
):
    """An expired token is rotated once and loaded by a new runtime client."""
    hass.config_entries.async_update_entry(
        entry, data={CONF_TOKEN: {**stored_token, "expires_at": time.time() - 1}}
    )
    http.post(OAUTH, payload=fresh_token)
    mock_inventory(http, repeat=True)
    await setup_entry(hass, entry)

    old_coordinator = entry.runtime_data
    old_client = old_coordinator.client
    persisted_token = dict(entry.data[CONF_TOKEN])
    assert persisted_token["access_token"] == fresh_token["access_token"]
    assert persisted_token["refresh_token"] == fresh_token["refresh_token"]

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data is not old_coordinator
    with pytest.raises(SomfyError, match="unloaded"):
        await old_client.inventory()
    assert len(requests(http, "POST", OAUTH)) == 1
    assert [call.kwargs["headers"]["Authorization"] for call in requests(http, "GET", SITE)] == [
        "Bearer fixture-rotated-access",
        "Bearer fixture-rotated-access",
    ]
    assert dict(entry.data[CONF_TOKEN]) == persisted_token

    active_client = entry.runtime_data.client
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    with pytest.raises(SomfyError, match="unloaded"):
        await active_client.inventory()
    assert not async_get_clientsession(hass).closed


async def test_availability_when_rate_limited(hass, entry, http):
    """A failed poll makes entities unavailable without replacing the inventory."""
    mock_inventory(http)
    await setup_entry(hass, entry)
    coordinator = entry.runtime_data
    original_inventory = coordinator.data
    assert coordinator.update_interval.total_seconds() == 120

    entity_registry = er.async_get(hass)
    entity_id = entity_registry.async_get_entity_id(
        Platform.ALARM_CONTROL_PANEL, DOMAIN, f"{entry.unique_id}:site:{SITE_ID}:alarm"
    )
    assert entity_id
    assert hass.states.get(entity_id).state != STATE_UNAVAILABLE
    http.get(SITE, status=429, headers={"Retry-After": "45"})
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert coordinator.data is original_inventory
    assert not coordinator.last_update_success
    assert coordinator.last_exception.retry_after == 120
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    assert len(requests(http, "GET", SITE)) == 2


@pytest.mark.parametrize("confirmed", [True, False])
async def test_open_shutter_uses_one_command_and_bounded_confirmation(
    hass, entry, http, monkeypatch, confirmed
):
    """Keep the original position until a read confirms the command."""
    monkeypatch.setattr(async_client, "SHUTTER_CONFIRM_DELAYS", (0, 0))
    mock_inventory(http, shutter="closed")
    await setup_entry(hass, entry)
    entity_id = er.async_get(hass).async_get_entity_id(
        Platform.COVER, DOMAIN, f"{entry.unique_id}:{DEVICE_SCOPE}:privacy_shutter"
    )
    assert entity_id
    http.post(f"{DEVICE}/action", status=204)
    mock_shutter(http, "closed")
    mock_shutter(http, "opened" if confirmed else "closed")

    async def open_cover():
        await hass.services.async_call(
            "cover", "open_cover", {"entity_id": entity_id}, blocking=True
        )

    if confirmed:
        await open_cover()
    else:
        with pytest.raises(HomeAssistantError) as error:
            await open_cover()
        assert error.value.translation_key == "shutter_unconfirmed"
    state = hass.states.get(entity_id)
    assert state.state == ("open" if confirmed else "closed")
    assert state.attributes["current_position"] == (100 if confirmed else 0)
    assert state.attributes["supported_features"] == (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
    )
    assert [call.kwargs["json"] for call in requests(http, "POST", f"{DEVICE}/action")] == [
        {"action": "shutter_open"}
    ]
    assert len(requests(http, "GET", DEVICE)) == 2
    assert len(requests(http, "GET", SITE)) == 1


async def test_entity_registry_survives_device_rename_and_reload(hass, entry, http):
    """HA keeps the registry ID and device reference across renames and reloads."""
    mock_inventory(http)
    await setup_entry(hass, entry)

    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    camera_id = f"{entry.unique_id}:{DEVICE_SCOPE}:camera"
    entity_id = entity_registry.async_get_entity_id(Platform.CAMERA, DOMAIN, camera_id)
    assert entity_id
    registered = entity_registry.async_get(entity_id)
    assert registered is not None
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, f"{entry.unique_id}:{DEVICE_SCOPE}"), entry.entry_id
    )
    assert device is not None
    assert device.id == registered.device_id
    assert device.name == DEVICE_PAYLOAD["label"]

    site_url = f"{SITE}/{SITE_ID}"
    http.get(SITE, payload={"items": [SITE_PAYLOAD]})
    http.get(site_url, payload=SITE_PAYLOAD)
    http.get(
        f"{site_url}/device", payload={"items": [{**DEVICE_PAYLOAD, "label": "Renamed Camera"}]}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert entity_registry.async_get_entity_id(Platform.CAMERA, DOMAIN, camera_id) == entity_id
    assert entity_registry.async_get(entity_id).id == registered.id
    assert device_registry.async_get(device.id).name == "Renamed Camera"


async def test_diagnostics_are_aggregate_only(hass, entry, http):
    """No credentials, identifiers, labels, or device state enter diagnostics."""
    mock_inventory(http)
    await setup_entry(hass, entry)

    assert await async_get_config_entry_diagnostics(hass, entry) == {
        "last_update_success": True,
        "site_count": 1,
        "device_count": 1,
        "snapshot_camera_count": 1,
        "devices_reporting_connectivity": 1,
        "websocket": {},
        "api": {
            "requests": 3,
            "status_codes": {"200": 3},
            "token_refreshes": 0,
            "network_failures": 0,
            "cooldown_seconds": 0,
        },
    }
