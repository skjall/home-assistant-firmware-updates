"""Zigbee2MQTT's answers settle an attempt before the entity can."""

from __future__ import annotations

import json

import pytest

from firmware_updates.zigbee2mqtt import Zigbee2Mqtt

from .conftest import FakeHome, Queue

RESPONSE = "zigbee2mqtt/bridge/response/device/ota_update/update"
STATE = "zigbee2mqtt/bridge/state"
COORDINATOR = "0x00124b0000000001"


def mqtt(topic: str, payload: object, *, retain: bool = False) -> dict[str, object]:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return {"topic": topic, "payload": text, "qos": 0, "retain": retain}


def behind_bridge(home: FakeHome, *entity_ids: str) -> None:
    """Connect the devices through a coordinator, as Zigbee2MQTT announces it."""
    bridge = home.device(
        "Zigbee2MQTT Bridge", ["mqtt", f"zigbee2mqtt_bridge_{COORDINATOR}"]
    )
    for entity_id in entity_ids:
        device_id = home.device_of(entity_id)
        next(d for d in home.devices if d["id"] == device_id)["via_device_id"] = bridge


@pytest.fixture
def bridges(queue: Queue) -> Zigbee2Mqtt:
    bridges = Zigbee2Mqtt(queue.engine)
    bridges.handle(
        mqtt(
            "zigbee2mqtt/bridge/info",
            {"coordinator": {"ieee_address": COORDINATOR}},
            retain=True,
        )
    )
    return bridges


async def test_a_failure_frees_the_network_at_once(
    home: FakeHome, queue: Queue, bridges: Zigbee2Mqtt
) -> None:
    light = home.zigbee("Hall Light")
    lamp = home.zigbee("Desk Lamp")
    await queue.step()
    assert home.installs == [lamp]

    bridges.handle(
        mqtt(
            RESPONSE,
            {
                "data": {},
                "status": "error",
                "error": "OTA update of 'Desk Lamp' failed (Device didn't respond)",
            },
        )
    )
    assert queue.engine.wake.is_set()
    await queue.step()

    assert queue.outcomes() == ["did_not_start"]
    assert "Device didn't respond" in str(queue.store.history[0].detail)
    assert home.installs == [lamp, light]


async def test_answers_that_settle_nothing_are_ignored(
    home: FakeHome, queue: Queue, bridges: Zigbee2Mqtt
) -> None:
    light = home.zigbee("Hall Light")
    behind_bridge(home, light)
    await queue.step()

    for message in (
        mqtt(RESPONSE, {"data": {"id": "0x0001"}, "status": "ok"}),
        mqtt(
            RESPONSE,
            {"data": {}, "status": "error", "error": "Device 'x' does not exist"},
        ),
        mqtt(
            RESPONSE,
            {"data": {}, "status": "error", "error": "OTA update of 'Gone' failed"},
        ),
        mqtt(RESPONSE, "not json"),
        mqtt(STATE, {"state": "online"}),
        mqtt("zigbee2mqtt/bridge/info", {"version": "2.0"}),
        # Old news from before the add-on listened.
        mqtt(STATE, {"state": "offline"}, retain=True),
        # A second instance nobody told us about.
        mqtt("garage/bridge/state", "offline"),
    ):
        bridges.handle(message)

    assert queue.outcomes() == []


async def test_a_bridge_that_goes_offline_ends_only_its_own_transfers(
    home: FakeHome, tmp_path: object, queue: Queue, bridges: Zigbee2Mqtt
) -> None:
    light = home.zigbee("Hall Light")
    sensor = home.matter("Window Sensor")
    behind_bridge(home, light)
    await queue.step()
    home.set(light, in_progress=True)
    await queue.step()

    bridges.handle(mqtt(STATE, "offline"))

    assert queue.outcomes() == ["interrupted"]
    assert queue.store.records[sensor].running
    bridges.handle(mqtt(STATE, {"state": "offline"}))
    assert queue.outcomes() == ["interrupted"]


async def test_a_failure_for_a_device_that_is_not_running_changes_nothing(
    home: FakeHome, queue: Queue
) -> None:
    home.zigbee("Hall Light")
    queue.engine.report_failure("update.hall_light", "late answer")
    queue.engine.report_failure("update.unknown", "late answer")

    assert queue.outcomes() == []
