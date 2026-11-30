"""What the add-on remembers across restarts: attempts, waits, and history.

Home Assistant knows whether an update is pending or running; it does not
know how often one was tried, when the next try is due, or what happened
before. That, and only that, lives here, in /data, so that an add-on or Home
Assistant restart resumes where it stopped.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

_LOGGER = logging.getLogger(__name__)

STATE_FILE = "queue.json"
#: Enough to look back over several nights of a large network.
HISTORY_LIMIT = 500


class Outcome(StrEnum):
    """How one attempt ended. The page turns each into everyday words."""

    DONE = "done"
    #: The transfer began and stopped before the new firmware was in place:
    #: a coordinator reset, a Zigbee2MQTT or Matter Server restart.
    INTERRUPTED = "interrupted"
    #: Home Assistant accepted the request, but no transfer ever began.
    DID_NOT_START = "did_not_start"
    #: Home Assistant refused to start it and said why.
    REFUSED = "refused"
    #: Every attempt failed; the device waits for the user.
    GAVE_UP = "gave_up"


#: The outcomes of an attempt that did not finish. Giving up is the queue's
#: verdict on the attempts before it, not an attempt of its own.
FAILED = frozenset({Outcome.INTERRUPTED, Outcome.DID_NOT_START, Outcome.REFUSED})


def _at(raw: str | None) -> datetime | None:
    return datetime.fromisoformat(raw) if raw else None


def iso(value: datetime | None) -> str | None:
    """Write a moment as stored and as the page receives it."""
    return value.isoformat() if value else None


@dataclass(slots=True)
class Record:
    """One device's place in the queue."""

    entity_id: str
    first_seen: datetime
    attempts: int = 0
    next_attempt: datetime | None = None
    #: Set while an attempt runs: the version the device had, and the one it
    #: is meant to end up with.
    running_since: datetime | None = None
    from_version: str | None = None
    target_version: str | None = None
    #: The last time the attempt was seen alive: started, in progress, or
    #: still being carried out by Home Assistant.
    alive_at: datetime | None = None
    progressed: bool = False
    gave_up: bool = False

    @property
    def running(self) -> bool:
        """An attempt is under way."""
        return self.running_since is not None

    @property
    def attempt(self) -> int:
        """The number of the attempt under way, or of the next one."""
        return self.attempts + 1

    def to_json(self) -> dict[str, Any]:
        """Return the record as stored."""
        return {
            "entity_id": self.entity_id,
            "first_seen": iso(self.first_seen),
            "attempts": self.attempts,
            "next_attempt": iso(self.next_attempt),
            "running_since": iso(self.running_since),
            "from_version": self.from_version,
            "target_version": self.target_version,
            "alive_at": iso(self.alive_at),
            "progressed": self.progressed,
            "gave_up": self.gave_up,
        }

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> Record:
        """Read a record as it was stored."""
        first_seen = _at(raw["first_seen"])
        assert first_seen is not None
        return cls(
            entity_id=raw["entity_id"],
            first_seen=first_seen,
            attempts=int(raw.get("attempts", 0)),
            next_attempt=_at(raw.get("next_attempt")),
            running_since=_at(raw.get("running_since")),
            from_version=raw.get("from_version"),
            target_version=raw.get("target_version"),
            alive_at=_at(raw.get("alive_at")),
            progressed=bool(raw.get("progressed", False)),
            gave_up=bool(raw.get("gave_up", False)),
        )


@dataclass(frozen=True, slots=True)
class Event:
    """One finished attempt, for the history the page shows."""

    entity_id: str
    name: str
    outcome: Outcome
    at: datetime
    installed: str | None
    target: str | None
    attempt: int
    #: What Home Assistant or the bridge said about a failure, as it said it.
    detail: str | None = None

    def to_json(self) -> dict[str, Any]:
        """Return the event as stored."""
        raw = asdict(self)
        raw["outcome"] = str(self.outcome)
        raw["at"] = self.at.isoformat()
        return raw

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> Event:
        """Read an event as it was stored."""
        at = _at(raw["at"])
        assert at is not None
        return cls(
            entity_id=raw["entity_id"],
            name=raw["name"],
            outcome=Outcome(raw["outcome"]),
            at=at,
            installed=raw.get("installed"),
            target=raw.get("target"),
            attempt=int(raw.get("attempt", 0)),
            detail=raw.get("detail"),
        )


@dataclass(slots=True)
class Store:
    """The queue's memory, written to disk after every change."""

    path: Path
    records: dict[str, Record] = field(default_factory=dict)
    history: list[Event] = field(default_factory=list)

    @classmethod
    def load(cls, data_dir: Path) -> Store:
        """Read what was stored, or start empty when nothing readable is there.

        A file that cannot be read is set aside rather than overwritten, so a
        bug here never destroys the history it could not parse.
        """
        path = data_dir / STATE_FILE
        store = cls(path=path)
        if not path.exists():
            return store
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            store.records = {
                record["entity_id"]: Record.from_json(record)
                for record in raw.get("records", [])
            }
            store.history = [Event.from_json(event) for event in raw.get("history", [])]
        except ValueError, KeyError, TypeError:
            broken = path.with_suffix(".unreadable.json")
            _LOGGER.exception("%s is unreadable; kept as %s", path, broken)
            path.replace(broken)
            return cls(path=path)
        return store

    def add(self, event: Event) -> None:
        """Remember one finished attempt, newest last."""
        self.history.append(event)
        del self.history[:-HISTORY_LIMIT]

    def last_failure(self, entity_id: str) -> Event | None:
        """Return the device's most recent attempt that did not finish."""
        for event in reversed(self.history):
            if event.entity_id == entity_id and event.outcome in FAILED:
                return event
        return None

    def save(self) -> None:
        """Write everything, replacing the old file only once the new one is whole."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_suffix(".partial")
        partial.write_text(
            json.dumps(
                {
                    "records": [record.to_json() for record in self.records.values()],
                    "history": [event.to_json() for event in self.history],
                },
                indent=1,
            ),
            encoding="utf-8",
        )
        os.replace(partial, self.path)
