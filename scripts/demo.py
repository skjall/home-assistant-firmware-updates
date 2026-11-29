#!/usr/bin/env python3
"""Serve the page with an invented queue, without any Home Assistant.

For looking at the UI and for screenshots: nothing here comes from a real
installation. The devices go through the real policy, so every reason the
page shows is the one the add-on would give.

    python3 scripts/demo.py            then open http://localhost:8099
    python3 scripts/demo.py --day      outside the time window
    python3 scripts/demo.py --port 8100
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import sys
from datetime import datetime, time, timedelta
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
        light: str | None = None,
    ) -> str:
        """Add a device with an update entity; return the entity id."""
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
                "attributes": {
                    "installed_version": installed,
                    "latest_version": latest,
                    "in_progress": in_progress,
                    "update_percentage": progress,
                },
            }
        )
        if light is not None:
            self.entities.append(
                {
                    "entity_id": f"light.{slug}",
                    "platform": platform,
                    "device_id": device_id,
                }
            )
            self.states.append({"entity_id": f"light.{slug}", "state": light})
        return entity_id


def hour(value: datetime) -> time:
    return time(value.hour % 24, 0)


def seed(day: bool, now: datetime) -> Engine:
    """Fill a queue so that every reason a device can wait for appears."""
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
    engine = Engine(options, store, local_now)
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
    motion = home.device(
        "Kitchen Motion Sensor", Protocol.ZIGBEE, installed="3.0", latest="3.2"
    )
    store.records[motion] = Record(
        motion,
        ago(hours=4),
        attempts=1,
        next_attempt=ago(minutes=5) + policy.backoff(1),
    )
    garden = home.device("Garden Light", Protocol.ZIGBEE, installed="0.9", latest="1.0")
    store.records[garden] = Record(
        garden, ago(days=2), attempts=5, gave_up=True, target_version="1.0"
    )
    lamp = home.device(
        "Bedroom Lamp", Protocol.MATTER, installed="1.2.0", latest="1.3.0", light="on"
    )
    store.records[lamp] = Record(lamp, ago(hours=3))
    balcony = home.device(
        "Balcony Sensor",
        Protocol.MATTER,
        state="unavailable",
        installed="4.0",
        latest="4.1",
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

    def event(
        name: str,
        outcome: Outcome,
        at: datetime,
        attempt: int,
        versions: tuple[str, str],
        detail: str | None = None,
        *,
        retried: bool = False,
    ) -> None:
        entity_id = "update." + name.lower().replace(" ", "_")
        store.add(
            Event(entity_id, name, outcome, at, *versions, attempt, detail, retried)
        )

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
        retried=True,
    )
    event("Front Door Lock", Outcome.DONE, ago(hours=2), 2, ("1.0", "1.1"))
    event("Hallway Switch", Outcome.DONE, ago(minutes=95), 1, ("1.2.0", "1.3.0"))
    event(
        "Kitchen Motion Sensor",
        Outcome.INTERRUPTED,
        ago(minutes=5),
        1,
        ("3.0", "3.2"),
        "Zigbee2MQTT went offline",
        retried=True,
    )
    return engine


async def main(host: str, port: int, day: bool) -> None:
    """Seed, then serve until interrupted."""
    engine = seed(day, local_now())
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
    arguments = parser.parse_args()
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main(arguments.host, arguments.port, arguments.day))
