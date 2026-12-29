<img src="custom_components/somfy_protect/brand/icon.png" width="96" alt="Somfy Protect">

# Somfy Protect for Home Assistant

![Beta](https://img.shields.io/badge/status-beta-orange)
[![License GPL-3.0-only](https://img.shields.io/badge/license-GPL--3.0--only-blue)](LICENSE)

Control your alarm, manage camera privacy and check device health in Home Assistant through the Somfy Protect cloud.

## Features

- **Alarm** — Arm in Away or Night mode, disarm, trigger the panic alarm with **Trigger alarm** or `alarm_control_panel.alarm_trigger`, or press **Stop alarm** to cancel it. Stopping an alarm is separate from changing the armed mode.
- **Siren tests** — Devices that report siren support provide diagnostic buttons for the available test sounds, including a one-second siren test. Enable the individual buttons in the entity settings to use them.
- **Cameras** — View snapshots and WebRTC live video on supported cameras, including cameras without a physical privacy shutter. Use the shutter cover on cameras that have one.
- **Sensors** — Check connectivity, battery level and signal quality where available.

## Tested devices

| Device | Alarm control | Panic alarm | Live video | Privacy shutter | Siren tests |
| --- | :---: | :---: | :---: | :---: | :---: |
| Somfy One | ✅ | ✅ | ✅ | ✅ | ✅ |
| Somfy Indoor Camera | | | ✅ | | N/A |

✅ Confirmed working · N/A Not applicable · Empty cells: not yet verified.

Other devices and features may also work. Feedback from users with additional Somfy Protect devices is welcome!

## Installation

The Somfy Protect account you use with Home Assistant must have the **Owner** role in the Somfy Protect app. We recommend using a dedicated account.

[![Open the repository in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=pattyland&repository=ha-somfy-protect&category=integration)

1. Open the repository using the button above. If it’s missing from the public catalog, Home Assistant Marketplace will offer to add it as a custom repository.
2. Install **Somfy Protect**.
3. [Set up Somfy Protect](https://my.home-assistant.io/redirect/config_flow_start/?domain=somfy_protect) and sign in with your Somfy Protect account.

## Support

[Report an issue](https://github.com/pattyland/ha-somfy-protect/issues) with your device model, Home Assistant version and integration version. Remove personal information and credentials before sharing logs or screenshots.

## Acknowledgements

This integration is built on [somfy-protect-api](https://github.com/Minims/somfy-protect-api) by [Minims](https://github.com/Minims). Thanks for the great collaboration!

[License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
