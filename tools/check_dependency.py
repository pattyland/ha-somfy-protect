"""Check the installed Somfy package against the integration manifest."""

import json
from importlib.metadata import distribution
from pathlib import Path

from somfy_protect_api.async_client import SomfyClient
from somfy_protect_api.events import EventStream, event_redirect_trace
from somfy_protect_api.playback import Playback

MANIFEST = Path(__file__).resolve().parents[1] / "custom_components/somfy_protect/manifest.json"


def main() -> None:
    """Verify the exact index dependency and public capabilities used by Home Assistant."""
    package = distribution("somfy-protect-api")
    requirements = json.loads(MANIFEST.read_text())["requirements"]
    if requirements != [f"somfy-protect-api[webrtc]=={package.version}"]:
        raise SystemExit("Installed version does not match the manifest")
    if package.read_text("direct_url.json") or "webrtc" not in package.metadata.get_all(
        "Provides-Extra", []
    ):
        raise SystemExit("Expected an index release with WebRTC support")
    for method in (
        "inventory",
        "login",
        "event_stream",
        "set_security",
        "set_shutter",
        "snapshot",
        "video_ready",
        "close",
        "diagnostics",
    ):
        if not callable(getattr(SomfyClient, method, None)):
            raise SystemExit(f"Missing client method {method}")
    if not all(map(callable, (EventStream.run, event_redirect_trace, Playback.run))):
        raise SystemExit("Missing event or playback support")


if __name__ == "__main__":
    main()
