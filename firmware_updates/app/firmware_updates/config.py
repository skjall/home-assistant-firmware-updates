"""The add-on's options, as the Supervisor writes them.

Without a Supervisor the add-on runs as a plain container next to Home
Assistant: HA_URL and HA_TOKEN name the instance and a long-lived access token,
and the options file is written by hand in the data directory.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import time
from enum import StrEnum
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

OPTIONS_FILE = Path("/data/options.json")
DATA_DIR = Path("/data")


class Protocol(StrEnum):
    """The radio networks an update travels over, each with its own limit."""

    ZIGBEE = "zigbee"
    MATTER = "matter"


class Schedule(StrEnum):
    """When the queue may start an update."""

    WINDOW = "window"
    ALWAYS = "always"


class InUse(StrEnum):
    """What happens to a device that is being used when its turn comes."""

    WAIT = "wait"
    UPDATE = "update"


@dataclass(frozen=True, slots=True)
class Options:
    """Everything the add-on can be told, with the defaults the brief settled."""

    schedule: Schedule = Schedule.WINDOW
    window_start: time = time(1, 0)
    window_end: time = time(6, 0)
    devices_in_use: InUse = InUse.WAIT
    #: The load, in watts, above which a device that measures its power is in
    #: use. Standby stays at or below it; a running appliance does not.
    in_use_load: float = 5.0
    concurrency: dict[Protocol, int] = field(
        default_factory=lambda: dict.fromkeys(Protocol, 1)
    )
    #: The Supervisor's default ingress port, where it sends the page.
    port: int = 8099
    supervisor_url: str = "http://supervisor"
    supervisor_token: str | None = None
    #: Set together when no Supervisor is there: Home Assistant's own address
    #: and a long-lived access token of a user who may read the registries.
    homeassistant_url: str | None = None
    homeassistant_token: str | None = None
    #: The MQTT broker Zigbee2MQTT publishes to, for a Home Assistant that does
    #: not let the add-on's user subscribe to MQTT (only administrators may).
    mqtt_url: str | None = None
    #: Where Home Assistant serves the panel file from, so the page appears in
    #: its sidebar without ingress; None leaves the file unwritten.
    panel_dir: Path | None = None
    data_dir: Path = DATA_DIR
    options_file: Path = OPTIONS_FILE

    @property
    def standalone(self) -> bool:
        """True when the add-on runs without a Supervisor."""
        return self.homeassistant_url is not None

    @property
    def token(self) -> str | None:
        """The token the add-on signs in to Home Assistant with."""
        return self.homeassistant_token if self.standalone else self.supervisor_token

    @property
    def core_websocket_url(self) -> str:
        """Home Assistant's websocket: its own, or through the Supervisor proxy."""
        if self.standalone:
            base = str(self.homeassistant_url).rstrip("/").replace("http", "ws", 1)
            return f"{base}/api/websocket"
        base = self.supervisor_url.replace("http", "ws", 1)
        return f"{base}/core/websocket"


def _time(raw: Any, default: time) -> time:
    """Read "HH:MM"; the option schema already refuses anything else."""
    if not raw:
        return default
    hours, minutes = str(raw).split(":")
    return time(int(hours), int(minutes))


def with_settings(options: Options, raw: Mapping[str, Any]) -> Options:
    """Return options with the user's settings from raw; the rest stays.

    Settings are what the user sets on the add-on's configuration page; the
    port, the Supervisor and the data directory come from the environment.
    """
    defaults = Options()
    return replace(
        options,
        schedule=Schedule(raw.get("schedule", defaults.schedule)),
        window_start=_time(raw.get("window_start"), defaults.window_start),
        window_end=_time(raw.get("window_end"), defaults.window_end),
        devices_in_use=InUse(raw.get("devices_in_use", defaults.devices_in_use)),
        in_use_load=float(raw.get("in_use_load", defaults.in_use_load)),
        concurrency={
            protocol: int(
                raw.get(f"{protocol}_concurrency", defaults.concurrency[protocol])
            )
            for protocol in Protocol
        },
    )


def load_options(
    path: Path = OPTIONS_FILE, env: dict[str, str] | None = None
) -> Options:
    """Read the options the Supervisor wrote, plus the token from the environment."""
    environ = os.environ if env is None else env
    url = environ.get("HA_URL") or None
    token = environ.get("HA_TOKEN") or None
    if (url is None) != (token is None):
        # One without the other would quietly fall back to the Supervisor,
        # which is not there: say which half is missing instead.
        missing = "HA_TOKEN" if token is None else "HA_URL"
        raise SystemExit(f"{missing} is missing: HA_URL and HA_TOKEN go together")
    panel = environ.get("FIRMWARE_UPDATES_PANEL") or None
    broker = environ.get("MQTT_URL") or None
    if broker is not None:
        address = urlparse(broker)
        if address.scheme != "mqtt" or not address.hostname:
            raise SystemExit(f"MQTT_URL {broker!r} is not mqtt://host[:port]")
    defaults = Options()
    return with_settings(
        Options(
            port=int(environ.get("FIRMWARE_UPDATES_PORT", str(defaults.port))),
            supervisor_url=environ.get("SUPERVISOR_URL", defaults.supervisor_url),
            supervisor_token=environ.get("SUPERVISOR_TOKEN"),
            homeassistant_url=url,
            homeassistant_token=token,
            mqtt_url=broker,
            panel_dir=Path(panel) if panel else None,
            data_dir=Path(environ.get("FIRMWARE_UPDATES_DATA", str(DATA_DIR))),
            options_file=path,
        ),
        read_settings(path),
    )


def read_settings(path: Path) -> dict[str, Any]:
    """Return the settings in the options file; none when there is no file yet."""
    if not path.exists():
        return {}
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return raw
