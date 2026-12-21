"""Config entry creation, duplicate prevention, and reauthentication."""

from unittest.mock import Mock, patch

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.data_entry_flow import FlowResultType

from custom_components.somfy_protect.const import CONF_TOKEN, DOMAIN
from custom_components.somfy_protect.coordinator import SomfyCoordinator

from .conftest import ACCOUNT, ACCOUNT_ID, OAUTH, PASSWORD, SITE, mock_inventory, requests


@pytest.fixture(autouse=True)
def mock_event_listener(monkeypatch):
    """Avoid real event sockets in config-flow tests that create entries."""

    async def listen(coordinator, session):
        coordinator.event_stream = Mock()

    monkeypatch.setattr(SomfyCoordinator, "async_listen_for_events", listen)


async def test_user_login(hass, enable_custom_integrations, http, fresh_token):
    """Validate login against both OAuth and REST, then store only tokens."""
    http.post(OAUTH, payload=fresh_token)
    http.get(SITE, payload={"items": []})
    mock_inventory(http)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: f" {ACCOUNT} ", CONF_PASSWORD: PASSWORD}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    config_entry = result["result"]
    assert config_entry.unique_id == ACCOUNT_ID
    assert config_entry.state is ConfigEntryState.LOADED
    assert set(config_entry.data) == {CONF_TOKEN}
    token = config_entry.data[CONF_TOKEN]
    assert set(token) == {"access_token", "refresh_token", "expires_at"}
    assert token["access_token"] == fresh_token["access_token"]
    assert token["refresh_token"] == fresh_token["refresh_token"]
    assert token["expires_at"] > 0
    assert config_entry.runtime_data.data.sites["fixture-site"].name == "Fixture Site"
    form = requests(http, "POST", OAUTH)[0].kwargs["data"]
    assert form["grant_type"] == "password"
    assert form["username"] == ACCOUNT
    assert form["password"] == PASSWORD


@pytest.mark.parametrize(
    ("response", "error"),
    [
        ({"status": 400, "payload": {"error": "invalid_grant"}}, "invalid_auth"),
        ({"status": 429}, "rate_limited"),
        (
            {"exception": aiohttp.ClientConnectionError("fixture-connection-error")},
            "cannot_connect",
        ),
    ],
)
async def test_login_errors(hass, enable_custom_integrations, http, response, error):
    """Leave failed authentication attempts at the form with actionable errors."""
    http.post(OAUTH, **response)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data={CONF_USERNAME: ACCOUNT, CONF_PASSWORD: PASSWORD},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    assert hass.config_entries.async_entries(DOMAIN) == []
    assert not requests(http, "GET", SITE)


async def test_duplicate_account_aborts_before_http(hass, entry, http):
    """Match duplicate accounts independently of whitespace and case."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data={CONF_USERNAME: f" {ACCOUNT.upper()} ", CONF_PASSWORD: PASSWORD},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert hass.config_entries.async_entries(DOMAIN) == [entry]
    assert not http.requests


async def test_reauth_updates_existing_entry(hass, entry, http, fresh_token):
    """Replace the tokens and ask HA to reload the same config entry."""
    http.post(OAUTH, payload=fresh_token)
    http.get(SITE, payload={"items": []})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id}, data=entry.data
    )
    assert result["step_id"] == "reauth_confirm"
    with patch.object(hass.config_entries, "async_schedule_reload") as reload_entry:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_USERNAME: ACCOUNT, CONF_PASSWORD: PASSWORD}
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert hass.config_entries.async_entries(DOMAIN) == [entry]
    assert entry.unique_id == ACCOUNT_ID
    assert entry.data[CONF_TOKEN]["refresh_token"] == fresh_token["refresh_token"]
    reload_entry.assert_called_once_with(entry.entry_id)


async def test_reauth_rejects_another_account(hass, entry, http):
    """Prevent reauthentication from replacing credentials of another account."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id}, data=entry.data
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "other@example.invalid", CONF_PASSWORD: PASSWORD}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert entry.data[CONF_TOKEN]["refresh_token"] == "fixture-refresh"
    assert not http.requests
