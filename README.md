<img src="custom_components/somfy_protect/brand/icon.png" width="96" alt="Somfy Protect">

# Somfy Protect for Home Assistant

![Beta](https://img.shields.io/badge/status-beta-orange)
[![Release](https://img.shields.io/github/v/release/pattyland/ha-somfy-protect)](https://github.com/pattyland/ha-somfy-protect/releases/latest)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.11%2B-41BDF5?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Marketplace](https://img.shields.io/badge/Marketplace-available-41BDF5?logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=pattyland&repository=ha-somfy-protect&category=integration)
[![Installations](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.somfy_protect.total&label=installations&color=41BDF5&logo=homeassistant&logoColor=white)](https://analytics.home-assistant.io/)
[![License GPL-3.0-only](https://img.shields.io/badge/license-GPL--3.0--only-blue)](LICENSE)

Control your alarm, manage camera privacy and check device health in Home Assistant through the Somfy Protect cloud.

## Features

- **Alarm** — Arm in Away or Night mode, disarm, trigger the panic alarm with **Trigger alarm** or `alarm_control_panel.alarm_trigger`, or press **Stop alarm** to cancel it. Stopping an alarm is separate from changing the armed mode.
- **Siren tests** — Devices that report siren support provide diagnostic buttons for the available test sounds, including a one-second siren test. Enable the individual buttons in the entity settings to use them.
- **Cameras** — View snapshots and WebRTC live video on supported cameras, including cameras without a physical privacy shutter. Use the shutter cover on cameras that have one.
- **Sensors** — Check connectivity, battery level and signal quality where available.

## Device compatibility

| Device | Alarm | Live video | Privacy shutter |
| --- | :---: | :---: | :---: |
| Somfy One | ✅ | ✅ | ✅ |
| Somfy Indoor Camera | N/A | ✅ | ✅ |

✅ Supported · N/A Not applicable.

Other devices and features may also work. Feedback from users with additional Somfy Protect devices is welcome!

## Installation

Somfy Protect is available in the Home Assistant Marketplace.

[![Open the repository in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=pattyland&repository=ha-somfy-protect&category=integration)

1. Open Somfy Protect using the button above.
2. Select **Install**.
3. Sign in with your Somfy Protect account.

Your account must have the **Owner** role in the Somfy Protect app. We recommend using a dedicated account.

## Support

[Report an issue](https://github.com/pattyland/ha-somfy-protect/issues) with your device model, Home Assistant version and integration version. Remove personal information and credentials before sharing logs or screenshots.

## Acknowledgements

This integration is built on [somfy-protect-api](https://github.com/Minims/somfy-protect-api) by [Minims](https://github.com/Minims). Thanks for the great collaboration!

## Disclaimer

This is an unofficial integration and is not affiliated with, endorsed by, or supported by Somfy.

Somfy and Somfy Protect are trademarks of their respective owners.

[License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
