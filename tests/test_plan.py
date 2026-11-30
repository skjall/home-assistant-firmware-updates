"""Why each waiting device waits, decided by the rules that start updates."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from pathlib import Path

from firmware_updates import policy
from firmware_updates.config import InUse, Options, Protocol, Schedule
from firmware_updates.homeassistant import Refused
from firmware_updates.policy import Reason

from .conftest import NIGHT, NOON, FakeHome, Queue


def reasons(queue: Queue) -> dict[str, tuple[Reason, datetime | None]]:
    return {
        d.target.entity_id: (d.reason, d.at) for d in queue.engine.plan(queue.clock.now)
    }


def causes(queue: Queue) -> dict[str, policy.Cause | None]:
    return {d.target.entity_id: d.cause for d in queue.engine.plan(queue.clock.now)}


async def read(queue: Queue) -> None:
    """Read Home Assistant without deciding, as the page does between steps."""
    home = queue.home
    queue.engine.inventory.replace(home.entities, home.devices, home.states.values())


async def test_a_device_with_nothing_in_its_way_starts(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    await read(queue)

    assert reasons(queue) == {light: (Reason.STARTS, NIGHT)}
    assert [t.entity_id for t in queue.engine.inventory.targets()] == [light]


async def test_outside_the_window_everything_waits_for_its_opening(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    queue.clock.now = NOON
    await queue.step()

    opening = datetime(2026, 1, 16, 1, 0, tzinfo=UTC)
    assert reasons(queue) == {light: (Reason.OUTSIDE_WINDOW, opening)}
    assert home.installs == []


async def test_behind_a_running_update_a_device_waits_for_room(
    home: FakeHome, queue: Queue
) -> None:
    first = home.zigbee("Hall Light")
    second = home.zigbee("Desk Lamp")
    await queue.step()
    (started,) = home.installs

    waiting = second if started == first else first
    assert reasons(queue) == {waiting: (Reason.NETWORK_BUSY, None)}


async def test_a_device_in_use_waits_until_it_is_off(
    home: FakeHome, queue: Queue
) -> None:
    lamp = home.matter("Desk Lamp")
    home.entity("light.desk_lamp", "matter", home.device_of(lamp))
    home.set("light.desk_lamp", "on")
    await queue.step()

    assert reasons(queue) == {lamp: (Reason.IN_USE, None)}


async def test_after_a_failure_the_next_try_is_shown_inside_the_window(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    home.errors.append(Refused("Device is busy"))
    await queue.step()
    await queue.step()

    (reason, at) = reasons(queue)[light]
    assert reason is Reason.RETRY
    assert at == NIGHT + policy.backoff(1)


async def test_a_retry_due_after_the_window_closes_waits_for_the_next_one(
    home: FakeHome, tmp_path: Path
) -> None:
    queue = Queue(
        home,
        Options(window_start=time(1), window_end=time(2), data_dir=tmp_path),
        tmp_path,
    )
    queue.clock.now = NIGHT.replace(hour=1, minute=55)
    light = home.zigbee("Hall Light")
    home.errors.append(Refused("Device is busy"))
    await queue.step()
    await queue.step()

    assert reasons(queue)[light] == (
        Reason.RETRY,
        datetime(2026, 1, 16, 1, 0, tzinfo=UTC),
    )


async def test_after_the_last_attempt_it_waits_for_newer_firmware(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    for _ in range(policy.MAX_ATTEMPTS):
        home.errors.append(Refused("Device is busy"))
        await queue.step()
        await queue.step()
        queue.clock.advance(hours=24, minutes=1)

    assert reasons(queue) == {light: (Reason.GAVE_UP, None)}


async def test_an_unreachable_device_keeps_its_place(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    queue.clock.now = NOON
    await queue.step()
    home.set(light, "unavailable")
    await read(queue)

    assert reasons(queue) == {light: (Reason.UNAVAILABLE, None)}


async def test_an_unreachable_device_the_queue_never_saw_is_not_listed(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    home.set(light, "unavailable")
    await read(queue)

    assert reasons(queue) == {}


async def test_a_network_set_to_zero_says_so_before_anything_else(
    home: FakeHome, tmp_path: Path
) -> None:
    options = Options(
        concurrency={Protocol.ZIGBEE: 0, Protocol.MATTER: 1}, data_dir=tmp_path
    )
    queue = Queue(home, options, tmp_path)
    light = home.zigbee("Hall Light")
    sensor = home.matter("Window Sensor")
    queue.clock.now = NOON
    await queue.step()

    found = reasons(queue)
    assert found[light] == (Reason.DISABLED, None)
    assert found[sensor][0] is Reason.OUTSIDE_WINDOW


async def test_running_updates_are_not_waiting(home: FakeHome, queue: Queue) -> None:
    light = home.zigbee("Hall Light")
    by_hand = home.zigbee("Desk Lamp")
    home.set(by_hand, in_progress=True)
    await queue.step()

    assert light not in home.installs
    assert reasons(queue) == {light: (Reason.NETWORK_BUSY, None)}


async def test_in_use_does_not_hold_back_when_told_not_to_wait(
    home: FakeHome, tmp_path: Path
) -> None:
    options = Options(
        devices_in_use=InUse.UPDATE, schedule=Schedule.ALWAYS, data_dir=tmp_path
    )
    queue = Queue(home, options, tmp_path)
    lamp = home.matter("Desk Lamp")
    home.entity("light.desk_lamp", "matter", home.device_of(lamp))
    home.set("light.desk_lamp", "on")
    await read(queue)

    assert reasons(queue) == {lamp: (Reason.STARTS, queue.clock.now)}


async def test_a_device_in_use_on_a_busy_network_is_named_as_in_use(
    home: FakeHome, queue: Queue
) -> None:
    running = home.zigbee("Hall Light")
    home.set(running, in_progress=True)
    lamp = home.zigbee("Desk Lamp")
    home.entity("light.desk_lamp", "mqtt", home.device_of(lamp))
    home.set("light.desk_lamp", "on")
    await read(queue)

    assert reasons(queue) == {lamp: (Reason.IN_USE, None)}


def plug(home: FakeHome, watts: str) -> str:
    """A plug with a switch that is on and a power reading of watts."""
    entity = home.zigbee("Laundry Plug")
    device_id = home.device_of(entity)
    home.entity("switch.laundry_plug", "mqtt", device_id)
    home.set("switch.laundry_plug", "on")
    home.entity("sensor.laundry_plug_power", "mqtt", device_id)
    home.set(
        "sensor.laundry_plug_power",
        watts,
        device_class="power",
        unit_of_measurement="W",
    )
    return entity


async def test_a_device_in_use_names_the_state_that_shows_it(
    home: FakeHome, queue: Queue
) -> None:
    lamp = home.matter("Desk Lamp")
    home.entity("light.desk_lamp", "matter", home.device_of(lamp))
    home.set("light.desk_lamp", "on")
    await read(queue)

    assert causes(queue) == {lamp: policy.Active("light", "on")}


async def test_a_plug_drawing_power_names_its_load_and_the_limit(
    home: FakeHome, queue: Queue
) -> None:
    entity = plug(home, "1850")
    await read(queue)

    assert causes(queue) == {entity: policy.Load(1850.0, 5.0)}


async def test_a_quiet_plug_says_how_long_it_was_quiet_and_how_long_to_go(
    home: FakeHome, queue: Queue
) -> None:
    entity = plug(home, "1850")
    await read(queue)
    queue.engine.plan(queue.clock.now)
    home.set("sensor.laundry_plug_power", "2")
    await read(queue)
    queue.clock.advance(minutes=8)

    assert causes(queue) == {
        entity: policy.Quiet(
            timedelta(minutes=8), policy.LOAD_QUIET - timedelta(minutes=8), 5.0
        )
    }


async def test_a_quiet_plug_counts_from_the_start_until_it_was_seen_loaded(
    home: FakeHome, queue: Queue
) -> None:
    entity = plug(home, "0.4")
    await read(queue)
    queue.clock.advance(minutes=3)

    (cause,) = causes(queue).values()
    assert isinstance(cause, policy.Quiet)
    assert cause.below_for == timedelta(minutes=3)
    assert entity in causes(queue)


async def test_a_light_on_a_plug_that_measures_is_named_as_the_light(
    home: FakeHome, queue: Queue
) -> None:
    entity = plug(home, "0.4")
    home.entity("light.laundry_plug", "mqtt", home.device_of(entity))
    home.set("light.laundry_plug", "on")
    await read(queue)

    assert causes(queue) == {entity: policy.Active("light", "on")}


async def test_a_busy_network_numbers_its_queue_in_the_order_it_starts(
    home: FakeHome, queue: Queue
) -> None:
    running = home.zigbee("Hall Light")
    home.set(running, in_progress=True)
    first = home.zigbee("Desk Lamp")
    second = home.zigbee("Porch Light")
    sensor = home.matter("Window Sensor")
    await queue.step()

    found = causes(queue)
    order = [d.target.entity_id for d in queue.engine.plan(queue.clock.now)]
    places = {found[e].place: e for e in (first, second)}  # type: ignore[union-attr]
    assert [places[1], places[2]] == [e for e in order if e in (first, second)]
    assert found[first] == policy.Place(found[first].place, 1, 1)  # type: ignore[union-attr]
    assert sensor not in found


async def test_a_retry_names_its_attempt_and_how_the_last_one_ended(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    home.errors.append(Refused("Device is busy"))
    await queue.step()
    await queue.step()

    cause = causes(queue)[light]
    assert isinstance(cause, policy.Retry)
    assert (cause.attempt, cause.of) == (2, policy.MAX_ATTEMPTS)
    assert cause.last is not None
    assert (cause.last.outcome, cause.last.detail) == ("refused", "Device is busy")


async def test_a_device_given_up_names_its_attempts_and_the_last_failure(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    for _ in range(policy.MAX_ATTEMPTS):
        home.errors.append(Refused("Device is busy"))
        await queue.step()
        await queue.step()
        queue.clock.advance(hours=24, minutes=1)

    cause = causes(queue)[light]
    assert isinstance(cause, policy.GaveUp)
    assert cause.attempts == policy.MAX_ATTEMPTS
    assert cause.last is not None
    assert cause.last.outcome == "refused"


async def test_an_unreachable_device_says_since_when(
    home: FakeHome, queue: Queue
) -> None:
    light = home.zigbee("Hall Light")
    queue.clock.now = NOON
    await queue.step()
    home.set(light, "unavailable")
    home.states[light]["last_changed"] = "2026-01-15T11:40:00+00:00"
    await read(queue)

    assert causes(queue) == {
        light: policy.Away(datetime(2026, 1, 15, 11, 40, tzinfo=UTC))
    }
