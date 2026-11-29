"""Keeps the queue connected to Home Assistant, across restarts of either."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import datetime

import aiohttp
from aiohttp import web

from .config import Options
from .engine import Engine
from .homeassistant import ConnectionLost, HomeAssistantApi, Refused, connect
from .store import Store
from .web import create_app
from .zigbee2mqtt import TOPICS, Zigbee2Mqtt

_LOGGER = logging.getLogger(__name__)

#: How often the queue looks again without being woken: time passing is an
#: event too (the window opens, a wait ends, a grace period runs out).
TICK = 30.0
#: How long to wait before connecting again after Home Assistant went away.
RECONNECT = 10.0


def local_now() -> datetime:
    """Now, in the time zone the Supervisor gives the add-on."""
    return datetime.now().astimezone()


async def follow(api: HomeAssistantApi, engine: Engine) -> None:
    """Run the queue on one connection until it closes."""
    reload = asyncio.Event()

    def registry_changed(_event: dict[str, object]) -> None:
        reload.set()
        engine.wake.set()

    await api.subscribe("state_changed", engine.on_state_changed)
    for registry in ("entity_registry_updated", "device_registry_updated"):
        await api.subscribe(registry, registry_changed)
    bridges = Zigbee2Mqtt(engine)
    try:
        for topic in TOPICS:
            await api.subscribe_mqtt(topic, bridges.handle)
    except Refused as err:
        # Without MQTT there is no Zigbee2MQTT; the states still tell
        # everything, only later.
        _LOGGER.info("Not listening to Zigbee2MQTT: %s", err)

    engine.attach(api)
    reload.set()
    try:
        while not api.closed.is_set():
            if reload.is_set():
                reload.clear()
                engine.inventory.replace(
                    await api.entities(), await api.devices(), await api.states()
                )
                engine.connected = True
            engine.wake.clear()
            await engine.step()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(engine.wake.wait(), TICK)
    finally:
        # The states stop arriving, so what the page shows would go stale.
        engine.connected = False


async def run(options: Options, clock: Callable[[], datetime] = local_now) -> None:
    """Serve the queue for as long as the add-on runs."""
    if not options.supervisor_token:
        raise SystemExit("SUPERVISOR_TOKEN is missing: not running as an add-on")
    engine = Engine(options, Store.load(options.data_dir), clock)
    # The page runs in the same process, so it shows the queue's own state.
    runner = web.AppRunner(create_app(engine))
    await runner.setup()
    await web.TCPSite(runner, host="0.0.0.0", port=options.port).start()
    try:
        async with aiohttp.ClientSession() as session:
            while True:
                try:
                    async with connect(
                        session, options.core_websocket_url, options.supervisor_token
                    ) as api:
                        _LOGGER.info("Connected to Home Assistant")
                        await follow(api, engine)
                except (aiohttp.ClientError, ConnectionLost, Refused, OSError) as err:
                    _LOGGER.warning("Home Assistant is not reachable: %s", err)
                await asyncio.sleep(RECONNECT)
    finally:
        await runner.cleanup()
