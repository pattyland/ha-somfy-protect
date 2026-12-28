"""Momentary controls for Somfy sirens and active alarms."""

from itertools import chain

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import Device, SirenSound, Site
from .coordinator import SomfyConfigEntry, SomfyCoordinator
from .entity import SomfyDeviceEntity, SomfySiteEntity, async_discover


async def async_setup_entry(
    hass: HomeAssistant, entry: SomfyConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Discover site alarm cancellation and siren test buttons."""
    coordinator = entry.runtime_data
    async_discover(
        entry,
        async_add_entities,
        lambda data: chain(
            (SomfyStopAlarm(coordinator, site) for site in data.sites.values()),
            (
                SomfySirenTest(coordinator, device, sound)
                for device in data.devices.values()
                if device.siren
                for sound in SirenSound
            ),
        ),
    )


class SomfyStopAlarm(SomfySiteEntity, ButtonEntity):
    """Stop the site's active alarm."""

    _attr_translation_key = "stop_alarm"

    def __init__(self, coordinator: SomfyCoordinator, site: Site) -> None:
        super().__init__(coordinator, site, "stop_alarm")

    async def async_press(self) -> None:
        """Request cancellation through the Somfy client."""
        await self.coordinator.async_command(self.coordinator.client.stop_alarm(self.site_id))


class SomfySirenTest(SomfyDeviceEntity, ButtonEntity):
    """Play one test tone on this device."""

    def __init__(self, coordinator: SomfyCoordinator, device: Device, sound: SirenSound) -> None:
        key = f"siren_{sound.name.lower()}"
        super().__init__(coordinator, device, key)
        self._attr_translation_key = key
        self._sound = sound

    async def async_press(self) -> None:
        """Play the selected test sound once."""
        await self.coordinator.async_command(
            self.coordinator.client.test_siren(
                self.site_id, self.somfy_device_id, self._sound.value
            )
        )
