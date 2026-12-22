"""Which update entities are ours, and what they say."""

from __future__ import annotations

from datetime import UTC, datetime

from firmware_updates.config import Protocol
from firmware_updates.inventory import UNKNOWN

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

    assert not inventory.active(device_id, switches=True)
    assert not inventory.active(None, switches=True)

    inventory.set_state("cover.bedroom_blind", {"state": "closing"})
    assert inventory.active(device_id, switches=True) == ("cover", "closing")

    home.entities[-2]["disabled_by"] = "user"
    assert not inventory.active(device_id, switches=True)


def power(home: FakeHome, device_id: str, value: str, unit: str = "W") -> None:
    home.entity("sensor.plug_power", "mqtt", device_id)
    home.set(
        "sensor.plug_power",
        value,
        device_class="power",
        unit_of_measurement=unit,
    )


def test_a_plug_reports_its_load_and_its_switch_separately(home: FakeHome) -> None:
    """A washing machine on the plug: the switch is on either way."""
    plug = home.zigbee("Laundry Plug")
    device_id = home.device_of(plug)
    home.entity("switch.laundry_plug", "mqtt", device_id)
    home.set("switch.laundry_plug", "on")
    power(home, device_id, "0.4", unit="kW")
    inventory = home.inventory()

    assert inventory.load(device_id) == 400
    assert inventory.active(device_id, switches=True)
    assert not inventory.active(device_id, switches=False)
    assert inventory.bears_on_use("sensor.plug_power")
    assert inventory.bears_on_use("switch.laundry_plug")
    assert not inventory.load(None)


def test_readings_that_are_not_power_are_not_a_load(home: FakeHome) -> None:
    plug = home.zigbee("Laundry Plug")
    device_id = home.device_of(plug)
    power(home, device_id, "unavailable")
    home.entity("sensor.plug_energy", "mqtt", device_id)
    home.set(
        "sensor.plug_energy", "12.5", device_class="energy", unit_of_measurement="kWh"
    )
    inventory = home.inventory()

    # The power sensor has no reading, so the load is unknown; the energy
    # sensor's 12.5 kWh is no load at all.
    assert inventory.load(device_id) is UNKNOWN
    assert not inventory.bears_on_use("sensor.plug_energy")

    power(home, device_id, "3", unit="dBm")
    assert home.inventory().load(device_id) is None


def test_an_update_entity_tells_when_it_last_changed(home: FakeHome) -> None:
    light = home.zigbee("Hall Light")
    home.states[light]["last_changed"] = "2026-01-15T01:10:00+00:00"
    inventory = home.inventory()

    (target,) = inventory.targets()
    assert target.changed == datetime(2026, 1, 15, 1, 10, tzinfo=UTC)

    for unknown in ("not a time", None):
        home.states[light]["last_changed"] = unknown
        (target,) = home.inventory().targets()
        assert target.changed is None


def test_a_device_with_a_sensor_without_reading_has_an_unknown_load(
    home: FakeHome,
) -> None:
    """Two channels: one is back, the other is not; the load is not known."""
    plug = home.zigbee("Twin Plug")
    device_id = home.device_of(plug)
    power(home, device_id, "0.6")
    home.entity("sensor.plug_power_2", "mqtt", device_id)
    home.set(
        "sensor.plug_power_2",
        "unavailable",
        device_class="power",
        unit_of_measurement="W",
    )

    assert home.inventory().load(device_id) is UNKNOWN
