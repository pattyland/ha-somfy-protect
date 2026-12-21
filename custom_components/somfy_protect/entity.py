"""Common Somfy entity behavior and discovery."""

from collections.abc import Callable, Iterable

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo, async_get
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import Device, Inventory, Site
from .const import DOMAIN
from .coordinator import SomfyConfigEntry, SomfyCoordinator


def site_identifier(account_id: str, site_id: str) -> str:
    """Return a registry identifier independent of the API client."""
    return f"{account_id}:site:{site_id}"


def device_identifier(account_id: str, site_id: str, device_id: str) -> str:
    """Return a registry identifier scoped to the Somfy site."""
    return f"{account_id}:device:{site_id}:{device_id}"


@callback
def async_track_devices(hass: HomeAssistant, entry: SomfyConfigEntry) -> None:
    """Register discovered resources even if they expose no supported entity."""
    registry = async_get(hass)
    coordinator = entry.runtime_data

    @callback
    def async_register() -> None:
        if not coordinator.last_update_success:
            return
        site_registry_ids = {}
        for site in coordinator.data.sites.values():
            registered = registry.async_get_or_create(
                config_entry_id=entry.entry_id,
                identifiers={(DOMAIN, site_identifier(coordinator.account_id, site.id))},
                manufacturer="Somfy",
                model="Somfy Protect",
                name=site.name,
            )
            site_registry_ids[site.id] = registered.id
        for device in coordinator.data.devices.values():
            identifier = device_identifier(coordinator.account_id, device.site_id, device.id)
            registry.async_get_or_create(
                config_entry_id=entry.entry_id,
                identifiers={(DOMAIN, identifier)},
                via_device_id=site_registry_ids[device.site_id],
                manufacturer="Somfy",
                name=device.name,
                model=device.model,
                sw_version=device.version,
            )

    async_register()
    entry.async_on_unload(coordinator.async_add_listener(async_register))


@callback
def async_discover(
    entry: SomfyConfigEntry,
    async_add_entities: AddEntitiesCallback,
    factory: Callable[[Inventory], Iterable[Entity]],
) -> None:
    """Add newly discovered entities without replacing existing registry IDs."""
    coordinator = entry.runtime_data
    added: set[str] = set()

    @callback
    def async_add_discovered() -> None:
        if not coordinator.last_update_success:
            return
        new = []
        for entity in factory(coordinator.data):
            unique_id = entity.unique_id
            if unique_id is not None and unique_id not in added:
                added.add(unique_id)
                new.append(entity)
        if new:
            async_add_entities(new)

    async_add_discovered()
    entry.async_on_unload(coordinator.async_add_listener(async_add_discovered))


class SomfySiteEntity(CoordinatorEntity[SomfyCoordinator]):
    """Base entity attached to a location."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SomfyCoordinator, site: Site, key: str) -> None:
        super().__init__(coordinator)
        self.site_id = site.id
        identifier = site_identifier(coordinator.account_id, site.id)
        self._attr_unique_id = f"{identifier}:{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, identifier)})

    @property
    def site(self) -> Site | None:
        """Return the site only if it is in the current inventory."""
        return self.coordinator.data.sites.get(self.site_id)

    @property
    def available(self) -> bool:
        """Return whether the cloud provides current data for the site."""
        return super().available and self.site is not None


class SomfyDeviceEntity(CoordinatorEntity[SomfyCoordinator]):
    """Base entity attached to a Somfy device."""

    _attr_has_entity_name = True
    _requires_online = True

    def __init__(self, coordinator: SomfyCoordinator, device: Device, key: str) -> None:
        super().__init__(coordinator)
        self.site_id = device.site_id
        self.somfy_device_id = device.id
        identifier = device_identifier(coordinator.account_id, device.site_id, device.id)
        self._attr_unique_id = f"{identifier}:{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, identifier)})

    @property
    def device(self) -> Device | None:
        """Return the device only if it is in the current inventory."""
        return self.coordinator.data.devices.get((self.site_id, self.somfy_device_id))

    @property
    def available(self) -> bool:
        """Distinguish a missing device from an explicitly offline one."""
        device = self.device
        return (
            super().available
            and device is not None
            and (not self._requires_online or device.online is not False)
        )
