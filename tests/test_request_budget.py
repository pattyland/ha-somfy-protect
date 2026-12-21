"""Home Assistant persistence for the library request budget."""

from datetime import UTC, datetime, timedelta

import pytest
from aiohttp import ClientSession

from custom_components.somfy_protect.api import RateLimitError, SomfyClient

from .conftest import OAUTH, SITE, requests


async def test_cooldown_persists_in_storage_and_blocks_login_after_restart(
    hass, entry, hass_storage, http
):
    """Persist the deadline and totals before a fresh config flow."""
    from homeassistant.config_entries import SOURCE_USER
    from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
    from pytest_homeassistant.common import async_fire_time_changed

    from custom_components.somfy_protect.const import CONF_TOKEN, DOMAIN
    from custom_components.somfy_protect.request_budget import (
        _BUDGET,
        _STORAGE_KEY,
        async_get_request_budget,
    )

    storage = await async_get_request_budget(hass)
    http.get(SITE, status=429, headers={"Retry-After": "120"})
    async with ClientSession() as session:
        with pytest.raises(RateLimitError):
            await SomfyClient(session, entry.data[CONF_TOKEN], budget=storage).inventory()
    async_fire_time_changed(hass, datetime.now(UTC) + timedelta(seconds=2))
    await hass.async_block_till_done()

    assert hass_storage[_STORAGE_KEY]["data"] == {
        "deadline": storage.deadline,
        "aggregates": storage.aggregates(),
    }

    # Clear the per-process singleton, keeping the HA Store contents.
    del hass.data[_BUDGET]
    restored = await async_get_request_budget(hass)
    assert restored is not storage
    assert restored.deadline == storage.deadline
    assert restored.diagnostics()["requests"] == 1
    assert restored.diagnostics()["status_codes"] == {"429": 1}

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data={CONF_USERNAME: "fresh@example.invalid", CONF_PASSWORD: "fixture-password"},
    )
    assert result["errors"] == {"base": "rate_limited"}
    assert not requests(http, "POST", OAUTH)
    assert len(requests(http, "GET", SITE)) == 1


async def test_successful_refresh_metrics_survive_clean_shutdown(hass, hass_storage, http):
    """Flush pending aggregates on shutdown and restore them in a new manager."""
    from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE

    from custom_components.somfy_protect.request_budget import (
        _BUDGET,
        _STORAGE_KEY,
        async_get_request_budget,
    )

    budget = await async_get_request_budget(hass)
    http.post(
        OAUTH,
        payload={
            "access_token": "fixture-token",
            "refresh_token": "fixture-refresh",
            "expires_in": 1800,
        },
    )
    http.get(SITE, payload={"items": []})
    async with ClientSession() as session:
        client = SomfyClient(
            session,
            {"access_token": "fixture-old", "refresh_token": "fixture-refresh", "expires_at": 1},
            budget=budget,
        )
        await client.inventory()
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    saved = hass_storage[_STORAGE_KEY]["data"]
    assert saved == {"deadline": 0.0, "aggregates": budget.aggregates()}
    assert saved["aggregates"]["lifetime_min_seconds"] == 1800
    assert saved["aggregates"]["refresh_due"] == 1
    assert saved["aggregates"]["token_refreshes"] == 1
    assert saved["aggregates"]["status_codes"] == {"200": 2}
    assert "fixture-" not in str(saved)
    del hass.data[_BUDGET]
    assert (await async_get_request_budget(hass)).aggregates() == saved["aggregates"]
