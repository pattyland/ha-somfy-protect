"""Native Somfy Protect integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_create_clientsession, async_get_clientsession

from .api import AuthenticationError, SomfyClient, event_redirect_trace
from .const import CONF_TOKEN, DOMAIN, PLATFORMS
from .coordinator import SomfyConfigEntry, SomfyCoordinator
from .entity import async_track_devices
from .request_budget import async_get_request_budget


async def async_migrate_entry(hass: HomeAssistant, entry: SomfyConfigEntry) -> bool:
    """Remove retired controls without changing the retained entity identities."""
    if entry.version > 6:
        return False

    registry = er.async_get(hass)
    for entity in tuple(registry.entities.values()):
        if entity.config_entry_id != entry.entry_id or entity.platform != DOMAIN:
            continue
        if (
            entry.version < 3
            and entity.domain == Platform.BUTTON
            and entity.unique_id.endswith(":refresh_snapshot")
        ):
            registry.async_remove(entity.entity_id)
    options = dict(entry.options)
    options.pop("experimental_websocket", None)
    hass.config_entries.async_update_entry(entry, version=6, options=options)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SomfyConfigEntry) -> bool:
    """Set up an authenticated Somfy Protect account."""

    persisted = entry.data.get(CONF_TOKEN, {})

    @callback
    def save_token(token: dict[str, str | float]) -> None:
        nonlocal persisted
        if entry.data.get(CONF_TOKEN) == persisted:
            hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_TOKEN: token})
            persisted = token

    try:
        client = SomfyClient(
            async_get_clientsession(hass),
            persisted,
            save_token,
            budget=await async_get_request_budget(hass),
        )
    except AuthenticationError:
        raise ConfigEntryAuthFailed("Somfy reauthentication required") from None
    # HA invokes entry unload callbacks on failed setup and successful unload.
    entry.async_on_unload(client.close)
    coordinator = SomfyCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    async_track_devices(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    session = async_create_clientsession(hass, trace_configs=[event_redirect_trace()])
    entry.async_create_background_task(
        hass, coordinator.async_listen_for_events(session), "somfy_protect_event_stream"
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SomfyConfigEntry) -> bool:
    """Remove platforms and let the entry release its account client."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
