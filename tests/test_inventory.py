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

    assert not inventory.in_use(device_id, 5)
    assert not inventory.in_use(None, 5)

    inventory.set_state("cover.bedroom_blind", {"state": "closing"})
    assert inventory.in_use(device_id, 5)

    home.entities[-2]["disabled_by"] = "user"
    assert not inventory.in_use(device_id, 5)


def power(home: FakeHome, device_id: str, value: str, unit: str = "W") -> None:
    home.entity("sensor.plug_power", "mqtt", device_id)
    home.set(
        "sensor.plug_power",
        value,
        device_class="power",
        unit_of_measurement=unit,
    )


def test_a_plug_is_in_use_by_its_load_not_its_switch(home: FakeHome) -> None:
    """A washing machine on the plug: the switch is on either way."""
    plug = home.zigbee("Laundry Plug")
    device_id = home.device_of(plug)
    home.entity("switch.laundry_plug", "mqtt", device_id)
    home.set("switch.laundry_plug", "on")

    power(home, device_id, "0.6")
    assert not home.inventory().in_use(device_id, 5)

    power(home, device_id, "1850")
    assert home.inventory().in_use(device_id, 5)

    power(home, device_id, "0.4", unit="kW")
    assert home.inventory().in_use(device_id, 5)


def test_without_a_reading_the_switch_decides(home: FakeHome) -> None:
    plug = home.zigbee("Laundry Plug")
    device_id = home.device_of(plug)
    home.entity("switch.laundry_plug", "mqtt", device_id)
    home.set("switch.laundry_plug", "on")

    power(home, device_id, "unavailable")
    assert home.inventory().in_use(device_id, 5)

    home.entity("sensor.plug_energy", "mqtt", device_id)
    home.set(
        "sensor.plug_energy", "12.5", device_class="energy", unit_of_measurement="kWh"
    )
    power(home, device_id, "3", unit="dBm")
    assert home.inventory().in_use(device_id, 5)
