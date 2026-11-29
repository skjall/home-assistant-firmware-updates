"""The rules on their own."""

from __future__ import annotations

from datetime import time, timedelta

import pytest

from firmware_updates import policy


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
