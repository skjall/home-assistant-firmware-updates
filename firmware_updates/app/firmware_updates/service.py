"""Keeps the queue connected to Home Assistant, across restarts of either."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

import aiohttp
from aiohttp import web

from . import mqtt
from .config import Options, read_settings, with_settings
from .engine import Engine
from .homeassistant import ConnectionLost, HomeAssistantApi, Refused, connect
from .store import Store
from .web import HomeAssistantLogin, create_app, write_panel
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


async def follow(
    api: HomeAssistantApi,
    engine: Engine,
    settings: Callable[[], Awaitable[Options]] | None = None,
    mqtt_url: str | None = None,
) -> None:
    """Run the queue on one connection until it closes.

    settings returns the options as the user set them now; the queue decides
    by them from its next step on. With mqtt_url Zigbee2MQTT is heard from the
    broker itself instead of through Home Assistant.
    """
    reload = asyncio.Event()

    def registry_changed(event: dict[str, Any]) -> None:
        engine.on_registry_changed(event.get("data") or {})
        reload.set()
        engine.wake.set()

    await api.subscribe("state_changed", engine.on_state_changed)
    for registry in ("entity_registry_updated", "device_registry_updated"):
        await api.subscribe(registry, registry_changed)
    bridges = Zigbee2Mqtt(engine)
    if mqtt_url is None:
        try:
            for topic in TOPICS:
                await api.subscribe_mqtt(topic, bridges.handle)
        except Refused as err:
            # Without MQTT there is no Zigbee2MQTT; the states still tell
            # everything, only later.
            _LOGGER.info("Not listening to Zigbee2MQTT: %s", err)

    engine.attach(api)
    reload.set()
    loop = asyncio.get_running_loop()
    next_read = loop.time()
    broker: asyncio.Task[None] | None = None
    if mqtt_url is not None:
        broker = asyncio.create_task(mqtt.listen(mqtt_url, TOPICS, bridges.handle))
    try:
        while not api.closed.is_set():
            if reload.is_set():
                reload.clear()
                engine.inventory.replace(
                    await api.entities(), await api.devices(), await api.states()
                )
                engine.connected = True
            # Steps follow every state change; the options are read once a tick.
            if settings is not None and loop.time() >= next_read:
                engine.use_options(await settings())
                next_read = loop.time() + TICK
            engine.wake.clear()
            await engine.step()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(engine.wake.wait(), TICK)
    finally:
        # The states stop arriving, so what the page shows would go stale.
        engine.connected = False
        if broker is not None:
            broker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await broker


async def current_options(session: aiohttp.ClientSession, options: Options) -> Options:
    """Return the options with the settings the user saved, saved or not restarted.

    The Supervisor writes the options file only when the add-on starts, so a
    window saved on the configuration page would otherwise wait for the next
    restart, and the queue would go on updating by the old one meanwhile.
    Without a Supervisor the user edits the options file itself, so it is read
    again instead.
    """
    if options.standalone:
        try:
            return with_settings(options, read_settings(options.options_file))
        except (OSError, ValueError) as err:
            _LOGGER.warning(
                "Could not read %s, keeping the options: %s", options.options_file, err
            )
            return options
    url = f"{options.supervisor_url}/addons/self/options/config"
    headers = {"Authorization": f"Bearer {options.supervisor_token}"}
    try:
        async with session.get(url, headers=headers) as response:
            response.raise_for_status()
            body = await response.json()
        return with_settings(options, body.get("data") or {})
    except (aiohttp.ClientError, ValueError, TimeoutError) as err:
        _LOGGER.warning("Could not read the current options, keeping them: %s", err)
        return options


async def run(options: Options, clock: Callable[[], datetime] = local_now) -> None:
    """Serve the queue for as long as the add-on runs."""
    token = options.token
    if not token:
        raise SystemExit(
            "SUPERVISOR_TOKEN is missing: not running as an add-on, and HA_URL"
            " with HA_TOKEN is not set for running without one"
        )
    engine = Engine(options, Store.load(options.data_dir), clock)
    login = None
    if options.standalone:
        login = HomeAssistantLogin(options.core_websocket_url)
        if options.panel_dir is not None:
            write_panel(options.panel_dir, options.port)
    # The page runs in the same process, so it shows the queue's own state.
    runner = web.AppRunner(create_app(engine, login=login))
    await runner.setup()
    await web.TCPSite(runner, host="0.0.0.0", port=options.port).start()
    try:
        async with aiohttp.ClientSession() as session:
            while True:
                try:
                    async with connect(
                        session, options.core_websocket_url, token
                    ) as api:
                        _LOGGER.info("Connected to Home Assistant")
                        await follow(
                            api,
                            engine,
                            lambda: current_options(session, engine.options),
                            options.mqtt_url,
                        )
                except (aiohttp.ClientError, ConnectionLost, Refused, OSError) as err:
                    _LOGGER.warning("Home Assistant is not reachable: %s", err)
                await asyncio.sleep(RECONNECT)
    finally:
        await runner.cleanup()
