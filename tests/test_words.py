"""Every state the add-on reports has its words on the page, in every language.

The page turns a reason or an outcome into words by its key alone; one the
translations lack would show as a bare key.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from firmware_updates.inventory import IN_USE
from firmware_updates.policy import Reason
from firmware_updates.store import Outcome

UI = Path(__file__).resolve().parents[1] / "firmware_updates" / "translations" / "ui"


@pytest.mark.parametrize("path", sorted(UI.glob("*.json")), ids=lambda p: p.stem)
def test_every_reason_and_outcome_has_its_words(path: Path) -> None:
    words = json.loads(path.read_text("utf-8"))

    for prefix, keys in (("wait", Reason), ("outcome", Outcome)):
        for key in keys:
            entry = words[prefix][str(key)]
            assert entry["status"], f"{path.name}: {prefix}.{key}.status"


@pytest.mark.parametrize("path", sorted(UI.glob("*.json")), ids=lambda p: p.stem)
def test_every_state_of_use_and_every_failure_has_its_words(path: Path) -> None:
    """The page words a cause by the state or outcome the add-on sends."""
    cause = json.loads(path.read_text("utf-8"))["cause"]

    for domain, states in IN_USE.items():
        for state in states:
            assert cause["state"][domain][state], f"{path.name}: {domain}.{state}"
    for outcome in set(Outcome) - {Outcome.DONE, Outcome.GAVE_UP}:
        assert cause["outcome"][str(outcome)], f"{path.name}: {outcome}"
