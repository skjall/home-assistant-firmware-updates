# Firmware Updates

A Home Assistant add-on that installs the firmware updates your Zigbee
(Zigbee2MQTT) and Matter devices offer, one device at a time, at night. It
waits while a device is in use, tries again when an update does not finish,
and shows on its own page what it did and why a device is still waiting.

Everything in detail, as the add-on store shows it:
[firmware_updates/DOCS.md](firmware_updates/DOCS.md).

## Installation

Settings → Add-ons → Add-on store → ⋮ → Repositories, add
`https://github.com/skjall/home-assistant-firmware-updates`, then install
**Firmware Updates** and start it. **Firmware Updates** appears in the
sidebar.

## Configuration

Out of the box it updates between 01:00 and 06:00, one Zigbee and one Matter
device at a time, and waits while a device is in use. Every option is
described in [firmware_updates/DOCS.md](firmware_updates/DOCS.md#options).

## Removal

Settings → Add-ons → **Firmware Updates** → Uninstall. Updates already
installed on your devices stay as they are.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md). The gates come from
[ha-integration-standards](https://github.com/skjall/ha-integration-standards).
