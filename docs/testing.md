# Architecture and testing

The config entry owns the account client and coordinator. The shared
`somfy-protect-api[webrtc]` dependency handles OAuth, REST, device parsing and
WebSocket frames. The integration owns the config flow, token checkpoints,
cooldown storage, event reconciliation, device registry and entity platforms.
A WebSocket hint requests an inventory refresh. It cannot alone establish
alarm or shutter state. Stable identifiers use account, site and device scope
plus the entity key. Display names must not change these identifiers.

Discovery uses the library's camera and shutter capabilities. An unrecognized
model can still expose camera entities. Unknown shutter position blocks media
access. Keep the cloud checks before and after each snapshot. Add synthetic
positive and negative fixtures when supporting another device family.

## Reproduce the checks

Use a fresh Python 3.14 virtual environment from the repository root.

```sh
python -m pip install -r requirements-test.txt "somfy-protect-api[webrtc]==0.4.2.dev23"
python tools/check_dependency.py
ruff check .
ruff format --check .
mypy
python -m pytest
```

Tests use synthetic data and mocked Somfy responses. Keep external sockets
disabled. Test rate limits with simulated HTTP 429 responses only.
