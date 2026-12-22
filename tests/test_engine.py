"""The queue against an invented Home Assistant, one night at a time."""

from __future__ import annotations

import asyncio
from datetime import time
from pathlib import Path

from firmware_updates import policy
from firmware_updates.config import InUse, Options, Protocol, Schedule
from firmware_updates.homeassistant import ConnectionLost, Refused
from firmware_updates.protocols import NETWORKS

from .conftest import NOON, FakeHome, Queue


def finish(home: FakeHome, entity_id: str) -> None:
    """The device now runs the offered firmware."""
    latest = home.states[entity_id]["attributes"]["latest_version"]
    home.set(entity_id, "off", installed_version=latest, in_progress=False)


async def test_a_pending_update_is_installed_and_recorded(
    home: FakeHome, queue: Queue
) -> None:
    plug = home.zigbee("Living Room Plug")

    await queue.step()
    assert home.installs == [plug]

    home.set(plug, in_progress=True, update_percentage=40)
    await queue.step()
    finish(home, plug)
    await queue.step()

    assert queue.outcomes() == ["done"]
    assert queue.store.records == {}
    event = queue.store.history[0]
    assert (event.installed, event.target, event.attempt) == ("1.0", "1.1", 1)


async def test_never_more_than_the_limit_per_network(
    home: FakeHome, queue: Queue
) -> None:
    first = home.zigbee("Hall Light")
    second = home.zigbee("Desk Lamp")
    sensor = home.matter("Window Sensor")

    await queue.step()
    await queue.step()
    assert sorted(home.installs) == sorted([second, sensor])

    home.set(second, in_progress=True)
    await queue.step()
    assert first not in home.installs

    finish(home, second)
    await queue.step()
    assert home.installs.count(first) == 1


async def test_an_update_started_by_hand_takes_the_slot(
    home: FakeHome, queue: Queue
) -> None:
    home.zigbee("Hall Light")
    by_hand = home.zigbee("Desk Lamp")
    home.set(by_hand, in_progress=True)

    await queue.step()

    assert home.installs == []


async def test_a_limit_of_zero_updates_nothing_on_that_network(
    home: FakeHome, tmp_path: Path
) -> None:
    home.zigbee("Hall Light")
    sensor = home.matter("Window Sensor")
    queue = Queue(
        home,
        Options(
            data_dir=tmp_path, concurrency={Protocol.ZIGBEE: 0, Protocol.MATTER: 1}
        ),
        tmp_path,
    )

    await queue.step()

    assert home.installs == [sensor]


async def test_nothing_starts_outside_the_window(home: FakeHome, queue: Queue) -> None:
    home.zigbee("Hall Light")
    queue.clock.now = NOON

    await queue.step()

    assert home.installs == []
    assert len(queue.store.records) == 1


async def test_a_running_update_is_followed_after_the_window_closes(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    await queue.step()
    home.set(light, in_progress=True)
    queue.clock.now = NOON
    await queue.step()
    finish(home, light)
    await queue.step()

    assert queue.outcomes() == ["done"]


async def test_always_starts_at_any_hour(home: FakeHome, tmp_path: Path) -> None:
    light = home.zigbee("Hall Light")
    queue = Queue(home, Options(data_dir=tmp_path, schedule=Schedule.ALWAYS), tmp_path)
    queue.clock.now = NOON

    await queue.step()

    assert home.installs == [light]


async def test_a_window_across_midnight(home: FakeHome, tmp_path: Path) -> None:
    light = home.zigbee("Hall Light")
    options = Options(data_dir=tmp_path, window_start=time(22), window_end=time(2))
    queue = Queue(home, options, tmp_path)
    queue.clock.now = queue.clock.now.replace(hour=23)

    await queue.step()

    assert home.installs == [light]


async def test_a_device_in_use_waits_without_losing_an_attempt(
    home: FakeHome, queue: Queue
) -> None:
    lamp = home.zigbee("Desk Lamp")
    home.entity("light.desk_lamp", "mqtt", home.device_of(lamp))
    home.set("light.desk_lamp", "on")

    await queue.step()
    assert home.installs == []
    assert queue.store.records[lamp].attempts == 0

    home.set("light.desk_lamp", "off")
    await queue.step()
    assert home.installs == [lamp]


async def test_a_device_in_use_is_updated_when_told_not_to_wait(
    home: FakeHome, tmp_path: Path
) -> None:
    lamp = home.zigbee("Desk Lamp")
    home.entity("light.desk_lamp", "mqtt", home.device_of(lamp))
    home.set("light.desk_lamp", "on")
    queue = Queue(
        home, Options(data_dir=tmp_path, devices_in_use=InUse.UPDATE), tmp_path
    )

    await queue.step()

    assert home.installs == [lamp]


async def test_an_update_that_never_begins_is_tried_again_later(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    await queue.step()

    grace = NETWORKS[Protocol.ZIGBEE].start_grace
    queue.clock.advance(seconds=grace.total_seconds() + 1)
    await queue.step()
    assert queue.outcomes() == ["did_not_start"]
    assert home.installs == [light]

    queue.clock.advance(minutes=14)
    await queue.step()
    assert home.installs == [light]

    queue.clock.advance(minutes=2)
    await queue.step()
    assert home.installs == [light, light]


async def test_a_transfer_that_stops_halfway_is_interrupted(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    await queue.step()
    home.set(light, in_progress=True, update_percentage=60)
    await queue.step()

    home.set(light, in_progress=False, update_percentage=None)
    await queue.step()
    assert queue.outcomes() == []

    queue.clock.advance(
        seconds=NETWORKS[Protocol.ZIGBEE].stall_grace.total_seconds() + 1
    )
    await queue.step()

    assert queue.outcomes() == ["interrupted"]
    assert queue.store.records[light].attempts == 1


async def test_a_moment_without_progress_keeps_the_slot(
    home: FakeHome, queue: Queue
) -> None:
    """Matter drops "in progress" right after the start; the transfer goes on."""
    first = home.matter("Office Plug")
    second = home.matter("Kitchen Plug")
    await queue.step()
    (started,) = home.installs
    home.set(started, in_progress=True, update_percentage=1)
    await queue.step()

    home.set(started, in_progress=False)
    await queue.step()
    home.set(started, in_progress=True, update_percentage=9)
    await queue.step()

    assert queue.outcomes() == []
    assert home.installs == [started]
    assert {first, second} - {started}


async def test_the_restart_at_the_end_is_not_a_failure(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    await queue.step()
    home.set(light, in_progress=True)
    await queue.step()

    home.set(light, "unavailable", in_progress=False)
    queue.clock.advance(minutes=3)
    await queue.step()
    assert queue.outcomes() == []

    finish(home, light)
    await queue.step()
    assert queue.outcomes() == ["done"]


async def test_a_device_that_does_not_come_back_is_interrupted(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    await queue.step()
    home.set(light, "unavailable")

    queue.clock.advance(seconds=policy.REBOOT_GRACE.total_seconds() + 1)
    await queue.step()

    assert queue.outcomes() == ["interrupted"]


async def test_a_refusal_is_recorded_with_its_reason(
    home: FakeHome, queue: Queue
) -> None:
    home.zigbee("Hall Light")
    home.errors.append(Refused("No update available"))

    await queue.step()
    await queue.step()

    assert queue.outcomes() == ["refused"]
    assert queue.store.history[0].detail == "No update available"


async def test_a_matter_node_that_is_not_ready_is_read_again_first(
    home: FakeHome, queue: Queue
) -> None:
    sensor = home.matter("Window Sensor")
    home.errors.append(Refused("Device is not ready to install updates"))

    await queue.step()

    assert home.interviews == [home.device_of(sensor)]
    assert home.installs == [sensor, sensor]
    assert queue.outcomes() == []


async def test_not_ready_on_zigbee_is_an_ordinary_refusal(
    home: FakeHome, queue: Queue
) -> None:
    home.zigbee("Hall Light")
    home.errors.append(Refused("Device is not ready to install updates"))

    await queue.step()

    assert home.interviews == []
    assert queue.outcomes() == ["refused"]


async def test_a_matter_transfer_is_alive_while_home_assistant_works_on_it(
    home: FakeHome, queue: Queue
) -> None:
    sensor = home.matter("Window Sensor")
    home.hold = asyncio.Event()
    await queue.step()

    queue.clock.advance(minutes=30)
    await queue.step()
    assert queue.outcomes() == []

    finish(home, sensor)
    home.hold.set()
    await queue.step()
    assert queue.outcomes() == ["done"]


async def test_a_failed_matter_transfer_after_progress_is_interrupted(
    home: FakeHome, queue: Queue
) -> None:
    sensor = home.matter("Window Sensor")
    home.hold = asyncio.Event()
    await queue.step()
    home.set(sensor, in_progress=True)
    await queue.step()

    home.after_hold = Refused("Error updating: transfer aborted")
    home.hold.set()
    await queue.step()

    record = queue.store.records[sensor]
    assert record.attempts == 1
    assert queue.outcomes() == ["interrupted"]


async def test_a_lost_connection_leaves_the_verdict_to_the_state(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    home.errors.append(ConnectionLost("the websocket closed"))
    await queue.step()
    assert queue.outcomes() == []

    finish(home, light)
    await queue.step()
    assert queue.outcomes() == ["done"]


async def test_after_the_last_attempt_the_device_waits_for_new_firmware(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    for _ in range(policy.MAX_ATTEMPTS):
        home.errors.append(Refused("Device is busy"))
        await queue.step()
        await queue.step()
        # Past the longest wait, and back in the window of the next night.
        queue.clock.advance(hours=24, minutes=1)

    assert queue.outcomes() == ["refused"] * policy.MAX_ATTEMPTS + ["gave_up"]
    await queue.step()
    assert len(home.installs) == policy.MAX_ATTEMPTS

    home.set(light, latest_version="1.2")
    await queue.step()
    await queue.step()
    assert len(home.installs) == policy.MAX_ATTEMPTS + 1


async def test_an_update_installed_by_hand_leaves_the_queue(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    queue.clock.now = NOON
    await queue.step()

    finish(home, light)
    await queue.step()

    assert queue.store.records == {}
    assert queue.outcomes() == []


async def test_a_removed_device_leaves_the_queue(home: FakeHome, queue: Queue) -> None:
    light = home.zigbee("Hall Light")
    await queue.step()

    home.remove(light)
    await queue.step()

    assert queue.store.records == {}


async def test_a_bridge_restart_keeps_attempts_and_waits(
    home: FakeHome, queue: Queue
) -> None:
    """While Home Assistant cannot tell, nothing is forgotten."""
    light = home.zigbee("Hall Light")
    home.errors.append(Refused("Device is busy"))
    await queue.step()
    await queue.step()
    record = queue.store.records[light]
    assert record.attempts == 1

    home.set(light, "unavailable")
    await queue.step()
    del home.states[light]
    await queue.step()

    assert queue.store.records[light] is record
    assert record.attempts == 1 and record.next_attempt is not None


async def test_a_switched_on_setting_is_not_use(home: FakeHome, queue: Queue) -> None:
    lamp = home.zigbee("Desk Lamp")
    home.entity("switch.desk_lamp_child_lock", "mqtt", home.device_of(lamp))
    home.entities[-1]["entity_category"] = "config"
    home.set("switch.desk_lamp_child_lock", "on")

    await queue.step()

    assert home.installs == [lamp]


async def test_a_state_newer_than_the_snapshot_is_kept(
    home: FakeHome, queue: Queue
) -> None:
    """An update started by hand during a reload still holds its slot."""
    home.zigbee("Hall Light")
    by_hand = home.zigbee("Desk Lamp")
    snapshot = [dict(state) for state in home.states.values()]
    home.set(by_hand, in_progress=True)
    queue.engine.on_state_changed(
        {"data": {"entity_id": by_hand, "new_state": home.states[by_hand]}}
    )

    queue.engine.inventory.replace(home.entities, home.devices, snapshot)
    await queue.engine.step()

    assert home.installs == []


async def test_a_restart_resumes_without_starting_twice(
    home: FakeHome, queue: Queue, tmp_path: Path
) -> None:
    home.zigbee("Hall Light")
    home.zigbee("Desk Lamp")
    await queue.step()
    assert len(home.installs) == 1
    running = home.installs[0]

    again = Queue(home, Options(data_dir=tmp_path), tmp_path)
    again.clock.now = queue.clock.now
    await again.step()
    assert len(home.installs) == 1

    finish(home, running)
    await again.step()
    assert again.outcomes() == ["done"]


async def test_a_state_change_reaches_the_inventory_and_wakes_the_queue(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    queue.engine.on_state_changed(
        {"data": {"entity_id": "sensor.outside", "new_state": {"state": "4"}}}
    )
    assert not queue.engine.wake.is_set()

    queue.engine.on_state_changed({"data": {"entity_id": light, "new_state": None}})
    assert queue.engine.wake.is_set()
    assert light not in queue.engine.inventory.states


def laundry(home: FakeHome) -> str:
    """A plug feeding a washing machine; its switch is on either way."""
    plug = home.zigbee("Laundry Plug")
    device_id = home.device_of(plug)
    home.entity("switch.laundry_plug", "mqtt", device_id)
    home.entity("sensor.laundry_plug_power", "mqtt", device_id)
    home.set("switch.laundry_plug", "on")
    return plug


def draw(home: FakeHome, watts: str) -> None:
    home.set(
        "sensor.laundry_plug_power",
        watts,
        device_class="power",
        unit_of_measurement="W",
    )


async def test_a_plug_in_standby_is_updated_once_it_stayed_quiet(
    home: FakeHome, queue: Queue
) -> None:
    plug = laundry(home)
    draw(home, "0.6")

    await queue.step()
    assert home.installs == []

    queue.clock.advance(seconds=policy.LOAD_QUIET.total_seconds() + 1)
    await queue.step()
    assert home.installs == [plug]


async def test_a_pause_in_a_washing_programme_is_not_its_end(
    home: FakeHome, queue: Queue
) -> None:
    plug = laundry(home)
    draw(home, "1850")
    queue.clock.advance(minutes=30)
    await queue.step()

    draw(home, "2")
    queue.clock.advance(minutes=10)
    await queue.step()
    assert home.installs == []

    queue.clock.advance(minutes=6)
    await queue.step()
    assert home.installs == [plug]


async def test_a_dimmed_light_is_in_use_whatever_it_draws(
    home: FakeHome, queue: Queue
) -> None:
    lamp = home.zigbee("Desk Lamp")
    device_id = home.device_of(lamp)
    home.entity("light.desk_lamp", "mqtt", device_id)
    home.set("light.desk_lamp", "on")
    home.entity("sensor.desk_lamp_power", "mqtt", device_id)
    home.set(
        "sensor.desk_lamp_power", "3", device_class="power", unit_of_measurement="W"
    )
    queue.clock.advance(hours=1)

    await queue.step()

    assert home.installs == []


async def test_a_power_reading_wakes_the_queue(home: FakeHome, queue: Queue) -> None:
    laundry(home)
    draw(home, "0.5")
    queue.engine.inventory = home.inventory()
    queue.engine.on_state_changed(
        {
            "data": {
                "entity_id": "sensor.laundry_plug_power",
                "new_state": home.states["sensor.laundry_plug_power"],
            }
        }
    )

    assert queue.engine.wake.is_set()


async def test_a_renamed_update_keeps_its_place_and_is_not_started_again(
    home: FakeHome, queue: Queue
) -> None:
    plug = home.zigbee("Living Room Plug")
    await queue.step()
    assert home.installs == [plug]

    renamed = "update.kitchen_plug"
    for entity in home.entities:
        if entity["entity_id"] == plug:
            entity["entity_id"] = renamed
    home.states[renamed] = {**home.states.pop(plug), "entity_id": renamed}
    queue.engine.on_registry_changed(
        {"action": "update", "entity_id": renamed, "old_entity_id": plug}
    )
    await queue.step()

    assert home.installs == [plug]
    assert list(queue.store.records) == [renamed]
    assert queue.store.records[renamed].running


async def test_options_saved_later_decide_the_next_step(
    home: FakeHome, tmp_path: Path
) -> None:
    light = home.zigbee("Hall Light")
    queue = Queue(home, Options(data_dir=tmp_path, schedule=Schedule.ALWAYS), tmp_path)
    queue.clock.now = NOON
    queue.engine.use_options(Options(data_dir=tmp_path, schedule=Schedule.WINDOW))

    await queue.step()

    assert home.installs == []
    assert light in queue.store.records


async def test_a_plug_whose_power_is_not_known_yet_waits(
    home: FakeHome, queue: Queue
) -> None:
    """A plug back after an outage offers its update before it reports power."""
    plug = laundry(home)
    home.set(
        "sensor.laundry_plug_power",
        "unavailable",
        device_class="power",
        unit_of_measurement="W",
    )
    queue.clock.advance(hours=2)

    await queue.step()
    assert home.installs == []

    draw(home, "0.6")
    queue.clock.advance(minutes=10)
    await queue.step()
    assert home.installs == []

    queue.clock.advance(seconds=policy.LOAD_QUIET.total_seconds())
    await queue.step()
    assert home.installs == [plug]
