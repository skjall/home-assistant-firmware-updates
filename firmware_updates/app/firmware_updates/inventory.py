"""What Home Assistant says about firmware updates, read into targets.

Home Assistant is the only source of truth for whether an update is pending
or running: its update entity carries the installed and the latest version and
whether a transfer is in progress. Nothing here is remembered between reads.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from .config import Protocol
from .protocols import NETWORKS, Entry

State = Mapping[str, Any]

# The states in which a device is being used: an update ends with the device
# restarting, which a lamp that is on shows as going dark.
IN_USE: dict[str, frozenset[str]] = {
    "light": frozenset({"on"}),
    "switch": frozenset({"on"}),
    "fan": frozenset({"on"}),
    "cover": frozenset({"opening", "closing"}),
    "valve": frozenset({"opening", "closing"}),
    "media_player": frozenset({"playing"}),
}


def _percent(raw: Any) -> float | None:
    """Read a percentage; an entity that cannot tell how far it is reports none."""
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        return None
    return float(raw)


def _moment(raw: Any) -> datetime | None:
    """Read a time Home Assistant writes in ISO form; anything else is unknown."""
    try:
        return datetime.fromisoformat(str(raw)) if raw else None
    except ValueError:
        return None


class Unknown(Enum):
    """A power sensor without a reading."""

    UNKNOWN = "unknown"


UNKNOWN = Unknown.UNKNOWN

#: Units Home Assistant reports power in, as a factor to watts.
WATTS: dict[str, float] = {"mW": 0.001, "W": 1.0, "kW": 1000.0, "MW": 1_000_000.0}


@dataclass(frozen=True, slots=True)
class Target:
    """One device's firmware update, as Home Assistant reports it right now."""

    entity_id: str
    device_id: str | None
    protocol: Protocol
    name: str
    installed: str | None
    latest: str | None
    #: Home Assistant can say something about the update right now; while
    #: the device or its bridge is away it cannot, and nothing is concluded.
    available: bool
    pending: bool
    in_progress: bool
    #: How far a running transfer is, in percent, where the entity tells.
    progress: float | None = None
    #: When the update entity last changed its state, as Home Assistant says.
    changed: datetime | None = None


@dataclass(slots=True)
class Inventory:
    """The registries and the states, enough to name and judge every target."""

    entities: dict[str, Entry] = field(default_factory=dict)
    devices: dict[str, Entry] = field(default_factory=dict)
    states: dict[str, State] = field(default_factory=dict)

    def replace(
        self,
        entities: Iterable[Entry],
        devices: Iterable[Entry],
        states: Iterable[State],
    ) -> None:
        """Take a fresh snapshot of the three lists Home Assistant returns.

        State changes keep arriving while the snapshot is read, so a state
        newer than the snapshot's is kept: losing an update's "in progress"
        would free its slot for a second transfer.
        """
        self.entities = {str(entity["entity_id"]): entity for entity in entities}
        self.devices = {str(device["id"]): device for device in devices}
        fresh: dict[str, State] = {}
        for state in states:
            entity_id = str(state["entity_id"])
            known = self.states.get(entity_id)
            if known is not None and str(known.get("last_updated", "")) > str(
                state.get("last_updated", "")
            ):
                fresh[entity_id] = known
            else:
                fresh[entity_id] = state
        self.states = fresh

    def set_state(self, entity_id: str, state: State | None) -> None:
        """Take one state change; None means the entity is gone."""
        if state is None:
            self.states.pop(entity_id, None)
        else:
            self.states[entity_id] = state

    def protocol(self, entity_id: str) -> Protocol | None:
        """Return the network an update entity's transfer travels over, if ours."""
        entity = self.entities.get(entity_id)
        if entity is None or not entity_id.startswith("update."):
            return None
        device = self._device(entity_id)
        for network in NETWORKS.values():
            if network.matches(entity, device):
                return network.protocol
        return None

    def _device(self, entity_id: str) -> Entry | None:
        return self.devices.get(str(self.entities[entity_id].get("device_id")))

    def update_entity_named(self, protocol: Protocol, device_name: str) -> str | None:
        """Return the update entity of the device its bridge calls device_name.

        A bridge knows a device by the name it gave it, which is the device's
        name in Home Assistant before the user renames it there.
        """
        for target in self.targets():
            device = self._device(target.entity_id)
            if (
                target.protocol is protocol
                and device is not None
                and device.get("name") == device_name
            ):
                return target.entity_id
        return None

    def update_entities_behind(self, identifier: str) -> list[str]:
        """Return the update entities of every device connected through a bridge.

        The bridge is the device carrying identifier; its devices name it as
        the device they are connected via.
        """
        bridges = {
            device_id
            for device_id, device in self.devices.items()
            if any(
                len(pair) == 2 and pair[1] == identifier
                for pair in device.get("identifiers") or ()
            )
        }
        found: list[str] = []
        for target in self.targets():
            device = self._device(target.entity_id)
            if device is not None and device.get("via_device_id") in bridges:
                found.append(target.entity_id)
        return found

    def targets(self) -> list[Target]:
        """Return every Zigbee and Matter update entity in the registry."""
        found: list[Target] = []
        for entity_id in sorted(self.entities):
            protocol = self.protocol(entity_id)
            if protocol is not None:
                found.append(self._target(entity_id, protocol))
        return found

    def _target(self, entity_id: str, protocol: Protocol) -> Target:
        entity = self.entities[entity_id]
        state = self.states.get(entity_id) or {}
        attributes: Mapping[str, Any] = state.get("attributes") or {}
        value = state.get("state")
        return Target(
            entity_id=entity_id,
            device_id=entity.get("device_id"),
            protocol=protocol,
            name=self._name(entity_id, attributes),
            installed=attributes.get("installed_version"),
            latest=attributes.get("latest_version"),
            # An update entity is "on" while a newer version is offered and
            # not skipped, "off" otherwise; anything else means unknown.
            available=value in ("on", "off"),
            pending=value == "on",
            in_progress=bool(attributes.get("in_progress")),
            progress=_percent(attributes.get("update_percentage")),
            changed=_moment(state.get("last_changed")),
        )

    def _name(self, entity_id: str, attributes: Mapping[str, Any]) -> str:
        """Return the name the user gave the device, else the one it came with."""
        device = self._device(entity_id)
        if device:
            name = device.get("name_by_user") or device.get("name")
            if name:
                return str(name)
        return str(attributes.get("friendly_name") or entity_id)

    def _parts(self, device_id: str) -> list[str]:
        """Return the entities that show how the device is used.

        Settings and diagnostics (a child lock, an indicator LED) are
        switches as well, but one that is on says nothing about use; neither
        does a disabled entity.
        """
        return [
            entity_id
            for entity_id, entity in self.entities.items()
            if entity.get("device_id") == device_id
            and not entity.get("entity_category")
            and not entity.get("disabled_by")
        ]

    def load(self, device_id: str | None) -> float | Unknown | None:
        """Return the highest power the device reports, in watts.

        None: the device measures no power. UNKNOWN: it has a power sensor
        without a reading. A plug that has just come back says its update is
        pending before it says what it draws; until every sensor reads, nobody
        can say the appliance behind it is off.
        """
        if device_id is None:
            return None
        sensors = [e for e in self._parts(device_id) if self._scale(e) is not None]
        if not sensors:
            return None
        loads = [self._watts(e) for e in sensors]
        known = [w for w in loads if w is not None]
        if len(known) < len(loads):
            return UNKNOWN
        return max(known)

    def active(
        self, device_id: str | None, *, switches: bool
    ) -> tuple[str, str] | None:
        """Return the domain and state that show the device in use, if one does.

        A light that is on, a cover that moves, a player that plays, a switch
        that is on. A switch says nothing for a plug that measures its load:
        it is on whether the appliance behind it runs or idles. So the caller
        leaves switches out when the load is known.
        """
        if device_id is None:
            return None
        for entity_id in self._parts(device_id):
            domain = entity_id.split(".", 1)[0]
            busy = IN_USE.get(domain)
            if not busy or (domain == "switch" and not switches):
                continue
            state = self.states.get(entity_id)
            if state is not None and state.get("state") in busy:
                return domain, str(state["state"])
        return None

    def bears_on_use(self, entity_id: str) -> bool:
        """Whether a change of this entity can change whether a device is used."""
        return (
            entity_id.split(".", 1)[0] in IN_USE or self._scale(entity_id) is not None
        )

    def _scale(self, entity_id: str) -> float | None:
        """Return the factor to watts of a power sensor; None if it is not one.

        Home Assistant keeps a sensor's device class and unit while it is
        unavailable, so a sensor without a reading is still known as one.
        """
        if not entity_id.startswith("sensor."):
            return None
        attributes: Mapping[str, Any] = (self.states.get(entity_id) or {}).get(
            "attributes"
        ) or {}
        if attributes.get("device_class") != "power":
            return None
        return WATTS.get(str(attributes.get("unit_of_measurement")))

    def _watts(self, entity_id: str) -> float | None:
        """Return what a power sensor reads, in watts; None without a reading."""
        scale = self._scale(entity_id)
        if scale is None:
            return None
        try:
            return float(str((self.states.get(entity_id) or {}).get("state"))) * scale
        except ValueError:
            return None
