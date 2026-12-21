"""Home Assistant lifecycle and refresh policy around the package listener."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from somfy_protect_api import events

from custom_components.somfy_protect.api import SomfyClient
from custom_components.somfy_protect.coordinator import SomfyCoordinator


async def test_ha_coalesces_initial_reconciliation_and_known_site_events(
    hass, entry, http, monkeypatch
) -> None:
    from .conftest import mock_inventory

    mock_inventory(http)
    reconciled = asyncio.Event()
    refresh = AsyncMock(side_effect=reconciled.set)

    async def run(session, ready, handle):
        ready()
        handle(events.Event("alarm.end", "fixture-site", None, False))
        handle(events.Event("device.status", "another-site", None, False))
        async with asyncio.timeout(2):
            await reconciled.wait()

    monkeypatch.setattr(SomfyClient, "event_stream", lambda self: SimpleNamespace(run=run))
    monkeypatch.setattr(SomfyCoordinator, "async_request_refresh", lambda self: refresh())
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    refresh.assert_awaited_once()


@pytest.mark.parametrize("legacy_value", [False, True])
async def test_entry_unload_cancels_listener_and_migrates_legacy_option(
    hass, entry, http, monkeypatch, legacy_value
) -> None:
    from .conftest import mock_inventory

    mock_inventory(http)
    hass.config_entries.async_update_entry(
        entry, version=5, options={"experimental_websocket": legacy_value}
    )
    listening = asyncio.Event()
    cancelled = asyncio.Event()
    sessions = []

    async def connect(self, session, token):
        sessions.append(session)
        listening.set()
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    monkeypatch.setattr(events.EventStream, "_connect", connect)
    assert await hass.config_entries.async_setup(entry.entry_id)
    async with asyncio.timeout(2):
        await listening.wait()
    assert entry.version == 6
    assert entry.options == {}
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert cancelled.is_set()
    assert sessions[0].closed
