"""The websocket client against a fake Home Assistant."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp
import pytest
from aiohttp.test_utils import TestServer

from firmware_updates.homeassistant import ConnectionLost, Refused, connect

from .conftest import FakeHome
from .fake_websocket import TOKEN, FakeCore

Server = Callable[..., Awaitable[TestServer]]


@pytest.fixture
async def core(home: FakeHome, aiohttp_server: Server) -> tuple[FakeCore, str]:
    fake = FakeCore(home)
    fake.close_after_install = False
    server = await aiohttp_server(fake.app())
    return fake, str(server.make_url("/core/websocket"))


async def test_registries_states_and_actions(
    home: FakeHome, core: tuple[FakeCore, str]
) -> None:
    fake, url = core
    light = home.zigbee("Hall Light")
    events: list[dict[str, Any]] = []
    async with aiohttp.ClientSession() as session, connect(session, url, TOKEN) as api:
        await api.subscribe("state_changed", events.append)
        fake.mqtt = False
        with pytest.raises(Refused, match="Unknown command"):
            await api.subscribe_mqtt("+/bridge/state", events.append)
        assert await api.entities() == home.entities
        assert await api.devices() == home.devices
        assert [state["entity_id"] for state in await api.states()] == [light]
        await api.install(light)
        await api.interview("device_1")
        with pytest.raises(Refused, match="No"):
            await api.install("update.refused")

    assert events == [{"data": {"entity_id": "sensor.outside", "new_state": None}}]
    assert fake.received[-2] == {
        "id": 7,
        "type": "matter/interview_node",
        "device_id": "device_1",
    }


async def test_a_wrong_token_is_refused(core: tuple[FakeCore, str]) -> None:
    _, url = core
    async with aiohttp.ClientSession() as session:
        with pytest.raises(Refused, match="Invalid access"):
            async with connect(session, url, "wrong"):
                pass


async def test_calls_fail_once_the_connection_is_gone(
    home: FakeHome, core: tuple[FakeCore, str]
) -> None:
    fake, url = core
    fake.close_after_install = True
    light = home.zigbee("Hall Light")
    async with aiohttp.ClientSession() as session, connect(session, url, TOKEN) as api:
        waiting = asyncio.create_task(api.states())
        await api.install(light)
        await asyncio.wait_for(api.closed.wait(), 5)
        with pytest.raises(ConnectionLost):
            await waiting
        with pytest.raises(ConnectionLost):
            await api.entities()


async def test_a_greeting_that_is_not_home_assistant(aiohttp_server: Server) -> None:
    from aiohttp import web

    async def handle(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"type": "hello"})
        await ws.close()
        return ws

    app = web.Application()
    app.router.add_get("/core/websocket", handle)
    server = await aiohttp_server(app)
    async with aiohttp.ClientSession() as session:
        with pytest.raises(ConnectionLost, match="hello"):
            async with connect(session, str(server.make_url("/core/websocket")), TOKEN):
                pass
