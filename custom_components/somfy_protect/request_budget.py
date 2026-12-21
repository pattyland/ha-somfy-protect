"""Share and persist Somfy's cooldown across accounts and Home Assistant restarts."""

import math
import time
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.singleton import singleton
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from .api import RequestBudget
from .const import DOMAIN

_STORAGE_KEY = f"{DOMAIN}_rate_limit"
_BUDGET = HassKey[RequestBudget](_STORAGE_KEY)


@singleton(_BUDGET, async_=True)
async def async_get_request_budget(hass: HomeAssistant) -> RequestBudget:
    """Load the UTC deadline once and reuse the gate for setup and polling."""
    store = Store[dict[str, Any]](hass, 1, _STORAGE_KEY, private=True, atomic_writes=True)
    saved = await store.async_load()
    deadline = (saved or {}).get("deadline", 0.0)
    if not isinstance(deadline, (float, int)) or not math.isfinite(deadline):
        deadline = 0.0

    @callback
    def snapshot() -> dict[str, Any]:
        return {"deadline": budget.deadline, "aggregates": budget.aggregates()}

    @callback
    def checkpoint() -> None:
        store.async_delay_save(snapshot, 1 if budget.deadline > time.time() else 10)

    raw_metrics = (saved or {}).get("aggregates")
    budget = RequestBudget(
        deadline,
        aggregates=raw_metrics if isinstance(raw_metrics, dict) else None,
        changed=checkpoint,
    )
    return budget
