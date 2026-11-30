#!/usr/bin/env python3
"""Serve the page with an invented queue, without any Home Assistant.

For looking at the UI and for screenshots: nothing here comes from a real
installation. The devices go through the real policy, so every reason the
page shows is the one the add-on would give.

    python3 scripts/demo.py            then open http://localhost:8099
    python3 scripts/demo.py --day      outside the time window
    python3 scripts/demo.py --many     a large home: dozens of devices waiting
    python3 scripts/demo.py --port 8100
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import sys
from datetime import datetime, time, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from aiohttp import web

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "firmware_updates" / "app")
)

from firmware_updates import policy
from firmware_updates.config import Options, Protocol
from firmware_updates.engine import Engine
from firmware_updates.service import local_now
from firmware_updates.store import Event, Outcome, Record, Store
from firmware_updates.web import create_app


class Home:
    """The registries and states of an invented home."""

    def __init__(self) -> None:
        self.entities: list[dict[str, Any]] = []
        self.devices: list[dict[str, Any]] = []
        self.states: list[dict[str, Any]] = []

    def device(
        self,
        name: str,
        protocol: Protocol,
        *,
        installed: str = "1.0.0",
        latest: str = "1.1.0",
        state: str = "on",
        progress: float | None = None,
        in_progress: bool = False,
        uses: dict[str, str] | None = None,
        watts: float | None = None,
        changed: datetime | None = None,
    ) -> str:
        """Add a device with an update entity; return the entity id.

        uses gives the state of each entity that shows how the device is used,
        by domain ({"light": "on"}); watts adds a power sensor reading that.
        """
        number = len(self.devices) + 1
        device_id = f"demo_device_{number}"
        slug = name.lower().replace(" ", "_")
        if protocol is Protocol.ZIGBEE:
            identifier = ["mqtt", f"zigbee2mqtt_0x{number:04x}"]
            platform = "mqtt"
        else:
            identifier = ["matter", f"deviceid_{number}"]
            platform = "matter"
        self.devices.append(
            {
                "id": device_id,
                "name": name,
                "name_by_user": None,
                "identifiers": [identifier],
            }
        )
        entity_id = f"update.{slug}"
        self.entities.append(
            {"entity_id": entity_id, "platform": platform, "device_id": device_id}
        )
        self.states.append(
            {
                "entity_id": entity_id,
                "state": state,
                "last_changed": changed.isoformat() if changed else None,
                "attributes": {
                    "installed_version": installed,
                    "latest_version": latest,
                    "in_progress": in_progress,
                    "update_percentage": progress,
                },
            }
        )
        parts = [
            (f"{domain}.{slug}", value, {}) for domain, value in (uses or {}).items()
        ]
        if watts is not None:
            power = {"device_class": "power", "unit_of_measurement": "W"}
            parts.append((f"sensor.{slug}_power", str(watts), power))
        for part, value, attributes in parts:
            self.entities.append(
                {"entity_id": part, "platform": platform, "device_id": device_id}
            )
            self.states.append(
                {"entity_id": part, "state": value, "attributes": attributes}
            )
        return entity_id


def hour(value: datetime) -> time:
    return time(value.hour % 24, 0)


def record_event(
    store: Store,
    name: str,
    outcome: Outcome,
    at: datetime,
    attempt: int,
    versions: tuple[str, str],
    detail: str | None = None,
) -> None:
    """Add a finished attempt of the device called name to the history."""
    entity_id = "update." + name.lower().replace(" ", "_")
    store.add(Event(entity_id, name, outcome, at, *versions, attempt, detail))


def seed(day: bool, now: datetime) -> Engine:
    """Fill a queue so that every reason and cause a device can wait for appears.

    At night: a plug drawing power, one that went quiet a moment ago, a switch,
    a light, a player and a cover in use, three lights in line for a busy
    network, two retries, one given up, one away. By day most of them wait
    for the window, and Matter for its limit.
    """
    if day:
        # The window closed a moment ago, so everything ready waits for the
        # next one; an update begun before it closed is still running.
        start = hour(now - timedelta(hours=5))
        concurrency = {Protocol.ZIGBEE: 1, Protocol.MATTER: 0}
    else:
        start = hour(now - timedelta(hours=1))
        # Two Zigbee slots: one taken by the queue, one by an update started
        # by hand. Matter has room, so its lamp waits only for being on.
        concurrency = {Protocol.ZIGBEE: 2, Protocol.MATTER: 1}
    end = time((start.hour + 5) % 24, 0)
    options = Options(window_start=start, window_end=end, concurrency=concurrency)
    store = Store(path=Path("demo-queue-never-saved.json"))
    # Started eight minutes ago, so a plug below its limit is quiet that long.
    engine = Engine(options, store, local_now, now - timedelta(minutes=8))
    home = Home()
    ago = lambda **delta: now - timedelta(**delta)  # noqa: E731
    closed = datetime.combine(now.date(), end, now.tzinfo)
    began = closed - timedelta(minutes=10) if day else ago(minutes=12)

    plug = home.device(
        "Living Room Plug",
        Protocol.ZIGBEE,
        installed="2.1.0",
        latest="2.3.0",
        progress=42,
        in_progress=True,
    )
    store.records[plug] = Record(
        plug,
        ago(hours=6),
        running_since=began,
        alive_at=now,
        from_version="2.1.0",
        target_version="2.3.0",
        progressed=True,
    )
    if not day:
        home.device(
            "Garage Socket",
            Protocol.ZIGBEE,
            installed="1.4",
            latest="1.5",
            in_progress=True,
        )
    hall = home.device("Hall Light", Protocol.ZIGBEE)
    store.records[hall] = Record(hall, ago(hours=5))
    for minutes, name in enumerate(("Porch Light", "Office Light")):
        light = home.device(name, Protocol.ZIGBEE, installed="2.0", latest="2.2")
        store.records[light] = Record(light, ago(hours=4, minutes=50 - minutes))
    washer = home.device(
        "Washing Machine Plug", Protocol.ZIGBEE, uses={"switch": "on"}, watts=1850
    )
    store.records[washer] = Record(washer, ago(hours=4, minutes=40))
    # Below the limit since the add-on started.
    dryer = home.device("Dryer Plug", Protocol.ZIGBEE, uses={"switch": "on"}, watts=2.4)
    store.records[dryer] = Record(dryer, ago(hours=4, minutes=30))
    desk = home.device("Desk Switch", Protocol.ZIGBEE, uses={"switch": "on"})
    store.records[desk] = Record(desk, ago(hours=4, minutes=20))
    motion = home.device(
        "Kitchen Motion Sensor", Protocol.ZIGBEE, installed="3.0", latest="3.2"
    )
    store.records[motion] = Record(
        motion,
        ago(hours=4),
        attempts=1,
        next_attempt=ago(minutes=5) + policy.backoff(1),
    )
    stairs = home.device("Stairs Light", Protocol.ZIGBEE, installed="1.1", latest="1.2")
    store.records[stairs] = Record(
        stairs,
        ago(hours=4),
        attempts=2,
        next_attempt=ago(minutes=40) + policy.backoff(2),
    )
    garden = home.device("Garden Light", Protocol.ZIGBEE, installed="0.9", latest="1.0")
    store.records[garden] = Record(
        garden, ago(days=2), attempts=5, gave_up=True, target_version="1.0"
    )
    lamp = home.device(
        "Bedroom Lamp",
        Protocol.MATTER,
        installed="1.2.0",
        latest="1.3.0",
        uses={"light": "on"},
    )
    store.records[lamp] = Record(lamp, ago(hours=3))
    speaker = home.device(
        "Kitchen Speaker", Protocol.MATTER, uses={"media_player": "playing"}
    )
    store.records[speaker] = Record(speaker, ago(hours=3))
    blind = home.device("Bedroom Blind", Protocol.MATTER, uses={"cover": "closing"})
    store.records[blind] = Record(blind, ago(hours=3))
    balcony = home.device(
        "Balcony Sensor",
        Protocol.MATTER,
        state="unavailable",
        installed="4.0",
        latest="4.1",
        changed=ago(minutes=50),
    )
    store.records[balcony] = Record(balcony, ago(hours=2))
    home.device(
        "Hallway Switch",
        Protocol.ZIGBEE,
        installed="1.3.0",
        latest="1.3.0",
        state="off",
    )
    home.device(
        "Window Blind", Protocol.MATTER, installed="2.0", latest="2.0", state="off"
    )
    engine.inventory.replace(home.entities, home.devices, home.states)
    engine.connected = True

    event = partial(record_event, store)
    event("Window Blind", Outcome.DONE, ago(days=1, hours=2), 1, ("1.9", "2.0"))
    # The fifth failure in a row: no further attempt, the device waits.
    event(
        "Garden Light",
        Outcome.DID_NOT_START,
        ago(days=1, hours=1),
        5,
        ("0.9", "1.0"),
        "Device didn't respond to OTA request",
    )
    event("Garden Light", Outcome.GAVE_UP, ago(days=1, hours=1), 5, ("0.9", "1.0"))
    event(
        "Front Door Lock",
        Outcome.REFUSED,
        ago(hours=3),
        1,
        ("1.0", "1.1"),
        "Update entity is not ready to install updates",
    )
    event("Front Door Lock", Outcome.DONE, ago(hours=2), 2, ("1.0", "1.1"))
    event("Hallway Switch", Outcome.DONE, ago(minutes=95), 1, ("1.2.0", "1.3.0"))
    event("Stairs Light", Outcome.INTERRUPTED, ago(hours=2), 1, ("1.1", "1.2"))
    event("Stairs Light", Outcome.DID_NOT_START, ago(minutes=40), 2, ("1.1", "1.2"))
    event(
        "Kitchen Motion Sensor",
        Outcome.INTERRUPTED,
        ago(minutes=5),
        1,
        ("3.0", "3.2"),
        "Zigbee2MQTT went offline",
    )
    return engine


ROOMS = (
    "Living Room",
    "Kitchen",
    "Hall",
    "Bedroom",
    "Office",
    "Bathroom",
    "Guest Room",
    "Attic",
    "Basement",
    "Garage",
    "Porch",
    "Dining Room",
)
KINDS = ("Light", "Plug", "Sensor", "Switch", "Blind")


def seed_many(now: datetime) -> Engine:
    """A large home inside the window: four updates run, dozens wait.

    Zigbee may run three at once and does; Matter is set to none, while one
    Matter update started by hand runs anyway. So most Zigbee devices wait
    for room, the Matter ones for their network to be switched on, and a few
    of each for a reason of their own.
    """
    start = hour(now - timedelta(hours=1))
    options = Options(
        window_start=start,
        window_end=time((start.hour + 5) % 24, 0),
        concurrency={Protocol.ZIGBEE: 3, Protocol.MATTER: 0},
    )
    store = Store(path=Path("demo-queue-never-saved.json"))
    engine = Engine(options, store, local_now)
    home = Home()
    names = iter(f"{room} {kind}" for kind in KINDS for room in ROOMS)
    ago = lambda **delta: now - timedelta(**delta)  # noqa: E731

    for number, progress in enumerate((71, 23, None)):
        entity = home.device(
            next(names),
            Protocol.ZIGBEE,
            installed="1.4.6",
            latest="1.4.12",
            progress=progress,
            in_progress=True,
        )
        store.records[entity] = Record(
            entity,
            ago(hours=9),
            running_since=ago(minutes=4 + 9 * number),
            alive_at=now,
            from_version="1.4.6",
            target_version="1.4.12",
            progressed=progress is not None,
        )
    home.device(
        next(names),
        Protocol.MATTER,
        installed="2.0.1",
        latest="2.1.0",
        progress=8,
        in_progress=True,
    )
    for number in range(38):
        entity = home.device(
            next(names), Protocol.ZIGBEE, installed="1.4.6", latest="1.4.12"
        )
        store.records[entity] = Record(entity, ago(hours=8, minutes=number))
    for number in range(4):
        entity = home.device(
            next(names), Protocol.MATTER, installed="1.2.0", latest="1.3.0"
        )
        store.records[entity] = Record(entity, ago(hours=7, minutes=number))
    for number in range(3):
        entity = home.device(
            next(names),
            Protocol.ZIGBEE,
            installed="3.0",
            latest="3.2",
            uses={"light": "on"},
        )
        store.records[entity] = Record(entity, ago(hours=6, minutes=number))
    for number in range(3):
        entity = home.device(
            next(names), Protocol.ZIGBEE, installed="0.9", latest="1.0"
        )
        store.records[entity] = Record(
            entity,
            ago(hours=5, minutes=number),
            attempts=number + 1,
            next_attempt=ago(minutes=20 * number) + policy.backoff(number + 1),
        )
    for number in range(2):
        entity = home.device(
            next(names),
            Protocol.ZIGBEE,
            state="unavailable",
            installed="4.0",
            latest="4.1",
        )
        store.records[entity] = Record(entity, ago(hours=4, minutes=number))
    for number in range(2):
        entity = home.device(
            next(names), Protocol.ZIGBEE, installed="0.9", latest="1.0"
        )
        store.records[entity] = Record(
            entity, ago(days=2, minutes=number), attempts=5, gave_up=True
        )
    engine.inventory.replace(home.entities, home.devices, home.states)
    engine.connected = True

    finished = [
        (Outcome.DONE, None),
        (Outcome.DONE, None),
        (Outcome.INTERRUPTED, "Zigbee2MQTT went offline"),
        (Outcome.DONE, None),
        (Outcome.REFUSED, "Update entity is not ready to install updates"),
        (Outcome.DONE, None),
        (Outcome.DID_NOT_START, "Device didn't respond to OTA request"),
        (Outcome.GAVE_UP, None),
        (Outcome.DONE, None),
        (Outcome.DONE, None),
    ]
    for number, (outcome, detail) in enumerate(finished):
        record_event(
            store,
            f"{ROOMS[number]} Lamp",
            outcome,
            ago(minutes=15 + 40 * (len(finished) - number)),
            1,
            ("1.4.6", "1.4.12"),
            detail,
        )
    return engine


async def main(host: str, port: int, day: bool, many: bool) -> None:
    """Seed, then serve until interrupted."""
    engine = seed_many(local_now()) if many else seed(day, local_now())
    runner = web.AppRunner(create_app(engine, trust_all=True))
    await runner.setup()
    await web.TCPSite(runner, host, port).start()
    print(f"Demo on http://{host}:{port}", flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=Options().port)
    parser.add_argument("--day", action="store_true", help="outside the window")
    parser.add_argument("--many", action="store_true", help="dozens of devices")
    arguments = parser.parse_args()
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main(arguments.host, arguments.port, arguments.day, arguments.many))
