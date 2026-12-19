"""Zigbee2MQTT heard straight from the broker."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import TracebackType
from typing import Any

import aiomqtt
import pytest

from firmware_updates import mqtt


class Message:
    def __init__(self, topic: str, payload: Any) -> None:
        self.topic = topic
        self.payload = payload


class FakeBroker:
    """Stands in for aiomqtt.Client: delivers some messages, then waits."""

    def __init__(self, messages: list[Message], *, fail: bool = False) -> None:
        self.queued = messages
        self.fail = fail
        self.subscribed: list[str] = []
        self.opened: list[tuple[Any, ...]] = []

    def __call__(self, host: str, port: int, **login: Any) -> FakeBroker:
        self.opened.append((host, port, login.get("username"), login.get("password")))
        return self

    async def __aenter__(self) -> FakeBroker:
        if self.fail:
            raise aiomqtt.MqttError("connection refused")
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        return None

    async def subscribe(self, topic: str) -> None:
        self.subscribed.append(topic)

    @property
    def messages(self) -> AsyncIterator[Message]:
        async def flow() -> AsyncIterator[Message]:
            for message in self.queued:
                yield message
            await asyncio.Event().wait()

        return flow()


class Stop(Exception):
    pass


async def stop(_seconds: float) -> None:
    raise Stop


async def test_messages_reach_the_handler_as_home_assistant_would_hand_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broker = FakeBroker(
        [
            Message("zigbee2mqtt/bridge/state", b'{"state":"online"}'),
            Message("z/bridge/info", None),
        ]
    )
    monkeypatch.setattr(mqtt.aiomqtt, "Client", broker)
    seen: list[dict[str, Any]] = []

    task = asyncio.create_task(
        mqtt.listen(
            "mqtt://user:secret@192.0.2.10:1884", ("+/bridge/state",), seen.append
        )
    )
    for _ in range(20):
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert broker.opened == [("192.0.2.10", 1884, "user", "secret")]
    assert broker.subscribed == ["+/bridge/state"]
    assert seen == [
        {"topic": "zigbee2mqtt/bridge/state", "payload": '{"state":"online"}'},
        {"topic": "z/bridge/info", "payload": ""},
    ]


async def test_an_unreachable_broker_is_tried_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broker = FakeBroker([], fail=True)
    monkeypatch.setattr(mqtt.aiomqtt, "Client", broker)
    monkeypatch.setattr(mqtt.asyncio, "sleep", stop)

    with pytest.raises(Stop):
        await mqtt.listen("mqtt://192.0.2.10", ("+/bridge/state",), lambda _m: None)

    assert broker.opened == [("192.0.2.10", mqtt.PORT, None, None)]


def test_only_an_mqtt_address_is_taken() -> None:
    mqtt.check_url("mqtt://192.0.2.10:1883")
    for url in ("http://192.0.2.10", "mqtt://", "192.0.2.10:1883"):
        with pytest.raises(ValueError, match="MQTT_URL"):
            mqtt.check_url(url)
