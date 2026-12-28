"""Native Somfy location alarm panels."""

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import SecurityLevel, Site
from .coordinator import SomfyConfigEntry, SomfyCoordinator
from .entity import SomfySiteEntity, async_discover

_STATES = {
    SecurityLevel.DISARMED: AlarmControlPanelState.DISARMED,
    SecurityLevel.ARMED: AlarmControlPanelState.ARMED_AWAY,
    SecurityLevel.PARTIAL: AlarmControlPanelState.ARMED_NIGHT,
}


async def async_setup_entry(
    hass: HomeAssistant, entry: SomfyConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Discover one alarm panel per Somfy site."""
    async_discover(
        entry,
        async_add_entities,
        lambda data: (SomfyAlarm(entry.runtime_data, site) for site in data.sites.values()),
    )


class SomfyAlarm(SomfySiteEntity, AlarmControlPanelEntity):
    """Alarm panel for a single site."""

    _attr_name = None
    _attr_code_arm_required = False
    _attr_supported_features = (
        AlarmControlPanelEntityFeature.ARM_AWAY
        | AlarmControlPanelEntityFeature.ARM_NIGHT
        | AlarmControlPanelEntityFeature.TRIGGER
    )

    def __init__(self, coordinator: SomfyCoordinator, site: Site) -> None:
        super().__init__(coordinator, site, "alarm")

    @property
    def alarm_state(self) -> AlarmControlPanelState | None:
        """Map only security levels reported by the cloud."""
        site = self.site
        return _STATES.get(site.level) if site and site.level is not None else None

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        """Disarm explicitly."""
        await self._async_set_security(SecurityLevel.DISARMED)

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        """Arm all zones explicitly."""
        await self._async_set_security(SecurityLevel.ARMED)

    async def async_alarm_arm_night(self, code: str | None = None) -> None:
        """Enable Somfy's partial arming mode explicitly."""
        await self._async_set_security(SecurityLevel.PARTIAL)

    async def async_alarm_trigger(self, code: str | None = None) -> None:
        """Trigger the site panic alarm."""
        await self.coordinator.async_command(self.coordinator.client.trigger_alarm(self.site_id))

    async def _async_set_security(self, level: SecurityLevel) -> None:
        await self.coordinator.async_command(
            self.coordinator.client.set_security(self.site_id, level)
        )
