"""The entry point."""

from __future__ import annotations

import logging

import pytest

from firmware_updates import __main__ as entry
from firmware_updates.config import Options


def test_main_starts_the_service_and_says_so(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[Options] = []

    async def run(options: Options) -> None:
        started.append(options)

    monkeypatch.setattr(entry, "run", run)
    monkeypatch.setattr(entry, "load_options", Options)
    with caplog.at_level(logging.INFO):
        assert entry.main() == 0

    assert started == [Options()]
    assert "started" in caplog.text
