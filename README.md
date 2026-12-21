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

## Without the Supervisor

Home Assistant Container has no add-on store; Firmware Updates then runs as a
container of its own next to Home Assistant. Build it from a release tag:

```yaml
services:
  firmware-updates:
    build: https://github.com/skjall/home-assistant-firmware-updates.git#v0.4.0:firmware_updates # x-release-please-version
    network_mode: host
    restart: unless-stopped
    environment:
      HA_URL: http://127.0.0.1:8123
      HA_TOKEN: <long-lived access token>
      MQTT_URL: mqtt://127.0.0.1:1883
      FIRMWARE_UPDATES_PANEL: /panel
    volumes:
      - ./firmware-updates:/data
      - ./homeassistant/www/firmware-updates:/panel
```

| Variable | What it does |
| --- | --- |
| `HA_URL`, `HA_TOKEN` | Home Assistant's address and a long-lived access token (Profile → Security). Set together. |
| `MQTT_URL` | The broker Zigbee2MQTT publishes to, `mqtt://[user:password@]host[:port]`. Home Assistant lets only administrators subscribe to MQTT; with this the add-on listens to the broker itself. Without it, and without an administrator's token, it learns how an update ended only from the device's state, later. |
| `FIRMWARE_UPDATES_PANEL` | Where the container writes `panel.js`, the sidebar entry: a folder Home Assistant serves under `/local/`. |
| `FIRMWARE_UPDATES_PORT` | The page's port, `8099` unless set. |

The options are the ones of the add-on, written by hand to
`/data/options.json` and read again every half minute, for example
`{"schedule": "window", "window_start": "01:00", "window_end": "06:00"}`.
Without the file the defaults apply.

The sidebar entry, in Home Assistant's `configuration.yaml`:

```yaml
panel_custom:
  - name: firmware-updates-panel
    url_path: firmware-updates
    sidebar_title: Firmware Updates
    sidebar_icon: mdi:update
    module_url: /local/firmware-updates/panel.js
    require_admin: true
```

The panel shows the page from the add-on's port on the host Home Assistant
was opened on, and passes the viewer's sign-in to it; only administrators see
the queue. The page is plain http, which a Home Assistant opened over https may
not frame. For https, put the page behind a reverse proxy with https and name
its address in the entry:

```yaml
    config:
      https_url: https://firmware.example.com/
```

Without it, a Home Assistant opened over https shows a note to open it over
http instead.

## Removal

Settings → Add-ons → **Firmware Updates** → Uninstall. Updates already
installed on your devices stay as they are.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md). The gates come from
[ha-integration-standards](https://github.com/skjall/ha-integration-standards).
