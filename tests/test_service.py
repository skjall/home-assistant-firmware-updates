"""The add-on staying connected, end to end against a fake Home Assistant."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest
from aiohttp.test_utils import TestServer

from firmware_updates import service
from firmware_updates.config import Options, Schedule
from firmware_updates.web import app as web_app

from .conftest import FakeHome
from .fake_websocket import TOKEN, FakeCore

Server = Callable[..., Awaitable[TestServer]]


class Stop(Exception):
    """Ends the otherwise endless reconnect loop."""


async def stop(_seconds: float) -> None:
    raise Stop


def options(server: TestServer, data: Path) -> Options:
    return Options(
        schedule=Schedule.ALWAYS,
        supervisor_url=str(server.make_url("")).rstrip("/"),
        supervisor_token=TOKEN,
        data_dir=data,
        # Any free port: tests may run side by side.
        port=0,
    )


async def test_the_add_on_connects_reads_and_starts_an_update(
    home: FakeHome,
    aiohttp_server: Server,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    light = home.zigbee("Hall Light")
    core = FakeCore(home)
    server = await aiohttp_server(core.app())
    monkeypatch.setattr(service, "TICK", 0.01)
    monkeypatch.setattr(service.asyncio, "sleep", stop)

    with pytest.raises(Stop):
        await service.run(options(server, tmp_path))

    installs = [c for c in core.received if c["type"] == "call_service"]
    assert [c["target"]["entity_id"] for c in installs] == [light]
    assert (tmp_path / "queue.json").exists()


async def test_without_mqtt_the_queue_still_runs(
    home: FakeHome,
    aiohttp_server: Server,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    light = home.matter("Window Sensor")
    core = FakeCore(home)
    core.mqtt = False
    server = await aiohttp_server(core.app())
    monkeypatch.setattr(service, "TICK", 0.01)
    monkeypatch.setattr(service.asyncio, "sleep", stop)

    with pytest.raises(Stop):
        await service.run(options(server, tmp_path))

    installs = [c for c in core.received if c["type"] == "call_service"]
    assert [c["target"]["entity_id"] for c in installs] == [light]


async def test_an_unreachable_home_assistant_is_tried_again(
    aiohttp_server: Server, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from aiohttp import web

    server = await aiohttp_server(web.Application())
    monkeypatch.setattr(service.asyncio, "sleep", stop)

    with pytest.raises(Stop):
        await service.run(options(server, tmp_path))


async def test_without_a_token_it_is_not_an_add_on(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="SUPERVISOR_TOKEN"):
        await service.run(Options(data_dir=tmp_path))


def standalone(server: TestServer, data: Path, **changes: object) -> Options:
    """Options for the add-on run without a Supervisor, next to Home Assistant."""
    return dataclasses.replace(
        options(server, data),
        supervisor_token=None,
        homeassistant_url=str(server.make_url("")).rstrip("/"),
        homeassistant_token=TOKEN,
        options_file=data / "options.json",
        **changes,  # type: ignore[arg-type]
    )


async def test_without_a_supervisor_home_assistant_is_reached_directly(
    home: FakeHome,
    aiohttp_server: Server,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    light = home.zigbee("Hall Light")
    core = FakeCore(home)
    server = await aiohttp_server(core.app())
    monkeypatch.setattr(service, "TICK", 0.01)
    monkeypatch.setattr(service.asyncio, "sleep", stop)
    # Without the file the defaults apply, and their window may be closed now.
    (tmp_path / "options.json").write_text(json.dumps({"schedule": "always"}))

    with pytest.raises(Stop):
        await service.run(standalone(server, tmp_path))

    installs = [c for c in core.received if c["type"] == "call_service"]
    assert [c["target"]["entity_id"] for c in installs] == [light]


async def test_without_a_supervisor_the_options_file_is_read_again(
    home: FakeHome,
    aiohttp_server: Server,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import datetime

    home.zigbee("Hall Light")
    core = FakeCore(home)
    server = await aiohttp_server(core.app())
    monkeypatch.setattr(service, "TICK", 0.01)
    # Written after the start: the queue opened with "always" must not keep it.
    (tmp_path / "options.json").write_text(
        json.dumps(
            {"schedule": "window", "window_start": "01:00", "window_end": "06:00"}
        )
    )
    noon = datetime.fromisoformat("2026-01-15T12:00:00+01:00")

    with pytest.raises(TimeoutError):
        await asyncio.wait_for(
            service.run(standalone(server, tmp_path), clock=lambda: noon), 0.5
        )

    assert [c for c in core.received if c["type"] == "call_service"] == []


async def test_without_a_supervisor_the_panel_is_written_with_the_port(
    home: FakeHome,
    aiohttp_server: Server,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    static = tmp_path / "static"
    static.mkdir()
    (static / "panel.js").write_text('const PORT = "__FIRMWARE_UPDATES_PORT__";')
    monkeypatch.setattr(web_app, "STATIC", static)
    core = FakeCore(home)
    server = await aiohttp_server(core.app())
    www = tmp_path / "www" / "firmware-updates"

    # Nothing to update, so the connection stays open: stop it after a while.
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(
            service.run(standalone(server, tmp_path, panel_dir=www, port=0)), 0.5
        )

    assert (www / "panel.js").read_text() == 'const PORT = "0";'


async def test_with_a_broker_zigbee2mqtt_is_heard_there_not_through_home_assistant(
    home: FakeHome,
    aiohttp_server: Server,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home.zigbee("Hall Light")
    core = FakeCore(home)
    server = await aiohttp_server(core.app())
    monkeypatch.setattr(service.asyncio, "sleep", stop)
    (tmp_path / "options.json").write_text(json.dumps({"schedule": "always"}))
    heard: list[str] = []

    async def listen(url: str, *_args: object) -> None:
        heard.append(url)
        await asyncio.Event().wait()

    monkeypatch.setattr(service.mqtt, "listen", listen)

    with pytest.raises(Stop):
        await service.run(standalone(server, tmp_path, mqtt_url="mqtt://192.0.2.10"))

    assert heard == ["mqtt://192.0.2.10"]
    assert [c for c in core.received if c["type"] == "mqtt/subscribe"] == []


def test_local_now_carries_a_time_zone() -> None:
    assert service.local_now().tzinfo is not None


async def test_a_window_saved_without_a_restart_holds_the_queue(
    home: FakeHome,
    aiohttp_server: Server,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import datetime

    home.zigbee("Hall Light")
    core = FakeCore(home)
    core.settings = {
        "schedule": "window",
        "window_start": "01:00",
        "window_end": "06:00",
    }
    server = await aiohttp_server(core.app())
    monkeypatch.setattr(service, "TICK", 0.01)
    noon = datetime.fromisoformat("2026-01-15T12:00:00+01:00")

    # Nothing starts, so the connection stays open: give the queue a few
    # steps and then stop it.
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(
            service.run(options(server, tmp_path), clock=lambda: noon), 0.5
        )

    assert [c for c in core.received if c["type"] == "call_service"] == []


async def test_options_that_cannot_be_read_stay_as_they_were(
    home: FakeHome,
    aiohttp_server: Server,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    light = home.zigbee("Hall Light")
    core = FakeCore(home)
    server = await aiohttp_server(core.app())
    monkeypatch.setattr(service, "TICK", 0.01)
    monkeypatch.setattr(service.asyncio, "sleep", stop)

    with pytest.raises(Stop):
        await service.run(options(server, tmp_path))

    installs = [c for c in core.received if c["type"] == "call_service"]
    assert [c["target"]["entity_id"] for c in installs] == [light]
