"""The queue: follows every pending update and starts the next when allowed.

Each step compares what Home Assistant reports with what the store remembers,
settles the attempts that ended, and starts what the policy chooses. Steps
run on every relevant state change and on a timer, so a missed event only
delays a decision, never loses it.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import datetime
from typing import Any, Protocol

from . import policy
from .config import Options
from .homeassistant import ConnectionLost, Refused
from .inventory import Inventory, Target
from .protocols import NETWORKS
from .store import Event, Outcome, Record, Store

_LOGGER = logging.getLogger(__name__)


class Actions(Protocol):
    """The two things the queue does to Home Assistant."""

    async def install(self, entity_id: str) -> None:
        """Start an update; for Matter, return when it has ended."""

    async def interview(self, device_id: str) -> None:
        """Have a device read again, for a network that knows "not ready"."""


class Engine:
    """Decides and acts; Home Assistant is attached once it is reachable."""

    def __init__(
        self,
        options: Options,
        store: Store,
        clock: Callable[[], datetime],
        started: datetime | None = None,
    ) -> None:
        """Resume what the store remembers.

        An attempt that was running when the add-on stopped is followed on
        from now: the grace periods start again, so a restart alone never
        counts against a device. started is when the add-on began to watch
        loads, the clock's present unless given.
        """
        self.options = options
        self.store = store
        self.inventory = Inventory()
        self._actions: Actions | None = None
        self._clock = clock
        self._calls: dict[str, asyncio.Task[None]] = {}
        #: When each device last drew more than the in-use load.
        self._loaded_at: dict[str, datetime] = {}
        self._started = started or clock()
        self.wake = asyncio.Event()
        #: Whether the inventory is Home Assistant's current view; before the
        #: first read, or once the connection is lost, it says nothing.
        self.connected = False
        now = clock()
        for record in store.records.values():
            if record.running:
                record.alive_at = now

    def attach(self, actions: Actions) -> None:
        """Act through this connection from now on; calls on the last one are lost."""
        self._actions = actions

    def now(self) -> datetime:
        """Return the time the queue decides by."""
        return self._clock()

    def plan(self, now: datetime) -> list[policy.Decision]:
        """Return what each queued update does now: start, or wait and why.

        step() starts what this says starts, and the page shows the rest, so
        the two cannot tell different stories.
        """
        return policy.plan(
            self.inventory.targets(),
            self.store.records,
            self.options,
            now,
            lambda device_id: self._in_use(device_id, now),
            self.store.last_failure,
        )

    def _in_use(self, device_id: str | None, now: datetime) -> policy.Use | None:
        """Return why restarting the device now would interrupt its use, if it would.

        A device that measures its load is free only once the load stayed at
        or below the limit for a while; until a reading is seen above it,
        the add-on's start counts as the last time it was. A load that is not
        known counts as above the limit: a plug that has just come back says
        its update is pending before it says what it draws.
        """
        load = self.inventory.load(device_id)
        if (
            load is None
            and device_id is not None
            and self.inventory.measures_load(device_id)
        ):
            self._loaded_at[device_id] = now
            return policy.LoadUnknown(self.options.in_use_load)
        if load is None or device_id is None:
            active = self.inventory.active(device_id, switches=True)
            return policy.Active(*active) if active else None
        limit = self.options.in_use_load
        if load > limit:
            self._loaded_at[device_id] = now
            return policy.Load(load, limit)
        active = self.inventory.active(device_id, switches=False)
        if active:
            return policy.Active(*active)
        below_for = now - self._loaded_at.get(device_id, self._started)
        if below_for < policy.LOAD_QUIET:
            return policy.Quiet(below_for, policy.LOAD_QUIET - below_for, limit)
        return None

    def use_options(self, options: Options) -> None:
        """Decide by these options from the next step on."""
        if options == self.options:
            return
        _LOGGER.info(
            "Options changed: schedule %s, window %s to %s",
            options.schedule,
            options.window_start.strftime("%H:%M"),
            options.window_end.strftime("%H:%M"),
        )
        self.options = options
        self.wake.set()

    def on_registry_changed(self, data: dict[str, Any]) -> None:
        """Keep a device's place when its update entity is renamed.

        Renaming changes the entity id, not the device: its attempts, waits
        and a running update stay with it, so it is neither started a second
        time nor given a fresh set of attempts.
        """
        old, new = data.get("old_entity_id"), data.get("entity_id")
        if data.get("action") != "update" or old not in self.store.records or not new:
            return
        record = self.store.records.pop(old)
        record.entity_id = new
        self.store.records[new] = record
        if old in self._calls:
            self._calls[new] = self._calls.pop(old)
        self.store.save()

    def on_state_changed(self, event: dict[str, Any]) -> None:
        """Take a state_changed event and wake the queue if it matters."""
        data = event.get("data") or {}
        entity_id = str(data.get("entity_id"))
        self.inventory.set_state(entity_id, data.get("new_state"))
        if entity_id.startswith("update.") or self.inventory.bears_on_use(entity_id):
            self.wake.set()

    def report_failure(self, entity_id: str, detail: str) -> None:
        """Settle the running update a bridge says has failed.

        The bridge answers only after Home Assistant accepted the request, so
        without progress the transfer never began.
        """
        target = self.targets_by_id().get(entity_id)
        if target is not None:
            self._settle_failed(target, Outcome.DID_NOT_START, detail)

    def report_interrupted(self, entity_ids: Iterable[str], detail: str) -> None:
        """End the running updates of these entities: their bridge went away."""
        targets = self.targets_by_id()
        for entity_id in entity_ids:
            if entity_id in targets:
                self._settle_failed(targets[entity_id], Outcome.INTERRUPTED, detail)

    def _settle_failed(self, target: Target, unstarted: Outcome, detail: str) -> None:
        """Count a running attempt as failed; unstarted if it never progressed."""
        record = self.store.records.get(target.entity_id)
        if record is None or not record.running:
            return
        outcome = Outcome.INTERRUPTED if record.progressed else unstarted
        self._fail(record, target, outcome, detail, self._clock())
        self.store.save()
        self.wake.set()

    def targets_by_id(self) -> dict[str, Target]:
        """Every update entity the queue follows, by entity id."""
        return {target.entity_id: target for target in self.inventory.targets()}

    async def step(self) -> None:
        """Settle what ended, then start what may start."""
        now = self._clock()
        changed = False
        targets = self.targets_by_id()

        for record in list(self.store.records.values()):
            changed |= self._follow(record, targets.get(record.entity_id), now)

        for target in targets.values():
            if target.pending and target.entity_id not in self.store.records:
                self.store.records[target.entity_id] = Record(target.entity_id, now)
                changed = True

        for decision in self.plan(now):
            if decision.reason is policy.Reason.STARTS:
                self._start(decision.target, now)
                changed = True

        if changed:
            self.store.save()

    def _follow(self, record: Record, target: Target | None, now: datetime) -> bool:
        """Settle one record against what Home Assistant reports; True if changed."""
        if target is None:
            # The device is gone from Home Assistant's registry, and its turn
            # with it.
            del self.store.records[record.entity_id]
            return True
        if not record.running:
            if not target.available:
                # A restart of Home Assistant or of the bridge: nothing is
                # known, so the attempts and the waits stay as they are.
                return False
            new_firmware = record.gave_up and target.latest != record.target_version
            if not target.pending or new_firmware:
                # Installed by hand, skipped, or a newer firmware that deserves
                # a fresh set of attempts.
                del self.store.records[record.entity_id]
                return True
            return False

        if target.available and target.installed == record.target_version:
            self._event(record, target, Outcome.DONE, now, record.attempt)
            del self.store.records[record.entity_id]
            return True
        if target.in_progress:
            record.alive_at = now
            record.progressed = True
            return False
        call = self._calls.get(record.entity_id)
        if call is not None and not call.done():
            # Home Assistant is still carrying out the request.
            record.alive_at = now
            return False

        assert record.alive_at is not None
        quiet = now - record.alive_at
        if not target.available:
            # Every update ends with a restart; only a long absence is a failure.
            if quiet > policy.REBOOT_GRACE:
                self._fail(record, target, Outcome.INTERRUPTED, None, now)
                return True
            return False
        if record.progressed:
            if quiet > NETWORKS[target.protocol].stall_grace:
                self._fail(record, target, Outcome.INTERRUPTED, None, now)
                return True
            return False
        if quiet > NETWORKS[target.protocol].start_grace:
            self._fail(record, target, Outcome.DID_NOT_START, None, now)
            return True
        return False

    def _start(self, target: Target, now: datetime) -> None:
        record = self.store.records[target.entity_id]
        record.running_since = now
        record.alive_at = now
        record.from_version = target.installed
        record.target_version = target.latest
        record.progressed = False
        _LOGGER.info(
            "Updating %s from %s to %s", target.name, target.installed, target.latest
        )
        self._calls[target.entity_id] = asyncio.create_task(self._install(target))

    def _renamed(self, target: Target) -> Target:
        """Return the target under the entity id its running call is kept by now.

        The entity may be renamed while Home Assistant carries out the call.
        """
        task = asyncio.current_task()
        current = next(
            (k for k, v in self._calls.items() if v is task), target.entity_id
        )
        return replace(target, entity_id=current)

    async def _install(self, target: Target) -> None:
        """Make the call, and settle the attempt if Home Assistant refuses it."""
        actions = self._actions
        assert actions is not None, "attach() before the first step"
        not_ready = NETWORKS[target.protocol].not_ready
        try:
            try:
                await actions.install(target.entity_id)
            except Refused as err:
                if not (
                    target.device_id and not_ready and not_ready in str(err).lower()
                ):
                    raise
                _LOGGER.info("%s is not ready; reading it again", target.name)
                await actions.interview(target.device_id)
                await actions.install(target.entity_id)
        except Refused as err:
            self._settle_failed(self._renamed(target), Outcome.REFUSED, str(err))
        except ConnectionLost:
            # The answer is lost, not the update: the state decides from here.
            pass
        finally:
            target = self._renamed(target)
            self._calls.pop(target.entity_id, None)
            record = self.store.records.get(target.entity_id)
            if record is not None and record.running:
                record.alive_at = self._clock()
            self.wake.set()

    def _fail(
        self,
        record: Record,
        target: Target,
        outcome: Outcome,
        detail: str | None,
        now: datetime,
    ) -> None:
        record.attempts += 1
        record.running_since = None
        record.progressed = False
        exhausted = policy.exhausted(record.attempts)
        if not exhausted:
            record.next_attempt = now + policy.backoff(record.attempts)
        self._event(record, target, outcome, now, record.attempts, detail)
        if exhausted:
            record.gave_up = True
            self._event(record, target, Outcome.GAVE_UP, now, record.attempts)
        _LOGGER.warning(
            "Update of %s did not finish (%s, attempt %d)%s",
            target.name,
            outcome,
            record.attempts,
            f": {detail}" if detail else "",
        )

    def _event(
        self,
        record: Record,
        target: Target,
        outcome: Outcome,
        now: datetime,
        attempt: int,
        detail: str | None = None,
    ) -> None:
        self.store.add(
            Event(
                entity_id=record.entity_id,
                name=target.name,
                outcome=outcome,
                at=now,
                installed=record.from_version,
                target=record.target_version,
                attempt=attempt,
                detail=detail,
            )
        )
        if outcome is Outcome.DONE:
            _LOGGER.info("Updated %s to %s", target.name, record.target_version)
