"""Momentary controls for Somfy sirens and active alarms."""

from itertools import chain

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import Device, SirenSound, Site
from .coordinator import SomfyConfigEntry, SomfyCoordinator
from .entity import SomfyDeviceEntity, SomfySiteEntity, async_discover


async def async_setup_entry(
    hass: HomeAssistant, entry: SomfyConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Discover site alarm controls and device siren tests."""
    coordinator = entry.runtime_data
    async_discover(
        entry,
        async_add_entities,
        lambda data: chain(
            (
                button(coordinator, site)
                for site in data.sites.values()
                for button in (SomfyTriggerAlarm, SomfyStopAlarm)
            ),
            (
                SomfySirenTest(coordinator, device, sound)
                for device in data.devices.values()
                if device.siren
                for sound in SirenSound
            ),
        ),
    )


class SomfyTriggerAlarm(SomfySiteEntity, ButtonEntity):
    """Trigger the site's panic alarm."""

    _attr_translation_key = "trigger_alarm"

    def __init__(self, coordinator: SomfyCoordinator, site: Site) -> None:
        super().__init__(coordinator, site, "trigger_alarm")

    async def async_press(self) -> None:
        """Trigger the panic alarm through the Somfy client."""
        await self.coordinator.async_command(self.coordinator.client.trigger_alarm(self.site_id))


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

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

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
