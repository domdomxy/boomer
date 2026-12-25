"""Serves the Activity page and its API on this computer."""
import os
import secrets

import aiohttp
from aiohttp import web
from discord.ext import commands

from core.config import ROOT

from .game import Room

WEB = ROOT / "web"
PORT = 8080


class Activity(commands.Cog):
    def __init__(self, bot, secret):
        self.bot = bot
        self.secret = secret
        self.sessions = {}  # token -> user
        self.rooms = {}  # activity instance id -> Room
        self.runner = None

    async def cog_load(self):
        app = web.Application(client_max_size=4096)
        app.add_routes([
            web.get("/", self.page), web.get("/app.js", self.script),
            web.get("/api/config", self.config), web.post("/api/token", self.token),
            web.post("/api/game", self.game),
        ])
        self.runner = web.AppRunner(app, access_log=None)
        await self.runner.setup()
        try:
            await web.TCPSite(self.runner, "127.0.0.1", PORT).start()
            print(f"Activity server on http://127.0.0.1:{PORT}")
        except OSError as error:
            print(f"Activity server could not start: {error}")

    async def cog_unload(self):
        if self.runner:
            await self.runner.cleanup()

    async def page(self, request):
        return web.FileResponse(WEB / "index.html")

    async def script(self, request):
        return web.FileResponse(WEB / "app.js")

    async def config(self, request):
        return web.json_response({"clientId": str(self.bot.application_id)})

    async def token(self, request):
        """Swap Discord's one-time code for our own session, so players can't be faked."""
        code = (await request.json()).get("code")
        form = {"client_id": str(self.bot.application_id), "client_secret": self.secret,
                "grant_type": "authorization_code", "code": code}
        async with aiohttp.ClientSession() as http:
            async with http.post("https://discord.com/api/oauth2/token", data=form) as reply:
                if reply.status != 200:
                    print(f"Activity sign-in failed: {reply.status} {await reply.text()}")
                    raise web.HTTPUnauthorized()
                access = (await reply.json())["access_token"]
            headers = {"Authorization": f"Bearer {access}"}
            async with http.get("https://discord.com/api/users/@me", headers=headers) as reply:
                if reply.status != 200:
                    raise web.HTTPUnauthorized()
                user = await reply.json()
        session = secrets.token_urlsafe(24)
        self.sessions[session] = {"id": user["id"], "name": user.get("global_name") or user["username"]}
        return web.json_response({"session": session})

    async def game(self, request):
        body = await request.json()
        user = self.sessions.get(body.get("session"))
        if not user:
            raise web.HTTPUnauthorized()
        room = self.rooms.setdefault(str(body.get("room"))[:100], Room())
        room.touch(user["id"])
        action = body.get("action")
        if action == "join":
            room.join(user)
        elif action == "move":
            room.move(user["id"], body.get("cell"))
        elif action == "rematch":
            room.rematch(user["id"])
        return web.json_response(room.state(user["id"]))


async def setup(bot):
    secret = os.getenv("DISCORD_CLIENT_SECRET")
    if not secret:
        print("Activity is off: add DISCORD_CLIENT_SECRET to .env to turn it on.")
        return
    await bot.add_cog(Activity(bot, secret))
