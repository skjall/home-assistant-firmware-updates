"""An invented Home Assistant to run the queue against.

Every name, id and version here is made up; none comes from a real home.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from firmware_updates.config import Options
from firmware_updates.engine import Engine
from firmware_updates.inventory import Inventory
from firmware_updates.store import Store

#: Inside the default window of 01:00-06:00.
NIGHT = datetime(2026, 1, 15, 2, 0, tzinfo=UTC)
#: Outside it.
NOON = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


class Clock:
    """A time that moves only when a test says so."""

    def __init__(self, now: datetime = NIGHT) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class FakeHome:
    """Registries, states and a log of every action taken."""

    def __init__(self) -> None:
        self.entities: list[dict[str, Any]] = []
        self.devices: list[dict[str, Any]] = []
        self.states: dict[str, dict[str, Any]] = {}
        self.installs: list[str] = []
        self.interviews: list[str] = []
        #: Raised, in order, by the next install calls.
        self.errors: list[Exception] = []
        #: While set, install calls do not return (a Matter transfer), and
        #: then raise this, if anything.
        self.hold: asyncio.Event | None = None
        self.after_hold: Exception | None = None
        self._changes = 0

    def device(self, name: str, *identifiers: list[str]) -> str:
        device_id = f"device_{len(self.devices) + 1}"
        self.devices.append(
            {
                "id": device_id,
                "name": name,
                "name_by_user": None,
                "identifiers": [list(pair) for pair in identifiers],
            }
        )
        return device_id

    def entity(self, entity_id: str, platform: str, device_id: str | None) -> None:
        self.entities.append(
            {"entity_id": entity_id, "platform": platform, "device_id": device_id}
        )

    def update(
        self,
        entity_id: str,
        platform: str,
        device_id: str | None,
        installed: str = "1.0",
        latest: str = "1.1",
    ) -> str:
        self.entity(entity_id, platform, device_id)
        self.set(
            entity_id,
            "on" if installed != latest else "off",
            installed_version=installed,
            latest_version=latest,
            in_progress=False,
            update_percentage=None,
        )
        return entity_id

    def zigbee(self, name: str, **versions: str) -> str:
        slug = name.lower().replace(" ", "_")
        device_id = self.device(
            name, ["mqtt", f"zigbee2mqtt_0x{len(self.devices):04x}"]
        )
        return self.update(f"update.{slug}", "mqtt", device_id, **versions)

    def matter(self, name: str, **versions: str) -> str:
        slug = name.lower().replace(" ", "_")
        device_id = self.device(name, ["matter", f"deviceid_{len(self.devices)}"])
        return self.update(f"update.{slug}", "matter", device_id, **versions)

    def device_of(self, entity_id: str) -> str:
        return next(
            str(entity["device_id"])
            for entity in self.entities
            if entity["entity_id"] == entity_id
        )

    def set(self, entity_id: str, state: str | None = None, **attributes: Any) -> None:
        old = self.states.get(entity_id, {"state": "unknown", "attributes": {}})
        self._changes += 1
        self.states[entity_id] = {
            "entity_id": entity_id,
            "state": old["state"] if state is None else state,
            "attributes": {**old["attributes"], **attributes},
            "last_updated": f"2026-01-15T02:00:00.{self._changes:06d}+00:00",
        }

    def remove(self, entity_id: str) -> None:
        """Delete the entity from the registry, as removing the device does."""
        self.entities = [e for e in self.entities if e["entity_id"] != entity_id]
        self.states.pop(entity_id, None)

    def inventory(self) -> Inventory:
        inventory = Inventory()
        inventory.replace(self.entities, self.devices, self.states.values())
        return inventory

    async def install(self, entity_id: str) -> None:
        self.installs.append(entity_id)
        if self.errors:
            raise self.errors.pop(0)
        if self.hold is not None:
            await self.hold.wait()
            if self.after_hold is not None:
                raise self.after_hold

    async def interview(self, device_id: str) -> None:
        self.interviews.append(device_id)


class Queue:
    """The engine wired to the fake, with the inventory kept in step."""

    def __init__(self, home: FakeHome, options: Options, data: Path) -> None:
        self.home = home
        self.clock = Clock()
        self.store = Store.load(data)
        self.engine = Engine(options, self.store, self.clock)
        self.engine.attach(home)

    async def step(self) -> None:
        """Let running calls answer, read Home Assistant again, decide."""
        for _ in range(3):
            await asyncio.sleep(0)
        home = self.home
        self.engine.inventory.replace(home.entities, home.devices, home.states.values())
        await self.engine.step()
        for _ in range(3):
            await asyncio.sleep(0)

    def outcomes(self) -> list[str]:
        return [str(event.outcome) for event in self.store.history]


@pytest.fixture
def home() -> FakeHome:
    return FakeHome()


@pytest.fixture
def queue(home: FakeHome, tmp_path: Path) -> Queue:
    return Queue(home, Options(data_dir=tmp_path), tmp_path)
