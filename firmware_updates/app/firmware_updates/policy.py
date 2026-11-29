"""The decisions: when an update may start, which one, and when to try again.

Nothing here talks to Home Assistant or the disk; every rule is a function of
what it is handed, so each can be tested on its own.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, time, timedelta

from .config import InUse, Options, Protocol, Schedule
from .inventory import Target
from .store import Record

#: The wait after the first, second, ... failed attempt. Short at first, for
#: the network that only needed a moment; then long enough to land in the
#: next night.
BACKOFF = (
    timedelta(minutes=15),
    timedelta(hours=1),
    timedelta(hours=4),
    timedelta(hours=16),
)
#: One attempt more than there are waits; then the device waits for newer
#: firmware. A device that fails that often has a reason another try will not
#: remove.
MAX_ATTEMPTS = len(BACKOFF) + 1
#: How long an update may look away (unavailable) before it counts as
#: interrupted: a device restarts at the end of every update.
REBOOT_GRACE = timedelta(minutes=10)


def backoff(attempts: int) -> timedelta:
    """Return the wait after this many failed attempts."""
    return BACKOFF[min(max(attempts, 1), len(BACKOFF)) - 1]


def window_open(now: time, start: time, end: time) -> bool:
    """Whether now lies in the window, which may run across midnight.

    A window whose start and end are the same is the whole day: nobody sets
    an empty window to mean "never", that is what pausing the queue is for.
    """
    if start == end:
        return True
    if start < end:
        return start <= now < end
    return now >= start or now < end


def may_start(options: Options, now: datetime) -> bool:
    """Whether the schedule lets a new update begin now."""
    if options.schedule is Schedule.ALWAYS:
        return True
    return window_open(now.time(), options.window_start, options.window_end)


def due(record: Record | None, now: datetime) -> bool:
    """Whether a device's next attempt may happen now."""
    if record is None:
        return True
    if record.gave_up or record.running:
        return False
    return record.next_attempt is None or record.next_attempt <= now


def busy(
    targets: Iterable[Target], records: Mapping[str, Record]
) -> dict[Protocol, int]:
    """How many updates run per network: everything in progress, ours or not.

    An update the user started by hand loads the network just the same, so it
    counts against the limit.
    """
    running: dict[Protocol, set[str]] = {protocol: set() for protocol in Protocol}
    for target in targets:
        record = records.get(target.entity_id)
        if target.in_progress or (record is not None and record.running):
            running[target.protocol].add(target.entity_id)
    return {protocol: len(ids) for protocol, ids in running.items()}


def choose(
    targets: list[Target],
    records: Mapping[str, Record],
    options: Options,
    now: datetime,
    in_use: Callable[[str | None], bool],
) -> list[Target]:
    """Return the updates to start now, oldest first, within each limit."""
    if not may_start(options, now):
        return []
    free = {
        protocol: options.concurrency[protocol] - count
        for protocol, count in busy(targets, records).items()
    }
    waiting = sorted(
        (
            target
            for target in targets
            if target.pending
            and target.available
            and not target.in_progress
            and due(records.get(target.entity_id), now)
        ),
        key=lambda target: (
            records[target.entity_id].first_seen
            if target.entity_id in records
            else now,
            target.entity_id,
        ),
    )
    chosen: list[Target] = []
    for target in waiting:
        if free[target.protocol] <= 0:
            continue
        if options.devices_in_use is InUse.WAIT and in_use(target.device_id):
            continue
        chosen.append(target)
        free[target.protocol] -= 1
    return chosen
