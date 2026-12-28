"""Native Somfy physical camera privacy shutters."""

import asyncio
from typing import Any

from homeassistant.components.cover import CoverDeviceClass, CoverEntity, CoverEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import Device, ShutterState
from .coordinator import SomfyConfigEntry, SomfyCoordinator
from .entity import SomfyDeviceEntity, async_discover

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: SomfyConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Discover evidenced privacy shutters."""
    async_discover(
        entry,
        async_add_entities,
        lambda data: (
            SomfyPrivacyShutter(entry.runtime_data, device)
            for device in data.devices.values()
            if device.camera and device.has_shutter
        ),
    )


class SomfyPrivacyShutter(SomfyDeviceEntity, CoverEntity):
    """Open or close a camera's privacy shutter on explicit request."""

    _attr_device_class = CoverDeviceClass.SHUTTER
    _attr_translation_key = "privacy_shutter"
    _attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE

    def __init__(self, coordinator: SomfyCoordinator, device: Device) -> None:
        super().__init__(coordinator, device, "privacy_shutter")
        self._command_lock = asyncio.Lock()

    @property
    def is_closed(self) -> bool | None:
        """Return unknown until Somfy reports a shutter position."""
        if (device := self.device) and device.shutter is not None:
            return device.shutter is ShutterState.CLOSED
        return None

    @property
    def current_cover_position(self) -> int | None:
        """Expose confirmed end positions to native Home Assistant controls."""
        if (closed := self.is_closed) is None:
            return None
        return 0 if closed else 100

    async def async_open_cover(self, **kwargs: Any) -> None:
        """Open the privacy shutter explicitly."""
        await self._async_set_shutter(closed=False)

    async def async_close_cover(self, **kwargs: Any) -> None:
        """Close the privacy shutter explicitly."""
        await self._async_set_shutter(closed=True)

    async def _async_set_shutter(self, *, closed: bool) -> None:
        async with self._command_lock:
            await self.coordinator.async_shutter_command(
                self.site_id, self.somfy_device_id, closed=closed
            )
