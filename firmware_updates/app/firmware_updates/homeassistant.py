"""Home Assistant's websocket: registries, states, and the two actions we take.

The only actions are the ones installing an update needs: starting it, and
for Matter asking the node to be interviewed again. Nothing else on a device
is ever changed from here.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import logging
from collections.abc import AsyncIterator, Callable
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

Message = dict[str, Any]


class Refused(Exception):
    """Home Assistant answered a call with an error; the text says why."""


class ConnectionLost(Exception):
    """The websocket closed before Home Assistant answered."""


class HomeAssistantApi:
    """One authenticated websocket, shared by every call and subscription.

    A Matter installation is a single call that Home Assistant answers only
    when the transfer has ended, which can take an hour, so answers are
    matched to their call by id instead of being read in turn.
    """

    def __init__(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        """Use an open websocket that is not authenticated yet."""
        self._ws = ws
        self._ids = itertools.count(1)
        self._waiting: dict[int, asyncio.Future[Any]] = {}
        self._listeners: dict[int, Callable[[Message], None]] = {}
        #: Set once the websocket has closed; every later call fails.
        self.closed = asyncio.Event()

    async def authenticate(self, token: str) -> None:
        """Answer Home Assistant's greeting with the Supervisor token."""
        greeting = await self._ws.receive_json()
        if greeting.get("type") != "auth_required":
            raise ConnectionLost(f"unexpected greeting {greeting.get('type')!r}")
        await self._ws.send_json({"type": "auth", "access_token": token})
        answer = await self._ws.receive_json()
        if answer.get("type") != "auth_ok":
            raise Refused(answer.get("message") or "authentication refused")

    async def listen(self) -> None:
        """Hand every message to its caller until the websocket closes."""
        try:
            async for message in self._ws:
                if message.type is not aiohttp.WSMsgType.TEXT:
                    break
                self._dispatch(message.json())
        finally:
            self.closed.set()
            for future in self._waiting.values():
                if not future.done():
                    future.set_exception(ConnectionLost("the websocket closed"))
            self._waiting.clear()

    def _dispatch(self, message: Message) -> None:
        message_id = message.get("id")
        if not isinstance(message_id, int):
            return
        if message.get("type") == "event":
            if listener := self._listeners.get(message_id):
                listener(message["event"])
            return
        future = self._waiting.pop(message_id, None)
        if future is None or future.done():
            return
        if message.get("success"):
            future.set_result(message.get("result"))
        else:
            error = message.get("error") or {}
            future.set_exception(Refused(error.get("message") or str(error)))

    async def call(self, message: Message) -> Any:
        """Send one command and wait for its answer, however long it takes."""
        return await self._request(next(self._ids), message)

    async def _request(self, message_id: int, message: Message) -> Any:
        if self.closed.is_set():
            raise ConnectionLost("the websocket closed")
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._waiting[message_id] = future
        try:
            await self._ws.send_json({"id": message_id, **message})
        except (ConnectionError, RuntimeError) as err:
            self._waiting.pop(message_id, None)
            raise ConnectionLost(str(err)) from err
        return await future

    async def subscribe(
        self, event_type: str, listener: Callable[[Message], None]
    ) -> None:
        """Have listener called with every event of this type."""
        await self._subscribe(
            {"type": "subscribe_events", "event_type": event_type}, listener
        )

    async def subscribe_mqtt(
        self, topic: str, listener: Callable[[Message], None]
    ) -> None:
        """Have listener called with every MQTT message on topic.

        Refused when Home Assistant has no MQTT integration.
        """
        await self._subscribe({"type": "mqtt/subscribe", "topic": topic}, listener)

    async def _subscribe(
        self, message: Message, listener: Callable[[Message], None]
    ) -> None:
        message_id = next(self._ids)
        self._listeners[message_id] = listener
        try:
            await self._request(message_id, message)
        except Refused, ConnectionLost:
            del self._listeners[message_id]
            raise

    async def entities(self) -> list[Message]:
        """Return the entity registry."""
        result: list[Message] = await self.call({"type": "config/entity_registry/list"})
        return result

    async def devices(self) -> list[Message]:
        """Return the device registry."""
        result: list[Message] = await self.call({"type": "config/device_registry/list"})
        return result

    async def states(self) -> list[Message]:
        """Return every entity's current state."""
        result: list[Message] = await self.call({"type": "get_states"})
        return result

    async def install(self, entity_id: str) -> None:
        """Start the update an update entity offers."""
        await self.call(
            {
                "type": "call_service",
                "domain": "update",
                "service": "install",
                "target": {"entity_id": entity_id},
            }
        )

    async def interview(self, device_id: str) -> None:
        """Have the Matter Server read a node's description again."""
        await self.call({"type": "matter/interview_node", "device_id": device_id})


@contextlib.asynccontextmanager
async def connect(
    session: aiohttp.ClientSession, url: str, token: str
) -> AsyncIterator[HomeAssistantApi]:
    """Open an authenticated connection, listened to while it is used."""
    async with session.ws_connect(url, heartbeat=30, max_msg_size=0) as ws:
        api = HomeAssistantApi(ws)
        await api.authenticate(token)
        listening = asyncio.create_task(api.listen())
        try:
            yield api
        finally:
            listening.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await listening
