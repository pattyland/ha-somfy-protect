"""Home Assistant's import boundary for the shared Somfy API."""

from somfy_protect_api.async_client import (
    DB_METRICS,
    METRICS,
    AuthenticationError,
    Device,
    Inventory,
    RateLimitError,
    RequestBudget,
    SecurityLevel,
    ShutterState,
    SirenSound,
    Site,
    SomfyClient,
    SomfyError,
)
from somfy_protect_api.events import Event, EventStream, event_redirect_trace
from somfy_protect_api.playback import Playback, PlaybackEnd

__all__ = [
    "DB_METRICS",
    "METRICS",
    "AuthenticationError",
    "Device",
    "Event",
    "EventStream",
    "Inventory",
    "Playback",
    "PlaybackEnd",
    "RateLimitError",
    "RequestBudget",
    "SecurityLevel",
    "ShutterState",
    "SirenSound",
    "Site",
    "SomfyClient",
    "SomfyError",
    "event_redirect_trace",
]
