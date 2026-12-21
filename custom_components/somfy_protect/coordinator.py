"""Poll the Somfy Protect cloud and expose a shared inventory."""

import asyncio
import logging
from collections.abc import Awaitable
from dataclasses import replace
from datetime import timedelta

from aiohttp import ClientSession
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    AuthenticationError,
    Event,
    EventStream,
    Inventory,
    RateLimitError,
    ShutterState,
    SomfyClient,
    SomfyError,
)
from .const import DOMAIN, POLL_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)

type SomfyConfigEntry = ConfigEntry[SomfyCoordinator]


class SomfyCoordinator(DataUpdateCoordinator[Inventory]):
    """Track inventory and account availability."""

    def __init__(self, hass: HomeAssistant, entry: SomfyConfigEntry, client: SomfyClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=POLL_INTERVAL_SECONDS),
            always_update=False,
        )
        self.client = client
        self.account_id = entry.unique_id or entry.entry_id
        self.event_stream: EventStream | None = None
        self.event_refreshes = 0

    async def async_listen_for_events(self, session: ClientSession) -> None:
        """Coalesce push hints and reconcile using the authoritative inventory."""
        pending = asyncio.Event()
        self.event_stream = self.client.event_stream()

        def handle(event: Event) -> None:
            if event.site_id in self.data.sites or (
                event.site_id is None
                and event.device_id is not None
                and any(device_id == event.device_id for _, device_id in self.data.devices)
            ):
                pending.set()

        async def reconcile() -> None:
            while True:
                await pending.wait()
                pending.clear()
                await self.async_request_refresh()
                self.event_refreshes += 1
                await asyncio.sleep(30)

        async with asyncio.TaskGroup() as group:
            refresh = group.create_task(reconcile())
            try:
                await self.event_stream.run(session, pending.set, handle)
            finally:
                refresh.cancel()

    async def _async_update_data(self) -> Inventory:
        try:
            return await self.client.inventory()
        except AuthenticationError:
            raise ConfigEntryAuthFailed("Somfy reauthentication required") from None
        except RateLimitError as error:
            raise UpdateFailed(
                str(error), retry_after=max(POLL_INTERVAL_SECONDS, error.retry_after)
            ) from None
        except SomfyError as error:
            raise UpdateFailed(str(error)) from None

    async def async_command(self, command: Awaitable[None]) -> None:
        """Execute an explicit command before refreshing the cloud state."""
        try:
            await command
        except SomfyError as error:
            await self.async_request_refresh()
            raise HomeAssistantError(str(error)) from None
        await self.async_request_refresh()

    async def async_shutter_command(self, site_id: str, device_id: str, *, closed: bool) -> None:
        """Publish the confirmed device position after issuing one command."""
        if closed and self.event_stream is not None:
            self.event_stream.stop_video(site_id, device_id)
        target = ShutterState.CLOSED if closed else ShutterState.OPEN
        try:
            confirmed = await self.client.set_shutter(site_id, device_id, closed=closed)
        except SomfyError as error:
            raise HomeAssistantError(str(error)) from None
        if not confirmed:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="shutter_unconfirmed"
            )
        key = (site_id, device_id)
        device = self.data.devices.get(key)
        if self.last_update_success and device is not None:
            self.async_set_updated_data(
                replace(
                    self.data, devices={**self.data.devices, key: replace(device, shutter=target)}
                )
            )
