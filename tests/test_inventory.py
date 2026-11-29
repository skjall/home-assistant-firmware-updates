"""Which update entities are ours, and what they say."""

from __future__ import annotations

from firmware_updates.config import Protocol

from .conftest import FakeHome


def test_zigbee2mqtt_and_matter_are_recognised_others_are_not(home: FakeHome) -> None:
    light = home.zigbee("Hall Light")
    sensor = home.matter("Window Sensor")
    other = home.device("Bridge", ["mqtt", "tasmota_1234"])
    home.update("update.bridge", "mqtt", other)
    home.update("update.core", "hassio", None)
    home.entity("update.orphan", "mqtt", None)

    inventory = home.inventory()

    assert {t.entity_id: t.protocol for t in inventory.targets()} == {
        light: Protocol.ZIGBEE,
        sensor: Protocol.MATTER,
    }
    assert inventory.protocol("light.hall_light") is None
    assert inventory.protocol("update.orphan") is None


def test_a_target_reads_versions_progress_and_the_users_name(home: FakeHome) -> None:
    light = home.zigbee("Hall Light")
    home.devices[0]["name_by_user"] = "Ceiling"
    home.set(light, in_progress=True, update_percentage=12)

    (target,) = home.inventory().targets()

    assert (target.name, target.installed, target.latest) == ("Ceiling", "1.0", "1.1")
    assert target.pending and target.available and target.in_progress


def test_without_a_state_nothing_is_known(home: FakeHome) -> None:
    light = home.zigbee("Hall Light")
    del home.states[light]

    (target,) = home.inventory().targets()

    assert not target.available and not target.pending


def test_a_device_without_a_name_is_named_by_its_entity(home: FakeHome) -> None:
    home.update("update.loose", "matter", None)
    home.set("update.loose", friendly_name="Loose Update")

    (target,) = home.inventory().targets()

    assert target.name == "Loose Update"


def test_in_use_looks_at_every_part_of_the_device(home: FakeHome) -> None:
    blind = home.zigbee("Bedroom Blind")
    device_id = home.device_of(blind)
    home.entity("cover.bedroom_blind", "mqtt", device_id)
    home.entity("sensor.bedroom_blind_battery", "mqtt", device_id)
    home.set("sensor.bedroom_blind_battery", "80")
    home.set("cover.bedroom_blind", "open")
    inventory = home.inventory()

    assert not inventory.in_use(device_id)
    assert not inventory.in_use(None)

    inventory.set_state("cover.bedroom_blind", {"state": "closing"})
    assert inventory.in_use(device_id)

    home.entities[-2]["disabled_by"] = "user"
    assert not inventory.in_use(device_id)
