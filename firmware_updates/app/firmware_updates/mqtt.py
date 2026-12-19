"""Zigbee2MQTT's bridge topics, straight from the MQTT broker.

Behind the Supervisor the add-on hears them through Home Assistant's MQTT
integration. Home Assistant lets only an administrator subscribe there, so the
add-on run next to Home Assistant Container can be given the broker itself
(MQTT_URL) and listens there instead.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import urlparse

import aiomqtt

_LOGGER = logging.getLogger(__name__)

#: How long to wait before connecting again after the broker went away.
RECONNECT = 10.0

#: The broker's port when the address names none.
PORT = 1883


def check_url(url: str) -> None:
    """Refuse an address that is not mqtt://[user:password@]host[:port]."""
    address = urlparse(url)
    if address.scheme != "mqtt" or not address.hostname:
        raise ValueError(f"MQTT_URL {url!r} is not mqtt://host[:port]")


def _text(payload: Any) -> str:
    if payload is None:
        return ""
    if isinstance(payload, bytes | bytearray):
        return payload.decode("utf-8", errors="replace")
    return str(payload)


async def listen(
    url: str, topics: Iterable[str], handle: Callable[[dict[str, Any]], None]
) -> None:
    """Hand every message on topics to handle, as Home Assistant would."""
    check_url(url)
    address = urlparse(url)
    wanted = tuple(topics)
    while True:
        try:
            async with aiomqtt.Client(
                address.hostname or "",
                address.port or PORT,
                username=address.username,
                password=address.password,
            ) as client:
                for topic in wanted:
                    await client.subscribe(topic)
                _LOGGER.info("Listening to Zigbee2MQTT on the MQTT broker")
                async for message in client.messages:
                    handle(
                        {"topic": str(message.topic), "payload": _text(message.payload)}
                    )
        except aiomqtt.MqttError as err:
            # The states still tell everything meanwhile, only later.
            _LOGGER.warning("The MQTT broker is not reachable: %s", err)
        await asyncio.sleep(RECONNECT)
