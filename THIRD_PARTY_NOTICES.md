# Third-party notices

This integration uses the GNU General Public License, version 3 only.
See [LICENSE](LICENSE) for the full text and warranty disclaimer.

Earlier revisions included adapted code from Minims and contributors to
[SomfyProtect2MQTT 2026.12.2](https://github.com/Minims/SomfyProtect2MQTT/tree/c2de1ac323fefa7d6e14c23c149b8707597724ab)
and [somfy-protect-api](https://github.com/Minims/somfy-protect-api/tree/0cc1042ddf5e69f340b38e8e4ceddd4b87295ef3).
Those adaptations covered request definitions, OAuth, the event transport,
shutter handling and camera snapshots. The integration maps device data to
Home Assistant platforms and owns entry lifecycle and storage.

This integration depends on [somfy-protect-api 0.4.0](https://github.com/Minims/somfy-protect-api/tree/0.4.0)
under GPL-3.0-only. The package and its media dependencies are installed separately.
