"""HA still-stream snapshot limits and privacy checks."""

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from aiortc import RTCIceServer
from homeassistant.components.camera import CameraEntityFeature
from homeassistant.components.camera.webrtc import WebRTCAnswer, WebRTCError
from homeassistant.exceptions import HomeAssistantError
from webrtc_models import RTCIceServer as HomeAssistantIceServer

from custom_components.somfy_protect.api import PlaybackEnd, ShutterState
from custom_components.somfy_protect.camera import SomfyCamera
from custom_components.somfy_protect.coordinator import SomfyCoordinator

from .conftest import (
    DEVICE,
    DEVICE_PAYLOAD,
    REFRESH_SNAPSHOT,
    SITE,
    SITE_PAYLOAD,
    SNAPSHOT,
    mock_inventory,
    mock_shutter,
    requests,
)
from .test_integration import setup_entry

JPEG = b"\xff\xd8fixture-image\xff\xd9"


@pytest.fixture(autouse=True)
def mock_event_listener(monkeypatch):
    """Keep camera tests offline now that event listening starts automatically."""

    async def listen_for_events(self, session):
        self.event_stream = Mock()

    monkeypatch.setattr(SomfyCoordinator, "async_listen_for_events", listen_for_events)


@pytest.fixture
async def camera_entity(hass, entry, http):
    """Build a camera against the real, mocked coordinator."""
    mock_inventory(http, model="Somfy One")
    await setup_entry(hass, entry)
    coordinator = entry.runtime_data
    device = next(iter(coordinator.data.devices.values()))
    camera = SomfyCamera(coordinator, device)
    camera.hass = hass
    return camera


async def test_shutterless_camera_can_show_an_image(hass, entry, http):
    """Allow images for a camera whose lack of a shutter is confirmed."""
    shutterless = {
        **DEVICE_PAYLOAD,
        "device_definition": {"type": "camera", "label": "Somfy Outdoor Camera"},
        "status": {},
    }
    http.get(SITE, payload={"items": [SITE_PAYLOAD]})
    http.get(f"{SITE}/{SITE_PAYLOAD['site_id']}", payload=SITE_PAYLOAD)
    http.get(f"{SITE}/{SITE_PAYLOAD['site_id']}/device", payload={"items": [shutterless]})
    await setup_entry(hass, entry)
    coordinator = entry.runtime_data
    camera_entity = SomfyCamera(coordinator, next(iter(coordinator.data.devices.values())))
    http.get(DEVICE, payload=shutterless, repeat=True)
    http.post(SNAPSHOT, body=JPEG, content_type="image/jpeg")
    assert camera_entity.is_on
    assert await camera_entity.async_camera_image() == JPEG


@pytest.mark.parametrize(("requested", "effective"), [(0.01, 15.0), (60.0, 60.0)])
async def test_still_preview_interval_and_live_guard(camera_entity, http, requested, effective):
    """Clamp the preview interval and stop the frame callback at a closed shutter."""
    mock_shutter(http, "opened")
    http.post(SNAPSHOT, body=JPEG, content_type="image/jpeg")
    mock_shutter(http, "opened")
    mock_shutter(http, "closed")
    incoming = Mock()
    incoming.transport.is_closing.return_value = False

    async def consume_frames(request, callback, content_type, interval):
        assert request is incoming
        assert content_type == "image/jpeg"
        assert interval == effective
        assert await callback() == JPEG
        assert await callback() is None

    with patch(
        "custom_components.somfy_protect.camera.async_get_still_stream", side_effect=consume_frames
    ):
        await camera_entity.handle_async_still_stream(incoming, requested)

    assert len(requests(http, "GET", DEVICE)) == 3
    assert len(requests(http, "POST", SNAPSHOT)) == 1
    assert not requests(http, "POST", REFRESH_SNAPSHOT)


@pytest.mark.parametrize("model", ["Somfy One", "Somfy Indoor Camera", "Unlisted Camera", None])
async def test_webrtc_is_available_without_model_filter(camera_entity, model):
    """Discovered cameras expose live video regardless of their model label."""
    camera = SomfyCamera(camera_entity.coordinator, replace(camera_entity.device, model=model))
    assert camera.supported_features & CameraEntityFeature.STREAM


async def test_webrtc_passes_home_assistant_ice_servers(hass, camera_entity):
    """Pass Home Assistant's ICE URLs and TURN credentials to the viewer."""
    stun_urls = ["stun:fixture.invalid:3478", "stun:fixture.invalid:80"]
    turn_url = "turn:fixture.invalid:3478"
    hass.config.webrtc.ice_servers = [
        HomeAssistantIceServer(urls=stun_urls),
        HomeAssistantIceServer(
            urls=turn_url, username="fixture-user", credential="fixture-credential"
        ),
    ]
    with patch("custom_components.somfy_protect.camera.Playback") as factory:
        factory.return_value.run = AsyncMock(return_value=PlaybackEnd.VIEWER_DISCONNECTED)
        await camera_entity.async_handle_async_webrtc_offer("offer", "session", Mock())

    factory.assert_called_once_with(
        viewer_ice_servers=[
            RTCIceServer(urls=stun_urls),
            RTCIceServer(urls=turn_url, username="fixture-user", credential="fixture-credential"),
        ]
    )


@pytest.mark.parametrize(
    ("shutter", "online", "poll_ok"),
    [
        (ShutterState.CLOSED, True, True),
        (None, True, True),
        (ShutterState.OPEN, False, True),
        (ShutterState.OPEN, True, False),
    ],
)
async def test_unavailable_or_unconfirmed_camera_avoids_io(
    camera_entity, http, shutter, online, poll_ok
):
    """An unavailable or unconfirmed camera does not use any request budget."""
    coordinator = camera_entity.coordinator
    key, device = next(iter(coordinator.data.devices.items()))
    coordinator.data = replace(
        coordinator.data, devices={key: replace(device, shutter=shutter, online=online)}
    )
    coordinator.last_update_success = poll_ok

    assert not camera_entity.is_on
    assert await camera_entity.async_camera_image() is None
    assert not requests(http, "GET", DEVICE)
    assert not requests(http, "POST", SNAPSHOT)


@pytest.mark.parametrize("disconnected", [True, False])
async def test_disconnected_still_preview_avoids_io(camera_entity, http, disconnected):
    """Check that the client is still connected before attempting a frame."""
    incoming = Mock()
    if disconnected:
        incoming.transport = None
    else:
        incoming.transport.is_closing.return_value = True

    async def consume_frame(request, callback, content_type, interval):
        assert await callback() is None

    with patch(
        "custom_components.somfy_protect.camera.async_get_still_stream",
        new=AsyncMock(side_effect=consume_frame),
    ):
        await camera_entity.handle_async_still_stream(incoming, 15.0)

    assert not requests(http, "GET", DEVICE)
    assert not requests(http, "POST", SNAPSHOT)


@pytest.mark.parametrize("reason", ["unsubscribe", "unknown", "unload", "cancel"])
async def test_webrtc_lifecycle(camera_entity, reason):
    camera = camera_entity
    camera._attr_supported_features = CameraEntityFeature.STREAM
    camera.coordinator.event_stream = Mock()
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def run(*args):
        started.set()
        await stopped.wait()

    with patch("custom_components.somfy_protect.camera.Playback") as factory:
        player = factory.return_value
        player.run = AsyncMock(side_effect=run)
        player.stop.side_effect = stopped.set
        player.candidate = AsyncMock()
        send = Mock()
        handle = camera.async_handle_async_webrtc_offer
        task = asyncio.create_task(handle("offer", "first", send))
        await asyncio.wait_for(started.wait(), 2)
        rejected = Mock()
        await handle("offer", "second", rejected)
        rejected.assert_called_once()
        factory.assert_called_once()
        candidate = Mock(candidate="candidate", sdp_mid="0", sdp_m_line_index=0)
        await camera.async_on_webrtc_candidate("other", candidate)
        player.candidate.assert_not_awaited()
        await camera.async_on_webrtc_candidate("first", candidate)
        player.candidate.assert_awaited_once_with("candidate", "0", 0)
        camera.close_webrtc_session("other")
        player.stop.assert_not_called()
        if reason == "cancel":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            if reason == "unsubscribe":
                camera.close_webrtc_session("first")
            elif reason == "unknown":
                camera.coordinator.last_update_success = False
                with patch.object(camera, "async_write_ha_state"):
                    camera._handle_coordinator_update()
            else:
                await asyncio.wait_for(camera.async_will_remove_from_hass(), 2)
            await asyncio.wait_for(task, 2)
            player.stop.assert_called_once()
        assert camera._playback is None
        if reason == "unsubscribe":
            send.assert_not_called()
            await handle("offer", "next", send)
            assert factory.call_count == 2


async def test_close_revokes_playback_before_unconfirmed_command(camera_entity):
    coordinator = camera_entity.coordinator
    stream = coordinator.event_stream = Mock()
    key = (camera_entity.site_id, camera_entity.somfy_device_id)

    async def close(*args, **kwargs):
        stream.stop_video.assert_called_once_with(*key)
        return False

    with (
        patch.object(coordinator.client, "set_shutter", side_effect=close),
        pytest.raises(HomeAssistantError),
    ):
        await coordinator.async_shutter_command(*key, closed=True)
    stream.stop_video.assert_called_once_with(*key)


async def test_recovery_rechecks_player_after_rest(camera_entity):
    camera = camera_entity
    camera._attr_supported_features = CameraEntityFeature.STREAM
    camera.coordinator.event_stream = Mock()
    entered = asyncio.Event()
    release = asyncio.Event()
    result = []

    async def check(*args):
        entered.set()
        await release.wait()
        return True

    async def run(stream, site, device, ready, *args):
        result.append(await ready(site, device))

    with (
        patch("custom_components.somfy_protect.camera.Playback") as factory,
        patch.object(camera.coordinator.client, "video_ready", side_effect=check),
    ):
        factory.return_value.run = run
        task = asyncio.create_task(camera.async_handle_async_webrtc_offer("offer", "first", Mock()))
        await asyncio.wait_for(entered.wait(), 2)
        camera.close_webrtc_session("first")
        release.set()
        await task
        assert result == [False]


@pytest.mark.parametrize(
    ("reason", "expected_attempts"),
    [
        (PlaybackEnd.CAMERA_DISCONNECTED, 4),
        (PlaybackEnd.MEDIA_STALLED, 4),
        (PlaybackEnd.SHUTTER_CLOSED, 1),
        (PlaybackEnd.SIGNAL_LOST, 1),
        (PlaybackEnd.VIEWER_DISCONNECTED, 1),
    ],
)
async def test_webrtc_recovery_policy(camera_entity, monkeypatch, reason, expected_attempts):
    camera = camera_entity
    camera._attr_supported_features = CameraEntityFeature.STREAM
    camera.coordinator.event_stream = Mock()
    monkeypatch.setattr("custom_components.somfy_protect.camera._RETRY_DELAYS", (0, 0, 0))
    send = Mock()
    attempts = 0

    async def run(stream, site, device, ready, offer, answer):
        nonlocal attempts
        assert await ready(site, device)
        attempts += 1
        if attempts == 1:
            answer("fixture-answer")
        return reason

    with (
        patch("custom_components.somfy_protect.camera.Playback") as factory,
        patch.object(camera.coordinator.client, "video_ready", return_value=True) as ready,
    ):
        player = factory.return_value
        player.run = AsyncMock(side_effect=run)
        player.wait_stopped = AsyncMock()
        await camera.async_handle_async_webrtc_offer("offer", "viewer", send)
    assert attempts == expected_attempts == ready.await_count
    assert [type(entry.args[0]) for entry in send.call_args_list] == [WebRTCAnswer, WebRTCError]
    player.__aexit__.assert_awaited_once()


@pytest.mark.parametrize("reason", ["unsubscribe", "privacy", "freshly_closed"])
async def test_webrtc_retry_requires_a_subscribed_viewer_and_open_shutter(
    camera_entity, monkeypatch, reason
):
    camera = camera_entity
    camera._attr_supported_features = CameraEntityFeature.STREAM
    camera.coordinator.event_stream = Mock()
    monkeypatch.setattr("custom_components.somfy_protect.camera._RETRY_DELAYS", (0.01,))
    delay_started = asyncio.Event()
    stopped = asyncio.Event()
    starts = 0

    async def delay():
        delay_started.set()
        await stopped.wait()

    async def run(stream, site, device, ready, offer, answer):
        nonlocal starts
        if not await ready(site, device):
            raise RuntimeError("Camera unavailable")
        starts += 1
        if starts == 1:
            answer("fixture-answer")
        return PlaybackEnd.CAMERA_DISCONNECTED

    send = Mock()
    with (
        patch("custom_components.somfy_protect.camera.Playback") as factory,
        patch.object(camera.coordinator.client, "video_ready", side_effect=[True, False]) as ready,
    ):
        player = factory.return_value
        player.run = AsyncMock(side_effect=run)
        player.wait_stopped = AsyncMock(side_effect=delay)
        player.stop.side_effect = stopped.set
        task = asyncio.create_task(camera.async_handle_async_webrtc_offer("offer", "viewer", send))
        await asyncio.wait_for(delay_started.wait(), 1)
        if reason == "unsubscribe":
            camera.close_webrtc_session("viewer")
        elif reason == "privacy":
            camera.coordinator.last_update_success = False
            with patch.object(camera, "async_write_ha_state"):
                camera._handle_coordinator_update()
        await asyncio.wait_for(task, 1)
    assert starts == 1
    assert ready.await_count == (2 if reason == "freshly_closed" else 1)
    assert send.call_count == (1 if reason == "unsubscribe" else 2)


async def test_webrtc_retries_after_recovery_timeout(camera_entity, monkeypatch):
    camera = camera_entity
    camera._attr_supported_features = CameraEntityFeature.STREAM
    camera.coordinator.event_stream = Mock()
    monkeypatch.setattr("custom_components.somfy_protect.camera._RETRY_DELAYS", (0, 0, 0))

    with patch("custom_components.somfy_protect.camera.Playback") as factory:
        player = factory.return_value

        async def start(stream, site, device, ready, offer, answer):
            if player.run.await_count == 1:
                answer("fixture-answer")
                return PlaybackEnd.CAMERA_DISCONNECTED
            if player.run.await_count == 2:
                raise TimeoutError
            return PlaybackEnd.STOPPED

        player.run = AsyncMock(side_effect=start)
        player.wait_stopped = AsyncMock()
        await camera.async_handle_async_webrtc_offer("offer", "viewer", Mock())
        assert player.run.await_count == 3


async def test_preview_cancel_before_capture(camera_entity, http):
    """Cancel the viewer while the privacy check is pending."""
    started = asyncio.Event()

    async def pending_check(*args, **kwargs):
        started.set()
        await asyncio.Event().wait()

    http.get(DEVICE, callback=pending_check)
    incoming = Mock()
    incoming.transport.is_closing.return_value = False

    async def consume(request, callback, content_type, interval):
        await callback()

    with patch("custom_components.somfy_protect.camera.async_get_still_stream", consume):
        task = asyncio.create_task(camera_entity.handle_async_still_stream(incoming, 1))
        try:
            await asyncio.wait_for(started.wait(), 2)
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    assert not requests(http, "POST", REFRESH_SNAPSHOT)
    assert not requests(http, "POST", SNAPSHOT)


async def test_preview_rate_limit_stops_capture(camera_entity, http):
    mock_shutter(http, "opened")
    http.post(SNAPSHOT, status=429, headers={"Retry-After": "120"})
    incoming = Mock()
    incoming.transport.is_closing.return_value = False

    async def consume(request, callback, content_type, interval):
        assert await callback() is None

    with patch("custom_components.somfy_protect.camera.async_get_still_stream", consume):
        await camera_entity.handle_async_still_stream(incoming, 1)
        await camera_entity.handle_async_still_stream(incoming, 1)
    assert len(requests(http, "POST", SNAPSHOT)) == 1
    assert not requests(http, "POST", REFRESH_SNAPSHOT)


async def test_quick_reopen_never_refreshes_snapshot(camera_entity, http):
    """Read each guarded preview without triggering a fresh capture."""
    incoming = Mock()
    incoming.transport.is_closing.return_value = False
    for _ in range(2):
        mock_shutter(http, "opened")
        http.post(SNAPSHOT, body=JPEG, content_type="image/jpeg")
        mock_shutter(http, "opened")

    async def consume(request, callback, content_type, interval):
        assert await callback() == JPEG

    with patch("custom_components.somfy_protect.camera.async_get_still_stream", consume):
        for _ in range(2):
            await camera_entity.handle_async_still_stream(incoming, 1)
    assert len(requests(http, "POST", SNAPSHOT)) == 2
    assert len(requests(http, "GET", DEVICE)) == 4
    assert not requests(http, "POST", REFRESH_SNAPSHOT)
