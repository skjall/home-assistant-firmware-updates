"""What Zigbee2MQTT says about an update before its entity can.

Zigbee2MQTT answers an update request only once the transfer has ended. A
failure frees the network for the next device at once, instead of after the
start grace, and carries Zigbee2MQTT's own reason. Its bridge going offline
ends every transfer it was carrying: that is the restart which aborts them.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from .config import Protocol
from .engine import Engine

_LOGGER = logging.getLogger(__name__)

RESPONSE = "/bridge/response/device/ota_update/update"
STATE = "/bridge/state"
INFO = "/bridge/info"

#: Zigbee2MQTT's base topic is configurable ("zigbee2mqtt" by default) and
#: may have more than one level; an MQTT wildcard cannot stand for both.
TOPICS = tuple(
    f"{base}{suffix}" for base in ("+", "+/+") for suffix in (RESPONSE, STATE, INFO)
)

#: An error answer carries no device id, only the device's name in the text:
#: "OTA update of 'Living Room Plug' failed (...)".
FAILED = re.compile(r"of '(?P<name>.+?)' failed")


def _json(payload: str) -> Any:
    try:
        return json.loads(payload)
    except ValueError:
        return payload


class Zigbee2Mqtt:
    """Reads every Zigbee2MQTT instance's bridge topics for the queue."""

    def __init__(self, engine: Engine) -> None:
        """Hand what the bridges say to engine."""
        self.engine = engine
        #: Each base topic's coordinator, which is how Home Assistant knows
        #: the bridge device its Zigbee devices are connected via.
        self.coordinators: dict[str, str] = {}

    def handle(self, message: dict[str, Any]) -> None:
        """Take one MQTT message from a bridge topic."""
        topic = str(message.get("topic", ""))
        body = _json(str(message.get("payload", "")))
        if topic.endswith(INFO) and isinstance(body, dict):
            ieee = (body.get("coordinator") or {}).get("ieee_address")
            if ieee:
                self.coordinators[topic.removesuffix(INFO)] = str(ieee)
        elif topic.endswith(STATE):
            # A retained state is old news, possibly from an instance nobody
            # runs any more; only a change while we listen ends anything.
            if not message.get("retain"):
                self._state(topic.removesuffix(STATE), body)
        elif topic.endswith(RESPONSE):
            self._response(body)

    def _state(self, base: str, body: Any) -> None:
        # Older releases publish the bare word, newer ones a JSON object.
        state = body.get("state") if isinstance(body, dict) else body
        if state != "offline":
            return
        ieee = self.coordinators.get(base)
        if ieee is None:
            _LOGGER.info("%s went offline, but its devices are not known", base)
            return
        entities = self.engine.inventory.update_entities_behind(
            f"zigbee2mqtt_bridge_{ieee}"
        )
        self.engine.report_interrupted(entities, f"{base} went offline")

    def _response(self, body: Any) -> None:
        if not isinstance(body, dict) or body.get("status") != "error":
            return
        error = str(body.get("error", ""))
        match = FAILED.search(error)
        if match is None:
            return
        inventory = self.engine.inventory
        entity_id = inventory.update_entity_named(Protocol.ZIGBEE, match["name"])
        if entity_id is not None:
            self.engine.report_failure(entity_id, error)
