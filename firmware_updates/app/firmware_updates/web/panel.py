"""The sidebar entry for the add-on run without a Supervisor.

Home Assistant loads the panel module from its own www directory, so it is
reached on whatever address the viewer opened Home Assistant with. The module
frames the page on this add-on's port; the port is written into it here, from
the one setting the server itself listens on.
"""

from __future__ import annotations

from pathlib import Path

from . import app

#: The placeholder the built panel carries where the port belongs.
PORT_MARK = "__FIRMWARE_UPDATES_PORT__"
FILE = "panel.js"


def write_panel(directory: Path, port: int) -> Path:
    """Write the panel module for ``port`` into ``directory``; return its path."""
    source = (app.STATIC / FILE).read_text(encoding="utf-8")
    if PORT_MARK not in source:
        raise RuntimeError(f"{FILE} carries no {PORT_MARK}: not the built panel")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / FILE
    # Home Assistant may serve the file while it is written: replace it whole.
    partial = target.with_suffix(".tmp")
    partial.write_text(source.replace(PORT_MARK, str(port)), encoding="utf-8")
    partial.replace(target)
    return target
