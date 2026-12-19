"""The page's server: what it answers, and to whom."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from pytest_aiohttp import AiohttpClient

from firmware_updates import policy
from firmware_updates.config import Protocol
from firmware_updates.homeassistant import Refused
from firmware_updates.inventory import Target
from firmware_updates.store import Event, Outcome
from firmware_updates.web import app as web_app
from firmware_updates.web import create_app
from firmware_updates.web.login import Unreachable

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
    assert running["since"] is None


async def test_waiting_devices_carry_their_reason_and_time(
    home: FakeHome, queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    light = home.zigbee("Hall Light")
    queue.clock.now = NOON
    await queue.step()

    body = await answer(aiohttp_client, queue, translations)

    (group,) = body["waiting"]
    assert group["reason"] == "outside_window"
    assert group["at"] == "2026-01-16T01:00:00+00:00"
    (waiting,) = group["devices"]
    assert waiting["entity_id"] == light
    assert waiting["reason"] == "outside_window"
    assert waiting["at"] == "2026-01-16T01:00:00+00:00"
    assert waiting["cause"] is None
    assert body["schedule"] == {
        "mode": "window",
        "start": "01:00",
        "end": "06:00",
    }


def decision(
    name: str, at: datetime | None, reason: policy.Reason = policy.Reason.RETRY
) -> policy.Decision:
    target = Target(
        f"update.{name}",
        None,
        Protocol.ZIGBEE,
        name,
        "1.0",
        "1.1",
        available=True,
        pending=True,
        in_progress=False,
    )
    return policy.Decision(target, reason, at)


def test_the_queue_is_grouped_by_reason_in_the_order_of_the_rules() -> None:
    busy = policy.Reason.NETWORK_BUSY
    plan = [
        decision("a", None, busy),
        decision("b", NOON),
        decision("c", None, busy),
        decision("d", None, policy.Reason.DISABLED),
    ]

    groups = web_app.groups(plan)

    assert [g["reason"] for g in groups] == ["disabled", "retry", "network_busy"]
    assert [g["network"] for g in groups] == ["zigbee", None, "zigbee"]
    assert [d["entity_id"] for d in groups[2]["devices"]] == ["update.a", "update.c"]
    assert groups[2]["at"] is None


def test_each_network_set_to_no_updates_is_a_group_of_its_own() -> None:
    disabled = policy.Reason.DISABLED
    matter = decision("m", None, disabled)
    matter = policy.Decision(
        dataclasses.replace(matter.target, protocol=Protocol.MATTER), disabled
    )
    plan = [matter, decision("z", None, disabled)]

    groups = web_app.groups(plan)

    assert [(g["reason"], g["network"]) for g in groups] == [
        ("disabled", "zigbee"),
        ("disabled", "matter"),
    ]


def test_a_shared_time_is_said_once_and_a_differing_one_per_device() -> None:
    later = NOON + timedelta(hours=1)
    same = web_app.groups([decision("a", NOON), decision("b", NOON)])
    differing = web_app.groups([decision("a", NOON), decision("b", later)])

    assert same[0]["at"] == NOON.isoformat()
    assert differing[0]["at"] is None
    assert [d["at"] for d in differing[0]["devices"]] == [
        NOON.isoformat(),
        later.isoformat(),
    ]


async def test_the_history_is_newest_first(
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
    gave_up, last, _ = history[:3]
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


class FakeLogin:
    """Home Assistant's answer about a token, without Home Assistant."""

    def __init__(self, admins: set[str], *, reachable: bool = True) -> None:
        self.admins = admins
        self.reachable = reachable
        self.asked: list[str] = []

    async def admin(self, token: str) -> bool:
        self.asked.append(token)
        if not self.reachable:
            raise Unreachable("connection refused")
        return token in self.admins


def without_supervisor(
    queue: Queue, translations: Path, login: FakeLogin
) -> web.Application:
    """The app as a container without a Supervisor serves it: to any address."""
    app = create_app(queue.engine, login=login, translations=translations)

    @web.middleware
    async def from_lan(
        request: web.Request,
        handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
    ) -> web.StreamResponse:
        return await handler(request.clone(remote="192.0.2.10"))

    app.middlewares.insert(0, from_lan)
    return app


async def test_without_a_supervisor_the_queue_needs_an_administrator(
    queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    login = FakeLogin({"admin-token"})
    client = await aiohttp_client(without_supervisor(queue, translations, login))

    unsigned = await client.get("/api/queue")
    assert unsigned.status == 401
    assert unsigned.headers["WWW-Authenticate"] == "Bearer"

    viewer = await client.get("/api/queue", headers={"Authorization": "Bearer viewer"})
    assert viewer.status == 403

    admin = await client.get(
        "/api/queue", headers={"Authorization": "Bearer admin-token"}
    )
    assert admin.status == 200
    assert login.asked == ["viewer", "admin-token"]


async def test_without_a_supervisor_the_page_and_its_words_are_open(
    queue: Queue,
    translations: Path,
    static: Path,
    aiohttp_client: AiohttpClient,
) -> None:
    login = FakeLogin(set())
    client = await aiohttp_client(without_supervisor(queue, translations, login))

    for path in ("/", "/static/app.js", "/api/languages", "/api/i18n/de"):
        assert (await client.get(path)).status == 200, path
    assert (await client.get("/api/nothing-here")).status == 404
    assert login.asked == []


async def test_without_home_assistant_nobody_is_let_in(
    queue: Queue, translations: Path, aiohttp_client: AiohttpClient
) -> None:
    login = FakeLogin({"admin-token"}, reachable=False)
    client = await aiohttp_client(without_supervisor(queue, translations, login))

    response = await client.get(
        "/api/queue", headers={"Authorization": "Bearer admin-token"}
    )
    assert response.status == 503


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


FAILED = Event("update.a", "A", Outcome.INTERRUPTED, NOON, "1.0", "1.1", 1, "gone")


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        (None, None),
        (policy.Load(1850.0, 5.0), {"kind": "load", "watts": 1850.0, "limit": 5.0}),
        (
            policy.Quiet(timedelta(minutes=8), timedelta(minutes=7), 5.0),
            {"kind": "quiet", "below_for_s": 480, "free_in_s": 420, "limit": 5.0},
        ),
        (
            policy.Active("light", "on"),
            {"kind": "state", "domain": "light", "state": "on"},
        ),
        (
            policy.Place(3, 2, 2),
            {"kind": "place", "place": 3, "running": 2, "limit": 2},
        ),
        (
            policy.Retry(2, 5, FAILED),
            {
                "kind": "retry",
                "attempt": 2,
                "of": 5,
                "last": {
                    "outcome": "interrupted",
                    "at": NOON.isoformat(),
                    "detail": "gone",
                },
            },
        ),
        (
            policy.GaveUp(5, None),
            {"kind": "gave_up", "attempts": 5, "last": None},
        ),
        (policy.Away(NOON), {"kind": "away", "since": NOON.isoformat()}),
    ],
)
def test_each_cause_is_sent_with_its_values(
    value: policy.Cause | None, shown: dict[str, Any] | None
) -> None:
    assert web_app.cause(value) == shown


def test_a_busy_network_says_once_how_many_run_and_each_device_its_place() -> None:
    busy = policy.Reason.NETWORK_BUSY
    plan = [
        dataclasses.replace(decision(name, None, busy), cause=policy.Place(n, 2, 2))
        for n, name in enumerate(("a", "b"), start=1)
    ]

    (group,) = web_app.groups(plan)

    assert (group["network"], group["busy"]) == ("zigbee", {"running": 2, "limit": 2})
    assert [d["cause"]["place"] for d in group["devices"]] == [1, 2]
