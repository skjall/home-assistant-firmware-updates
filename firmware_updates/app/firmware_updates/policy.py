"""The decisions: when an update may start, which one, and when to try again.

Nothing here talks to Home Assistant or the disk; every rule is a function of
what it is handed, so each can be tested on its own.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import StrEnum

from .config import InUse, Options, Protocol, Schedule
from .inventory import Target
from .store import Event, Record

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
#: How long a device's load must stay at or below the limit before it is no
#: longer in use. An appliance pauses within a run (a washing machine soaks,
#: a dryer rests between turns), and a plug may report only larger changes;
#: a restart in such a pause cuts the run.
LOAD_QUIET = timedelta(minutes=15)


class Reason(StrEnum):
    """Why a pending update starts now, or what it waits for.

    The members are in the order plan() checks them: where several hold, the
    first is the one shown, because it decides when the update can start at
    the earliest. The page groups the queue by reason in the same order.

    A new reason is a new member here, the check in plan() that yields it,
    its words under wait.<reason> in every translations/ui file, and its look
    in the page's components/look.ts (with the Reason type in api.ts). A test holds
    the words to this list.
    """

    #: Nothing holds it back: it is started on this step.
    STARTS = "starts"
    #: Its network is set to update no device at all.
    DISABLED = "disabled"
    #: Every attempt failed; it waits for newer firmware.
    GAVE_UP = "gave_up"
    #: Home Assistant cannot reach the device or its bridge right now.
    UNAVAILABLE = "unavailable"
    #: An attempt failed and the wait before the next one has not ended.
    RETRY = "retry"
    #: The schedule lets no update begin now.
    OUTSIDE_WINDOW = "outside_window"
    #: The device is being used, and the options say to wait for that.
    IN_USE = "in_use"
    #: Its network already runs as many updates as it may.
    NETWORK_BUSY = "network_busy"


@dataclass(frozen=True, slots=True)
class Load:
    """In use: the device draws more than the limit right now."""

    watts: float
    limit: float


@dataclass(frozen=True, slots=True)
class LoadUnknown:
    """In use until known: the device measures its load, but has no reading."""

    limit: float


@dataclass(frozen=True, slots=True)
class Quiet:
    """In use: the load is down, but not yet for LOAD_QUIET."""

    below_for: timedelta
    free_in: timedelta
    limit: float


@dataclass(frozen=True, slots=True)
class Active:
    """In use: one of the device's entities is in a state of use."""

    domain: str
    state: str


#: Why a device counts as in use.
Use = Load | LoadUnknown | Quiet | Active


@dataclass(frozen=True, slots=True)
class Place:
    """Network busy: how many run on the network, and where this one stands."""

    #: 1 for the update that starts when the next slot frees.
    place: int
    running: int
    limit: int


@dataclass(frozen=True, slots=True)
class Retry:
    """Next attempt: which one it is, of how many, and how the last ended."""

    attempt: int
    of: int
    last: Event | None


@dataclass(frozen=True, slots=True)
class GaveUp:
    """Given up: how many attempts failed, and how the last ended."""

    attempts: int
    last: Event | None


@dataclass(frozen=True, slots=True)
class Away:
    """Unavailable: since when Home Assistant cannot reach the device."""

    since: datetime | None


#: The facts behind a decision, with the values the page shows.
Cause = Use | Place | Retry | GaveUp | Away


@dataclass(frozen=True, slots=True)
class Decision:
    """One pending update and why it starts or waits."""

    target: Target
    reason: Reason
    #: The earliest moment it may start, where the rules can tell.
    at: datetime | None = None
    #: The concrete facts behind the reason, where there are any of its own.
    cause: Cause | None = None


def backoff(attempts: int) -> timedelta:
    """Return the wait after this many failed attempts."""
    return BACKOFF[min(max(attempts, 1), len(BACKOFF)) - 1]


def exhausted(attempts: int) -> bool:
    """Whether this many failed attempts mean no further one follows."""
    return attempts >= MAX_ATTEMPTS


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


def next_start(options: Options, after: datetime) -> datetime:
    """Return the first moment from after on at which an update may begin.

    A closed window opens next at its start time, today if that is still
    ahead, otherwise tomorrow.
    """
    if may_start(options, after):
        return after
    opening = datetime.combine(after.date(), options.window_start, after.tzinfo)
    if opening <= after:
        opening += timedelta(days=1)
    return opening


def running(target: Target, record: Record | None) -> bool:
    """Whether an update runs on the device, started by the queue or by hand.

    An update the user started by hand loads the network just the same.
    """
    return target.in_progress or (record is not None and record.running)


def queued(target: Target, record: Record | None) -> bool:
    """Whether a device has its place in the queue.

    While a device is away, Home Assistant cannot say whether its update is
    still offered; the device keeps its place, as the queue keeps its record.
    """
    return target.pending or (record is not None and not target.available)


def busy(
    targets: Iterable[Target], records: Mapping[str, Record]
) -> dict[Protocol, int]:
    """How many updates run per network: everything in progress, ours or not."""
    counts = dict.fromkeys(Protocol, 0)
    for target in targets:
        if running(target, records.get(target.entity_id)):
            counts[target.protocol] += 1
    return counts


def plan(
    targets: list[Target],
    records: Mapping[str, Record],
    options: Options,
    now: datetime,
    in_use: Callable[[str | None], Use | None],
    last_failure: Callable[[str], Event | None] = lambda entity_id: None,
) -> list[Decision]:
    """Decide for every queued update that is not running, oldest first.

    The queue starts exactly those whose reason is STARTS.

    The first rule that holds an update back is its reason, in the order of
    Reason: what lasts longest first, so the reason also tells when it may
    start. A device in use is named before a busy network: a busy network is
    the queue's ordinary state, the device's own use is what sets it apart.
    An update passing every rule starts and takes its network's free slot
    from the ones behind it; those left behind are numbered per network in
    the order they will start.
    """
    open_now = may_start(options, now)
    free = {
        protocol: options.concurrency[protocol] - count
        for protocol, count in busy(targets, records).items()
    }
    queue = sorted(
        (
            target
            for target in targets
            if queued(target, records.get(target.entity_id))
            and not running(target, records.get(target.entity_id))
        ),
        key=lambda target: (
            records[target.entity_id].first_seen
            if target.entity_id in records
            else now,
            target.entity_id,
        ),
    )
    behind = dict.fromkeys(Protocol, 0)
    decisions: list[Decision] = []
    for target in queue:
        record = records.get(target.entity_id)
        limit = options.concurrency[target.protocol]
        if limit <= 0:
            decision = Decision(target, Reason.DISABLED)
        elif record is not None and record.gave_up:
            decision = Decision(
                target,
                Reason.GAVE_UP,
                cause=GaveUp(record.attempts, last_failure(target.entity_id)),
            )
        elif not target.available:
            decision = Decision(target, Reason.UNAVAILABLE, cause=Away(target.changed))
        elif (
            record is not None
            and record.next_attempt is not None
            and record.next_attempt > now
        ):
            decision = Decision(
                target,
                Reason.RETRY,
                next_start(options, record.next_attempt),
                Retry(record.attempt, MAX_ATTEMPTS, last_failure(target.entity_id)),
            )
        elif not open_now:
            decision = Decision(target, Reason.OUTSIDE_WINDOW, next_start(options, now))
        elif options.devices_in_use is InUse.WAIT and (use := in_use(target.device_id)):
            decision = Decision(target, Reason.IN_USE, cause=use)
        elif free[target.protocol] <= 0:
            behind[target.protocol] += 1
            decision = Decision(
                target,
                Reason.NETWORK_BUSY,
                cause=Place(
                    behind[target.protocol], limit - free[target.protocol], limit
                ),
            )
        else:
            decision = Decision(target, Reason.STARTS, now)
            free[target.protocol] -= 1
        decisions.append(decision)
    return decisions
