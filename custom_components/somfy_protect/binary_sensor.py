"""Binary diagnostics evidenced by Somfy device telemetry."""

from collections.abc import Iterable

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import Device, Inventory
from .coordinator import SomfyConfigEntry, SomfyCoordinator
from .entity import SomfyDeviceEntity, async_discover

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: SomfyConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Discover connectivity and battery diagnostics from reported fields."""

    def diagnostics(data: Inventory) -> Iterable[BinarySensorEntity]:
        for device in data.devices.values():
            if device.online is not None:
                yield SomfyConnectivity(entry.runtime_data, device)
            if device.battery_low is not None:
                yield SomfyLowBattery(entry.runtime_data, device)

    async_discover(entry, async_add_entities, diagnostics)


class SomfyConnectivity(SomfyDeviceEntity, BinarySensorEntity):
    """Diagnostic connectivity reported by Somfy for this device."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _requires_online = False

    def __init__(self, coordinator: SomfyCoordinator, device: Device) -> None:
        super().__init__(coordinator, device, "connectivity")

    @property
    def is_on(self) -> bool | None:
        """Read connectivity reported in the latest poll."""
        return device.online if (device := self.device) else None


class SomfyLowBattery(SomfyDeviceEntity, BinarySensorEntity):
    """Diagnostic low battery warning."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SomfyCoordinator, device: Device) -> None:
        super().__init__(coordinator, device, "battery_low")

    @property
    def is_on(self) -> bool | None:
        """Read the low-battery flag reported by Somfy."""
        return device.battery_low if (device := self.device) else None
