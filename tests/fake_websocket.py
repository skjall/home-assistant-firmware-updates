"""Home Assistant's websocket API, as far as the add-on uses it."""

from __future__ import annotations

from typing import Any

from aiohttp import WSMsgType, web

TOKEN = "invented-token"


class FakeCore:
    """Answers the commands the add-on sends, and notes every one."""

    def __init__(self, home: Any) -> None:
        self.home = home
        self.received: list[dict[str, Any]] = []
        #: Close the connection once an update was started.
        self.close_after_install = True
        #: Whether Home Assistant has the MQTT integration.
        self.mqtt = True
        #: The settings the Supervisor reports as saved; None answers 404.
        self.settings: dict[str, Any] | None = None
        #: The tokens Home Assistant accepts, and whether each is an administrator's.
        self.users: dict[str, bool] = {TOKEN: True}
        #: How many connections were opened.
        self.connections = 0

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/core/websocket", self.handle)
        # Home Assistant's own websocket, for the add-on run without a Supervisor.
        app.router.add_get("/api/websocket", self.handle)
        app.router.add_get("/addons/self/options/config", self.options)
        return app

    async def options(self, request: web.Request) -> web.Response:
        if request.headers.get("Authorization") != f"Bearer {TOKEN}":
            return web.json_response({"result": "error"}, status=401)
        if self.settings is None:
            return web.json_response({"result": "error"}, status=404)
        return web.json_response({"result": "ok", "data": self.settings})

    async def handle(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.connections += 1
        await ws.send_json({"type": "auth_required"})
        auth = await ws.receive_json()
        token = auth.get("access_token")
        if token not in self.users:
            await ws.send_json({"type": "auth_invalid", "message": "Invalid access"})
            await ws.close()
            return ws
        await ws.send_json({"type": "auth_ok"})
        # Noise the client must ignore: no id, and an id nobody asked for.
        await ws.send_json({"type": "pong"})
        await ws.send_json({"id": 999, "type": "result", "success": True})
        async for message in ws:
            if message.type is not WSMsgType.TEXT:
                break
            command = message.json()
            self.received.append(command)
            if not await self.answer(ws, command, self.users[token]):
                await ws.close()
        return ws

    async def answer(
        self, ws: web.WebSocketResponse, command: dict[str, Any], admin: bool = True
    ) -> bool:
        """Reply to one command; False closes the connection."""
        kind = command["type"]
        result: Any = None
        if kind == "auth/current_user":
            result = {"id": "invented-user", "name": "Invented User", "is_admin": admin}
        elif kind == "config/entity_registry/list":
            result = self.home.entities
        elif kind == "config/device_registry/list":
            result = self.home.devices
        elif kind == "get_states":
            result = list(self.home.states.values())
        elif kind == "mqtt/subscribe" and not self.mqtt:
            await ws.send_json(
                {
                    "id": command["id"],
                    "type": "result",
                    "success": False,
                    "error": {"code": "unknown_command", "message": "Unknown command."},
                }
            )
            return True
        elif kind == "call_service":
            entity_id = command["target"]["entity_id"]
            if entity_id.endswith("refused"):
                await ws.send_json(
                    {
                        "id": command["id"],
                        "type": "result",
                        "success": False,
                        "error": {"code": "home_assistant_error", "message": "No"},
                    }
                )
                return True
            await ws.send_json({"id": command["id"], "type": "result", "success": True})
            return not self.close_after_install
        await ws.send_json(
            {"id": command["id"], "type": "result", "success": True, "result": result}
        )
        if kind == "subscribe_events":
            await ws.send_json(
                {
                    "id": command["id"],
                    "type": "event",
                    "event": {
                        "data": {"entity_id": "sensor.outside", "new_state": None}
                    },
                }
            )
        return True
