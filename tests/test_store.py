"""What survives a restart, and what happens when it cannot be read."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from firmware_updates.store import HISTORY_LIMIT, Event, Outcome, Record, Store

AT = datetime(2026, 1, 15, 2, 0, tzinfo=UTC)


def test_records_and_history_survive_a_restart(tmp_path: Path) -> None:
    store = Store.load(tmp_path)
    store.records["update.hall_light"] = Record(
        "update.hall_light",
        AT,
        attempts=2,
        next_attempt=AT,
        running_since=AT,
        from_version="1.0",
        target_version="1.1",
        alive_at=AT,
        progressed=True,
    )
    store.add(
        Event(
            "update.hall_light",
            "Hall Light",
            Outcome.REFUSED,
            AT,
            "1.0",
            "1.1",
            1,
            "busy",
            retried=True,
        )
    )
    store.save()

    again = Store.load(tmp_path)

    assert again.records == store.records
    assert again.history == store.history


def test_the_history_keeps_only_the_newest(tmp_path: Path) -> None:
    store = Store.load(tmp_path)
    for attempt in range(HISTORY_LIMIT + 3):
        store.add(Event("update.a", "A", Outcome.DONE, AT, None, None, attempt))

    assert len(store.history) == HISTORY_LIMIT
    assert store.history[-1].attempt == HISTORY_LIMIT + 2


def test_an_unreadable_file_is_kept_aside_not_overwritten(tmp_path: Path) -> None:
    (tmp_path / "queue.json").write_text("{not json")

    store = Store.load(tmp_path)

    assert store.records == {}
    assert (tmp_path / "queue.unreadable.json").read_text() == "{not json"
    assert not (tmp_path / "queue.json").exists()
