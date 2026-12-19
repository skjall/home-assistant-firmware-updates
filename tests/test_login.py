"""Who may see the queue when the add-on runs without a Supervisor."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import pytest
from aiohttp.test_utils import TestServer

from firmware_updates.web.login import REMEMBER, HomeAssistantLogin, Unreachable

from .conftest import FakeHome
from .fake_websocket import TOKEN, FakeCore

Server = Callable[..., Awaitable[TestServer]]


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def login(
    home: FakeHome, aiohttp_server: Server
) -> tuple[HomeAssistantLogin, FakeCore, Clock]:
    core = FakeCore(home)
    core.users = {TOKEN: True, "viewer-token": False}
    server = await aiohttp_server(core.app())
    url = str(server.make_url("/api/websocket")).replace("http", "ws", 1)
    clock = Clock()
    return HomeAssistantLogin(url, clock=clock), core, clock


async def test_an_administrator_is_let_in(
    home: FakeHome, aiohttp_server: Server
) -> None:
    check, _, _ = await login(home, aiohttp_server)

    assert await check.admin(TOKEN)


async def test_a_user_who_is_no_administrator_is_not(
    home: FakeHome, aiohttp_server: Server
) -> None:
    check, _, _ = await login(home, aiohttp_server)

    assert not await check.admin("viewer-token")


async def test_a_token_home_assistant_does_not_know_is_not(
    home: FakeHome, aiohttp_server: Server
) -> None:
    check, _, _ = await login(home, aiohttp_server)

    assert not await check.admin("made-up-token")


async def test_the_answer_holds_for_a_while_then_is_asked_again(
    home: FakeHome, aiohttp_server: Server
) -> None:
    check, core, clock = await login(home, aiohttp_server)

    await check.admin(TOKEN)
    await check.admin(TOKEN)
    assert core.connections == 1

    clock.now += REMEMBER + 1
    core.users[TOKEN] = False
    assert not await check.admin(TOKEN)
    assert core.connections == 2


async def test_an_unreachable_home_assistant_is_said_so() -> None:
    check = HomeAssistantLogin("ws://127.0.0.1:9/api/websocket")

    with pytest.raises(Unreachable):
        await check.admin(TOKEN)
