"""Options as the Supervisor writes them."""

from __future__ import annotations

import json
from datetime import time
from pathlib import Path

from firmware_updates.config import InUse, Options, Protocol, Schedule, load_options


def test_defaults_without_an_options_file(tmp_path: Path) -> None:
    options = load_options(tmp_path / "missing.json", env={})

    assert options == Options()
    assert options.concurrency == {Protocol.ZIGBEE: 1, Protocol.MATTER: 1}
    assert options.supervisor_token is None


def test_every_option_is_read(tmp_path: Path) -> None:
    path = tmp_path / "options.json"
    path.write_text(
        json.dumps(
            {
                "schedule": "always",
                "window_start": "22:30",
                "window_end": "04:15",
                "devices_in_use": "update",
                "zigbee_concurrency": 2,
                "matter_concurrency": 0,
            }
        )
    )

    options = load_options(
        path,
        env={
            "SUPERVISOR_TOKEN": "token",
            "SUPERVISOR_URL": "http://supervisor.test",
            "FIRMWARE_UPDATES_DATA": str(tmp_path),
            "FIRMWARE_UPDATES_PORT": "8100",
        },
    )

    assert options.schedule is Schedule.ALWAYS
    assert (options.window_start, options.window_end) == (time(22, 30), time(4, 15))
    assert options.devices_in_use is InUse.UPDATE
    assert options.concurrency == {Protocol.ZIGBEE: 2, Protocol.MATTER: 0}
    assert options.core_websocket_url == "ws://supervisor.test/core/websocket"
    assert options.data_dir == tmp_path
    assert options.port == 8100


def scalar(raw: str) -> object:
    """Read one YAML scalar as release-please and people write it: quoted or not."""
    value = raw.strip()
    if value[:1] in ("'", '"'):
        return value[1:-1]
    try:
        return json.loads(value)
    except ValueError:
        return value


def test_the_defaults_are_the_ones_the_supervisor_writes(tmp_path: Path) -> None:
    """config.yaml is what users get; the dataclass must not drift from it."""
    lines = (Path(__file__).parent.parent / "firmware_updates/config.yaml").read_text()
    block = lines.split("\noptions:\n", 1)[1].split("\nschema:", 1)[0]
    written = {
        key.strip(): scalar(value)
        for key, value in (line.split(":", 1) for line in block.splitlines())
    }
    path = tmp_path / "options.json"
    path.write_text(json.dumps(written))

    assert load_options(path, env={}) == Options()
