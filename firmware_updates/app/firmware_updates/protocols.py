"""Each radio network the queue knows, and how its updates behave.

A third network is one more entry in NETWORKS and one more limit in the
options; nothing else in the queue tells networks apart.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from .config import Protocol

Entry = Mapping[str, Any]


def _is_matter(entity: Entry, device: Entry | None) -> bool:
    return entity.get("platform") == "matter"


def _is_zigbee2mqtt(entity: Entry, device: Entry | None) -> bool:
    """Zigbee2MQTT publishes its devices over MQTT with this identifier."""
    if entity.get("platform") != "mqtt" or device is None:
        return False
    return any(
        len(pair) == 2 and str(pair[1]).startswith("zigbee2mqtt_")
        for pair in device.get("identifiers") or ()
    )


@dataclass(frozen=True, slots=True)
class Network:
    """What the queue needs to know about one network's updates."""

    protocol: Protocol
    #: Whether an update entity, with its device, belongs to this network.
    matches: Callable[[Entry, Entry | None], bool]
    #: How long after the request an update may take to show progress before
    #: the attempt counts as never begun and its slot is free again.
    start_grace: timedelta
    #: How long a transfer that has shown progress may stop showing it
    #: before it counts as interrupted and its slot is free again.
    stall_grace: timedelta = timedelta(minutes=2)
    #: The refusal that reading the device again usually clears, if any.
    not_ready: str | None = None


NETWORKS: dict[Protocol, Network] = {
    # Home Assistant answers a Matter request as soon as the device took it;
    # the device then reports the transfer itself, and right after the start
    # it drops "in progress" for a moment while the transfer goes on. "Not
    # ready" comes from a stale description of the node, which an interview
    # reads again.
    Protocol.MATTER: Network(
        Protocol.MATTER,
        _is_matter,
        start_grace=timedelta(minutes=2),
        not_ready="not ready to install updates",
    ),
    # Home Assistant answers a Zigbee request as soon as it is handed to
    # Zigbee2MQTT, which may still be waiting for a sleeping device to wake.
    # Until it gives up, a second transfer could start on the same network,
    # so the slot is held generously.
    Protocol.ZIGBEE: Network(
        Protocol.ZIGBEE,
        _is_zigbee2mqtt,
        start_grace=timedelta(minutes=15),
    ),
}
