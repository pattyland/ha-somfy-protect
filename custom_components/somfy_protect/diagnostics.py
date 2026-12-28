"""Privacy-preserving diagnostics for Somfy Protect."""

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import SomfyConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SomfyConfigEntry
) -> dict[str, Any]:
    """Export aggregate capability counts without account or resource data."""
    if not hasattr(entry, "runtime_data"):
        return {"loaded": False}
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "last_update_success": coordinator.last_update_success,
        "site_count": len(data.sites),
        "device_count": len(data.devices),
        "snapshot_camera_count": sum(
            device.camera and device.has_shutter is not None for device in data.devices.values()
        ),
        "devices_reporting_connectivity": sum(
            device.online is not None for device in data.devices.values()
        ),
        "api": coordinator.client.diagnostics(),
        "websocket": (
            {
                "refresh_requests": coordinator.event_refreshes,
                **coordinator.event_stream.diagnostics(),
            }
            if coordinator.event_stream is not None
            else {}
        ),
    }
