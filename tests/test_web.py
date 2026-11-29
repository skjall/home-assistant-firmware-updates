"""The page's server: what it answers, and to whom."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from pytest_aiohttp import AiohttpClient

from firmware_updates import policy
from firmware_updates.homeassistant import Refused
from firmware_updates.web import app as web_app
from firmware_updates.web import create_app

from .conftest import NOON, FakeHome, Queue


@pytest.fixture
def static(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # The real static files are a build output and may not exist.
    directory = tmp_path / "static"
    directory.mkdir()
    (directory / "index.html").write_text("<h1>Firmware Updates</h1>", "utf-8")
    (directory / "app.js").write_text("console.log(1)", "utf-8")
    monkeypatch.setattr(web_app, "STATIC", directory)
    return directory


@pytest.fixture
def translations(tmp_path: Path) -> Path:
    directory = tmp_path / "ui"
    directory.mkdir()
    for language, word in (("en", "Waiting"), ("de", "Wartet")):
        (directory / f"{language}.json").write_text(
            json.dumps({"section": {"waiting": word}}), "utf-8"
        )
    (directory / "notes.txt").write_text("not a language", "utf-8")
    return directory


def build(
    queue: Queue,
    translations: Path,
    *,
    remote: str = "172.30.32.2",
    trust_all: bool = False,
) -> web.Application:
    """The app, seen from ``remote`` as the ingress proxy would reach it."""
    app = create_app(queue.engine, trust_all=trust_all, translations=translations)

    @web.middleware
    async def from_remote(
        request: web.Request,
        handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
    ) -> web.StreamResponse:
        return await handler(request.clone(remote=remote))

    app.middlewares.insert(0, from_remote)
    return app


async def answer(
    client: AiohttpClient, queue: Queue, translations: Path
) -> dict[str, Any]:
    response = await (await client(build(queue, translations))).get("/api/queue")
    assert response.status == 200
    body: dict[str, Any] = await response.json()
    return body


async def test_a_running_update_shows_its_progress(
    home: FakeHome, queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    plug = home.zigbee("Living Room Plug")
    await queue.step()
    home.set(plug, in_progress=True, update_percentage=42)
    await queue.step()
    queue.engine.connected = True

    body = await answer(aiohttp_client, queue, translations)

    assert body["connected"] is True
    (running,) = body["running"]
    assert running["entity_id"] == plug
    assert running["name"] == "Living Room Plug"
    assert running["protocol"] == "zigbee"
    assert (running["installed"], running["latest"]) == ("1.0", "1.1")
    assert running["progress"] == 42
    assert running["attempt"] == 1
    assert running["by_hand"] is False
    assert running["since"] is not None


async def test_an_update_started_by_hand_runs_without_a_number(
    home: FakeHome, queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    light = home.zigbee("Hall Light")
    home.set(light, in_progress=True, update_percentage=True)
    await queue.step()

    (running,) = (await answer(aiohttp_client, queue, translations))["running"]

    assert running["by_hand"] is True
    assert running["progress"] is None
    assert (running["since"], running["attempt"]) == (None, None)


async def test_waiting_devices_carry_their_reason_and_time(
    home: FakeHome, queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    light = home.zigbee("Hall Light")
    queue.clock.now = NOON
    await queue.step()

    body = await answer(aiohttp_client, queue, translations)

    (waiting,) = body["waiting"]
    assert waiting["entity_id"] == light
    assert waiting["reason"] == "outside_window"
    assert waiting["at"] == "2026-01-16T01:00:00+00:00"
    assert waiting["attempts"] == 0
    assert body["schedule"] == {
        "mode": "window",
        "start": "01:00",
        "end": "06:00",
    }


async def test_the_history_is_newest_first_and_says_what_follows(
    home: FakeHome, queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    light = home.zigbee("Hall Light")
    for _ in range(policy.MAX_ATTEMPTS):
        home.errors.append(Refused("Device is busy"))
        await queue.step()
        await queue.step()
        queue.clock.advance(hours=24, minutes=1)
    home.devices[0]["name_by_user"] = "Ceiling"
    await queue.step()

    history = (await answer(aiohttp_client, queue, translations))["history"]

    assert [h["outcome"] for h in history[:3]] == ["gave_up", "refused", "refused"]
    gave_up, last, earlier = history[:3]
    assert gave_up["retried"] is False
    assert last["retried"] is False
    assert earlier["retried"] is True
    assert last["detail"] == "Device is busy"
    # Named as the device is called today.
    assert gave_up["name"] == "Ceiling"
    assert gave_up["device_id"] == home.device_of(light)


async def test_a_device_gone_from_home_assistant_keeps_its_old_name(
    home: FakeHome, queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    light = home.zigbee("Hall Light")
    await queue.step()
    home.set(light, "off", installed_version="1.1", in_progress=False)
    await queue.step()
    home.remove(light)
    await queue.step()

    (done,) = (await answer(aiohttp_client, queue, translations))["history"]

    assert (done["outcome"], done["name"], done["device_id"]) == (
        "done",
        "Hall Light",
        None,
    )
    assert done["retried"] is False


async def test_only_ingress_may_ask(
    queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    for remote in ("192.0.2.10", "not an address"):
        client = await aiohttp_client(build(queue, translations, remote=remote))
        response = await client.get("/api/queue")
        assert response.status == 403


async def test_trust_all_lets_anyone_ask(
    queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    app = build(queue, translations, remote="192.0.2.10", trust_all=True)
    response = await (await aiohttp_client(app)).get("/api/queue")
    assert response.status == 200


async def test_the_page_and_its_words(
    queue: Queue,
    translations: Path,
    static: Path,
    aiohttp_client: AiohttpClient,
) -> None:
    client = await aiohttp_client(build(queue, translations))

    page = await client.get("/")
    assert page.status == 200
    assert "Firmware Updates" in await page.text()
    assert page.headers["Cache-Control"] == "no-cache"

    bundle = await client.get("/static/app.js")
    assert bundle.status == 200

    assert await (await client.get("/api/languages")).json() == ["de", "en"]
    words = await client.get("/api/i18n/de")
    assert json.loads(await words.text()) == {"section": {"waiting": "Wartet"}}
    for missing in ("fr", "../en", "toolonglanguage"):
        assert (await client.get(f"/api/i18n/{missing}")).status == 404

    body = await (await client.get("/api/queue")).json()
    assert body["build"] == hashlib.sha256(b"console.log(1)").hexdigest()[:12]


def test_without_a_build_there_is_no_version(tmp_path: Path) -> None:
    assert web_app.page_version(tmp_path) is None
