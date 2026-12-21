"""Home Assistant configuration and reauthentication flows."""

import hashlib
from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import AuthenticationError, RateLimitError, SomfyClient, SomfyError
from .const import CONF_TOKEN, DOMAIN
from .request_budget import async_get_request_budget

LOGIN_SCHEMA = probatio.Schema(
    {
        probatio.Required(probatio.Secret(CONF_USERNAME)): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL)
        ),
        probatio.Required(probatio.Secret(CONF_PASSWORD)): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class SomfyProtectConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a Somfy Protect cloud account."""

    VERSION = 6

    def __init__(self) -> None:
        self._client: SomfyClient | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Set up a new account from the UI."""
        return await self._async_login("user", user_input)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Open the login form for the account that needs reauthentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Replace an existing account's tokens after validating the login."""
        return await self._async_login("reauth_confirm", user_input)

    async def _async_login(self, step: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        errors = {}
        reauth = step == "reauth_confirm"
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            account_id = hashlib.sha256(username.casefold().encode()).hexdigest()
            await self.async_set_unique_id(account_id)
            if reauth:
                self._abort_if_unique_id_mismatch(reason="wrong_account")
            else:
                self._abort_if_unique_id_configured()
            if self._client is None:
                self._client = SomfyClient(
                    async_get_clientsession(self.hass),
                    budget=await async_get_request_budget(self.hass),
                )
            try:
                token = await self._client.login(username, user_input[CONF_PASSWORD])
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except RateLimitError:
                errors["base"] = "rate_limited"
            except SomfyError:
                errors["base"] = "cannot_connect"
            else:
                self._client.close()
                if reauth:
                    return self.async_update_reload_and_abort(
                        self._get_reauth_entry(), data={CONF_TOKEN: token}
                    )
                return self.async_create_entry(title="Somfy Protect", data={CONF_TOKEN: token})
        return self.async_show_form(step_id=step, data_schema=LOGIN_SCHEMA, errors=errors)
