"""The rules on their own."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta

import pytest

from firmware_updates import policy
from firmware_updates.config import Options, Schedule


@pytest.mark.parametrize(
    ("now", "start", "end", "open_"),
    [
        (time(1), time(1), time(6), True),
        (time(6), time(1), time(6), False),
        (time(0, 59), time(1), time(6), False),
        (time(23), time(22), time(2), True),
        (time(1), time(22), time(2), True),
        (time(12), time(22), time(2), False),
        (time(12), time(3), time(3), True),
    ],
)
def test_the_window(now: time, start: time, end: time, open_: bool) -> None:
    assert policy.window_open(now, start, end) is open_


def test_the_waits_grow_and_then_stay_at_a_day() -> None:
    waits = [policy.backoff(attempt) for attempt in range(1, 8)]

    assert waits[0] == timedelta(minutes=15)
    assert waits == sorted(waits)
    assert waits[-1] == policy.BACKOFF[-1]
    assert len(policy.BACKOFF) + 1 == policy.MAX_ATTEMPTS


@pytest.mark.parametrize(
    ("now", "opening"),
    [
        # Inside the window: now.
        (datetime(2026, 1, 15, 2, tzinfo=UTC), datetime(2026, 1, 15, 2, tzinfo=UTC)),
        # Before it opens today.
        (
            datetime(2026, 1, 15, 0, 30, tzinfo=UTC),
            datetime(2026, 1, 15, 1, tzinfo=UTC),
        ),
        # After it closed: tomorrow.
        (datetime(2026, 1, 15, 12, tzinfo=UTC), datetime(2026, 1, 16, 1, tzinfo=UTC)),
    ],
)
def test_the_next_start(now: datetime, opening: datetime) -> None:
    assert policy.next_start(Options(), now) == opening


def test_always_starts_now() -> None:
    now = datetime(2026, 1, 15, 12, tzinfo=UTC)
    assert policy.next_start(Options(schedule=Schedule.ALWAYS), now) == now


def test_attempts_run_out_at_the_limit() -> None:
    assert not policy.exhausted(policy.MAX_ATTEMPTS - 1)
    assert policy.exhausted(policy.MAX_ATTEMPTS)
