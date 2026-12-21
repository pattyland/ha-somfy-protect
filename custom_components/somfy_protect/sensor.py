"""Numeric diagnostics from the Somfy Protect device status."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, SIGNAL_STRENGTH_DECIBELS, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import DB_METRICS, METRICS, Device
from .coordinator import SomfyConfigEntry, SomfyCoordinator
from .entity import SomfyDeviceEntity, async_discover

PARALLEL_UPDATES = 0

_DIAGNOSTICS = {
    key: SensorEntityDescription(
        key=key,
        translation_key=key,
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=(
            SensorDeviceClass.BATTERY
            if key == "battery_level"
            else SensorDeviceClass.SIGNAL_STRENGTH
            if key in DB_METRICS
            else None
        ),
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS if key in DB_METRICS else PERCENTAGE,
    )
    for key in METRICS
}


async def async_setup_entry(
    hass: HomeAssistant, entry: SomfyConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Discover measured diagnostics for each supported field."""
    async_discover(
        entry,
        async_add_entities,
        lambda data: (
            SomfyDiagnostic(entry.runtime_data, device, _DIAGNOSTICS[key])
            for device in data.devices.values()
            for key in device.metrics
        ),
    )


class SomfyDiagnostic(SomfyDeviceEntity, SensorEntity):
    """Numeric device diagnostics reported by the Somfy cloud."""

    def __init__(
        self, coordinator: SomfyCoordinator, device: Device, description: SensorEntityDescription
    ) -> None:
        super().__init__(coordinator, device, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> int | float | None:
        """Return the current measurement when it was reported."""
        return device.metrics.get(self.entity_description.key) if (device := self.device) else None
