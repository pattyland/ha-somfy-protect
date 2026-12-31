"""Native Somfy cameras."""

import asyncio
import logging

from aiohttp import web
from aiortc import RTCIceServer
from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.components.camera.entity import async_get_still_stream
from homeassistant.components.camera.webrtc import WebRTCAnswer, WebRTCError, WebRTCSendMessage
from homeassistant.components.web_rtc import async_get_ice_servers
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from webrtc_models import RTCIceCandidateInit

from .api import Device, Playback, PlaybackEnd, ShutterState, SomfyError
from .coordinator import SomfyConfigEntry, SomfyCoordinator
from .entity import SomfyDeviceEntity, async_discover

_LOGGER = logging.getLogger(__name__)
_RETRY_DELAYS = (1, 2, 4)
_MAX_RETRIES = 30
_STABLE_PLAYBACK = 30

PARALLEL_UPDATES = 0
PREVIEW_INTERVAL = 15.0


async def async_setup_entry(
    hass: HomeAssistant, entry: SomfyConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Discover compatible snapshot cameras."""
    async_discover(
        entry,
        async_add_entities,
        lambda data: (
            SomfyCamera(entry.runtime_data, device)
            for device in data.devices.values()
            if device.camera
        ),
    )


class SomfyCamera(SomfyDeviceEntity, Camera):
    """A camera with cloud-verified shutter state."""

    _attr_name = None

    def __init__(self, coordinator: SomfyCoordinator, device: Device) -> None:
        Camera.__init__(self)
        SomfyDeviceEntity.__init__(self, coordinator, device, "camera")
        self._playback: Playback | None = None
        self._finished = asyncio.Event()
        self._removing = False
        self._session_id: str | None = None
        self._attr_supported_features = CameraEntityFeature.STREAM

    @property
    def is_on(self) -> bool:
        """Allow preview when the camera is online and its privacy state permits it."""
        device = self.device
        return (
            self.available
            and device is not None
            and (device.has_shutter is False or device.shutter is ShutterState.OPEN)
        )

    async def async_handle_async_webrtc_offer(
        self, offer_sdp: str, session_id: str, send_message: WebRTCSendMessage
    ) -> None:
        """Connect the native player to one guarded library session."""
        stream = self.coordinator.event_stream
        if (
            self._removing
            or not self.supported_features & CameraEntityFeature.STREAM
            or not self.is_on
            or stream is None
            or self._playback
        ):
            send_message(WebRTCError("stream_unavailable", "Live stream unavailable"))
            return

        playback = Playback(
            viewer_ice_servers=[
                RTCIceServer(
                    urls=server.urls, username=server.username, credential=server.credential
                )
                for server in async_get_ice_servers(self.hass)
            ]
        )
        self._playback = playback
        self._session_id = session_id

        def subscribed() -> bool:
            return self._session_id == session_id and self.is_on and not self._removing

        async def ready(site: str, device: str) -> bool:
            return (
                subscribed()
                and await self.coordinator.client.video_ready(site, device)
                and subscribed()
            )

        answered = False

        def answer(sdp: str) -> None:
            nonlocal answered
            if subscribed():
                send_message(WebRTCAnswer(sdp))
                answered = True

        self._finished.clear()
        retries = 0
        clock = asyncio.get_running_loop().time
        try:
            async with playback:
                for attempt in range(_MAX_RETRIES + 1):
                    started = clock()
                    try:
                        reason = await playback.run(
                            stream, self.site_id, self.somfy_device_id, ready, offer_sdp, answer
                        )
                    except TimeoutError:
                        if not attempt or attempt == _MAX_RETRIES or not subscribed():
                            raise
                        reason = None
                    else:
                        if (
                            attempt == _MAX_RETRIES
                            or not answered
                            or not subscribed()
                            or reason
                            not in (PlaybackEnd.CAMERA_DISCONNECTED, PlaybackEnd.MEDIA_STALLED)
                        ):
                            break
                    if reason is not None and clock() - started >= _STABLE_PLAYBACK:
                        retries = 0
                    if retries == len(_RETRY_DELAYS):
                        break
                    try:
                        await asyncio.wait_for(playback.wait_stopped(), _RETRY_DELAYS[retries])
                        break
                    except TimeoutError:
                        if not subscribed():
                            break
                    retries += 1
                    _LOGGER.debug(
                        "Retrying camera playback after %s", reason.value if reason else "timeout"
                    )
            if self._session_id == session_id:
                send_message(WebRTCError("stream_ended", "Live stream ended"))
        except Exception:
            if self._session_id == session_id:
                send_message(WebRTCError("stream_failed", f"Live stream failed ({playback.stage})"))
        finally:
            self._session_id = None
            self._playback = None
            self._finished.set()

    async def async_on_webrtc_candidate(
        self, session_id: str, candidate: RTCIceCandidateInit
    ) -> None:
        """Forward a browser ICE candidate for the current player."""
        if self._session_id != session_id or (playback := self._playback) is None:
            return
        try:
            await playback.candidate(
                candidate.candidate, candidate.sdp_mid, candidate.sdp_m_line_index
            )
        except ValueError, AssertionError:
            playback.stop()

    @callback
    def close_webrtc_session(self, session_id: str) -> None:
        """Terminate the call when the native player unsubscribes."""
        if self._session_id == session_id and self._playback is not None:
            self._session_id = None
            self._playback.stop()

    @callback
    def _handle_coordinator_update(self) -> None:
        if not self.is_on and self._playback is not None:
            self._playback.stop()
        super()._handle_coordinator_update()

    async def async_will_remove_from_hass(self) -> None:
        """Finish closing media before the config entry releases the client."""
        self._removing = True
        try:
            if self._playback is not None:
                self._session_id = None
                self._playback.stop()
                await self._finished.wait()
        finally:
            await super().async_will_remove_from_hass()

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        """Read a snapshot on demand without retaining image bytes."""
        if not self.is_on:
            return None
        try:
            return await self.coordinator.client.snapshot(self.site_id, self.somfy_device_id)
        except SomfyError:
            return None

    async def handle_async_still_stream(
        self, request: web.Request, interval: float
    ) -> web.StreamResponse:
        """Limit the native preview to occasional guarded snapshots."""

        async def next_snapshot() -> bytes | None:
            if request.transport is None or request.transport.is_closing():
                return None
            return await self.async_camera_image()

        return await async_get_still_stream(
            request, next_snapshot, self.content_type, max(PREVIEW_INTERVAL, interval)
        )
