"""Who may see the queue when no ingress stands in front of the page.

Behind ingress Home Assistant has signed the viewer in before a request
arrives. Run without a Supervisor, the add-on serves the page on a port of its
own; Home Assistant shows it in the sidebar through the panel, which hands the
page the viewer's access token. The page sends that token with every question,
and only an administrator's token opens the queue: the same people an add-on's
ingress panel is shown to.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Callable
from typing import Protocol

import aiohttp

from ..homeassistant import ConnectionLost, Refused, connect

#: How long an answer about a token holds. Home Assistant's access tokens live
#: for half an hour; asking again every minute keeps a revoked one from
#: working for long without asking on every poll of the page.
REMEMBER = 60.0

#: How long Home Assistant may take to say who a token belongs to.
TIMEOUT = 10.0


class Unreachable(Exception):
    """Home Assistant could not be asked who the token belongs to."""


class Login(Protocol):
    """Tells an administrator's token from any other."""

    async def admin(self, token: str) -> bool:
        """Return True for a valid token of an administrator."""


class HomeAssistantLogin:
    """Asks Home Assistant who a token belongs to, and remembers the answer briefly."""

    def __init__(
        self, websocket_url: str, clock: Callable[[], float] = time.monotonic
    ) -> None:
        """Ask the Home Assistant behind ``websocket_url``, timed by ``clock``."""
        self._url = websocket_url
        self._clock = clock
        # Hashes, not the tokens themselves: nothing here is a credential.
        self._known: dict[str, tuple[float, bool]] = {}

    async def admin(self, token: str) -> bool:
        """Return True for a valid token of an administrator; raise Unreachable."""
        key = hashlib.sha256(token.encode()).hexdigest()
        now = self._clock()
        known = self._known.get(key)
        if known is not None and known[0] > now:
            return known[1]
        allowed = await self._ask(token)
        self._known = {k: v for k, v in self._known.items() if v[0] > now}
        self._known[key] = (now + REMEMBER, allowed)
        return allowed

    async def _ask(self, token: str) -> bool:
        try:
            async with (
                asyncio.timeout(TIMEOUT),
                aiohttp.ClientSession() as session,
                connect(session, self._url, token) as api,
            ):
                user = await api.call({"type": "auth/current_user"})
        except Refused:
            # An expired, revoked or made-up token.
            return False
        except (aiohttp.ClientError, ConnectionLost, OSError, TimeoutError) as err:
            raise Unreachable(str(err) or type(err).__name__) from err
        return bool(isinstance(user, dict) and user.get("is_admin"))
