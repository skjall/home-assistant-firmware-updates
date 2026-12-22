"""HTTP server behind Home Assistant's ingress.

Only the Supervisor's ingress proxy may talk to the add-on: the page shows the
names of the devices in the home, and ingress is where Home Assistant checks
that the viewer is logged in. Requests from anywhere else are refused.

The page only shows; nothing here changes the queue. Every decision it shows
comes from the engine, the policy and the store, so the page and the queue
cannot disagree about why a device waits.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
from collections.abc import Awaitable, Callable
from datetime import time, timedelta
from pathlib import Path
from typing import Any

from aiohttp import web

from .. import policy
from ..config import Options, Protocol
from ..engine import Engine
from ..inventory import Target
from ..store import Event, Record, iso
from .login import Login, Unreachable

_LOGGER = logging.getLogger(__name__)

#: The Supervisor's ingress proxy connects from this network.
INGRESS_NETWORK = ipaddress.ip_network("172.30.32.0/23")

#: Said to a browser that opened the page past Home Assistant.
OPEN_FROM_HOME_ASSISTANT = "Open Firmware Updates from Home Assistant."

STATIC = Path(__file__).parent / "static"
TRANSLATIONS = Path(__file__).resolve().parents[3] / "translations" / "ui"

#: Enough for the last few nights; the store keeps more for a longer look back.
HISTORY_SHOWN = 100

ENGINE: web.AppKey[Engine] = web.AppKey("engine", Engine)
TRUST_ALL: web.AppKey[bool] = web.AppKey("trust_all", bool)
LOGIN: web.AppKey[Login] = web.AppKey("login")
TRANSLATION_DIR: web.AppKey[Path] = web.AppKey("translations", Path)
BUILD: web.AppKey[str | None] = web.AppKey("build")

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


@web.middleware
async def ingress_only(request: web.Request, handler: Handler) -> web.StreamResponse:
    """Refuse every request that does not come through ingress."""
    if not request.app[TRUST_ALL]:
        try:
            allowed = ipaddress.ip_address(request.remote or "") in INGRESS_NETWORK
        except ValueError:
            allowed = False
        if not allowed:
            raise web.HTTPForbidden(text=OPEN_FROM_HOME_ASSISTANT)
    return await handler(request)


#: What the page may load before the viewer is known: itself and its words.
#: Everything else, the queue with the names of the devices in the home first,
#: needs a sign-in; a route added later is closed until it is named here.
PUBLIC = frozenset({"/", "/static", "/api/languages", "/api/i18n/{language}"})


def _public(request: web.Request) -> bool:
    resource = request.match_info.route.resource
    # No resource: nothing matched, and the handler answers 404 for it.
    return resource is None or resource.canonical in PUBLIC


@web.middleware
async def signed_in(request: web.Request, handler: Handler) -> web.StreamResponse:
    """Answer an administrator of Home Assistant; the page sends their token."""
    if request.app[TRUST_ALL] or _public(request):
        return await handler(request)
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise web.HTTPUnauthorized(
            text=OPEN_FROM_HOME_ASSISTANT, headers={"WWW-Authenticate": "Bearer"}
        )
    try:
        allowed = await request.app[LOGIN].admin(token)
    except Unreachable as err:
        _LOGGER.warning("Could not ask Home Assistant who is signed in: %s", err)
        raise web.HTTPServiceUnavailable(
            text="Home Assistant is not reachable."
        ) from err
    if not allowed:
        raise web.HTTPForbidden(text=OPEN_FROM_HOME_ASSISTANT)
    return await handler(request)


@web.middleware
async def revalidate(request: web.Request, handler: Handler) -> web.StreamResponse:
    """Make browsers ask again before reusing the page or its files.

    The companion apps keep cached files across updates of the add-on
    otherwise and go on showing the old page. The files are small and the
    answer to a repeated question is a cheap "not modified".
    """
    response = await handler(request)
    if not request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def _hhmm(value: time) -> str:
    return value.strftime("%H:%M")


def _device(target: Target) -> dict[str, Any]:
    return {
        "entity_id": target.entity_id,
        "device_id": target.device_id,
        "name": target.name,
        "protocol": str(target.protocol),
    }


def schedule(options: Options) -> dict[str, Any]:
    """When updates may start."""
    return {
        "mode": str(options.schedule),
        "start": _hhmm(options.window_start),
        "end": _hhmm(options.window_end),
    }


def running(target: Target, record: Record | None) -> dict[str, Any]:
    """One update in progress, the queue's or one started by hand."""
    if record is None or not record.running:
        return {
            **_device(target),
            "installed": target.installed,
            "latest": target.latest,
            "progress": target.progress,
            "since": None,
            "by_hand": True,
        }
    # The versions the attempt began with: an entity may already report the
    # new version as installed while the device restarts.
    return {
        **_device(target),
        "installed": record.from_version,
        "latest": record.target_version,
        "progress": target.progress,
        "since": iso(record.running_since),
        "by_hand": False,
    }


def _seconds(value: timedelta) -> int:
    return int(value.total_seconds())


def failure(event: Event | None) -> dict[str, Any] | None:
    """How an attempt ended, when, and what was said about it."""
    if event is None:
        return None
    return {"outcome": str(event.outcome), "at": iso(event.at), "detail": event.detail}


def cause(value: policy.Cause | None) -> dict[str, Any] | None:
    """Return the facts behind a decision, as values for the page to word."""
    match value:
        case policy.Load(watts, limit):
            return {"kind": "load", "watts": watts, "limit": limit}
        case policy.LoadUnknown(limit):
            return {"kind": "load_unknown", "limit": limit}
        case policy.Quiet(below_for, free_in, limit):
            return {
                "kind": "quiet",
                "below_for_s": _seconds(below_for),
                "free_in_s": _seconds(free_in),
                "limit": limit,
            }
        case policy.Active(domain, state):
            return {"kind": "state", "domain": domain, "state": state}
        case policy.Place(place, running, limit):
            return {"kind": "place", "place": place, "running": running, "limit": limit}
        case policy.Retry(attempt, of, last):
            return {
                "kind": "retry",
                "attempt": attempt,
                "of": of,
                "last": failure(last),
            }
        case policy.GaveUp(attempts, last):
            return {"kind": "gave_up", "attempts": attempts, "last": failure(last)}
        case policy.Away(since):
            return {"kind": "away", "since": iso(since)}
    return None


def waiting(decision: policy.Decision) -> dict[str, Any]:
    """One pending update, what it waits for, and the facts behind that."""
    target = decision.target
    return {
        **_device(target),
        "installed": target.installed,
        "latest": target.latest,
        "reason": str(decision.reason),
        "at": iso(decision.at),
        "cause": cause(decision.cause),
    }


def _weight(key: tuple[policy.Reason, Protocol | None]) -> tuple[int, int]:
    """Order groups as plan() weighs their reasons, then by network."""
    reason, network = key
    return (
        list(policy.Reason).index(reason),
        list(Protocol).index(network) if network else -1,
    )


#: Reasons that hold for a whole network, so the queue shows one group each.
PER_NETWORK = (policy.Reason.DISABLED, policy.Reason.NETWORK_BUSY)


def _busy(members: list[policy.Decision]) -> dict[str, int] | None:
    """How many run on a busy network, of how many it may; the same for all."""
    place = members[0].cause
    if not isinstance(place, policy.Place):
        return None
    return {"running": place.running, "limit": place.limit}


def groups(decisions: list[policy.Decision]) -> list[dict[str, Any]]:
    """Group the queue by reason, in the order plan() weighs them, oldest first.

    What a whole group shares is said once at its head: the reason, and the
    time when every update in it may start at the same moment, as all do when
    the window is closed. A time that differs per device stays with the device.

    A network set to no updates, and a network that is busy, is a group of
    its own: the limit is set per network, and a slot frees per network.
    """
    by_key: dict[tuple[policy.Reason, Protocol | None], list[policy.Decision]] = {}
    for decision in decisions:
        network = decision.target.protocol if decision.reason in PER_NETWORK else None
        by_key.setdefault((decision.reason, network), []).append(decision)
    shown: list[dict[str, Any]] = []
    for key in sorted(by_key, key=_weight):
        members = by_key[key]
        times = {decision.at for decision in members}
        shown.append(
            {
                "reason": str(key[0]),
                "network": str(key[1]) if key[1] else None,
                "at": iso(times.pop()) if len(times) == 1 else None,
                "busy": _busy(members),
                "devices": [waiting(decision) for decision in members],
            }
        )
    return shown


def happened(event: Event, target: Target | None) -> dict[str, Any]:
    """One finished attempt; named as the device is called today, if it still is."""
    return {
        "entity_id": event.entity_id,
        "device_id": target.device_id if target else None,
        "name": target.name if target else event.name,
        "outcome": str(event.outcome),
        "at": event.at.isoformat(),
        "installed": event.installed,
        "target": event.target,
        "detail": event.detail,
    }


def queue_view(engine: Engine) -> dict[str, Any]:
    """Everything the page shows, in one answer."""
    now = engine.now()
    targets = engine.targets_by_id()
    records = engine.store.records
    return {
        "now": now.isoformat(),
        "connected": engine.connected,
        "schedule": schedule(engine.options),
        "running": [
            running(target, records.get(entity_id))
            for entity_id, target in targets.items()
            if policy.running(target, records.get(entity_id))
        ],
        "waiting": groups(engine.plan(now)),
        "history": [
            happened(event, targets.get(event.entity_id))
            for event in reversed(engine.store.history[-HISTORY_SHOWN:])
        ],
    }


async def index(request: web.Request) -> web.StreamResponse:
    """Serve the single page; its assets are relative to the ingress path."""
    return web.FileResponse(STATIC / "index.html")


async def queue(request: web.Request) -> web.Response:
    """Return what runs, what waits and why, and what happened."""
    return web.json_response(
        {**queue_view(request.app[ENGINE]), "build": request.app[BUILD]}
    )


async def languages(request: web.Request) -> web.Response:
    """Return the languages the page is translated into."""
    directory = request.app[TRANSLATION_DIR]
    return web.json_response(sorted(p.stem for p in directory.glob("*.json")))


async def translation(request: web.Request) -> web.StreamResponse:
    """Return the words of the page in one language."""
    language = request.match_info["language"]
    if not language.isalpha() or len(language) > 5:
        raise web.HTTPNotFound()
    path = request.app[TRANSLATION_DIR] / f"{language}.json"
    if not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


def page_version(static: Path = STATIC) -> str | None:
    """Return the version the page's bundle is named with, as the build names it.

    A page left open across an update compares it with its own and reloads.
    """
    bundle = static / "app.js"
    if not bundle.is_file():
        return None
    return hashlib.sha256(bundle.read_bytes()).hexdigest()[:12]


def create_app(
    engine: Engine,
    *,
    trust_all: bool = False,
    login: Login | None = None,
    translations: Path = TRANSLATIONS,
) -> web.Application:
    """Build the web application.

    Behind ingress only the Supervisor's proxy is answered. ``login`` replaces
    that with Home Assistant's own sign-in, for the add-on run without a
    Supervisor; ``trust_all`` lifts either check.
    """
    guard = ingress_only if login is None else signed_in
    app = web.Application(middlewares=[guard, revalidate])
    app[ENGINE] = engine
    app[TRUST_ALL] = trust_all
    if login is not None:
        app[LOGIN] = login
    app[TRANSLATION_DIR] = translations
    app[BUILD] = page_version(STATIC)
    app.router.add_get("/", index)
    app.router.add_get("/api/queue", queue)
    app.router.add_get("/api/languages", languages)
    app.router.add_get("/api/i18n/{language}", translation)
    if STATIC.is_dir():
        app.router.add_static("/static", STATIC)
    return app
