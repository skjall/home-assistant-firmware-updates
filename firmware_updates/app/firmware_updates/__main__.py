"""Entry point: what the container runs."""

from __future__ import annotations

import asyncio
import logging

from .config import load_options
from .service import run

_LOGGER = logging.getLogger(__name__)


def main() -> int:
    """Start the add-on and run until the Supervisor stops it."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # The page asks every few seconds; one line each would bury the log.
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    _LOGGER.info("Firmware Updates started")
    asyncio.run(run(load_options()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
