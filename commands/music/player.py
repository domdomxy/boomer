"""One queue and playback loop per server."""
import asyncio
import shlex
from collections import deque

import discord

from core.ui import build_embed

from .source import SongError, stream_info

IDLE_TIMEOUT = 180  # seconds with an empty queue before leaving
MAX_QUEUE = 50
RECONNECT = "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"


def make_source(info):
    before = RECONNECT
    agent = (info.get("http_headers") or {}).get("User-Agent")
    if agent:
        before += f" -user_agent {shlex.quote(agent)}"
    return discord.FFmpegPCMAudio(info["url"], before_options=before, options="-vn")


class Player:
    def __init__(self, bot, voice, channel, on_close):
        self.bot = bot
        self.voice = voice
        self.channel = channel  # where "now playing" messages go
        self.on_close = on_close
        self.queue = deque()
        self.current = None
        self.added = asyncio.Event()
        self.task = asyncio.create_task(self.run())

    def add(self, track):
        self.queue.append(track)
        self.added.set()

    async def announce(self, title, description, kind="brand"):
        try:
            await self.channel.send(
                embed=build_embed(self.bot, self.voice.guild, title, description, kind))
        except discord.HTTPException as error:
            print(f"Could not send music message: {error}")

    async def run(self):
        try:
            while True:
                while not self.queue:
                    self.added.clear()
                    await asyncio.wait_for(self.added.wait(), IDLE_TIMEOUT)
                self.current = self.queue.popleft()
                try:
                    await self.play(self.current)
                except (SongError, discord.ClientException) as error:
                    print(f"Playback failed: {error}")
                    await self.announce("Skipped", f"Couldn't play {self.current.link}.", "warning")
                self.current = None
        except asyncio.TimeoutError:
            await self.announce("Left the voice channel", "The queue stayed empty.", "info")
        finally:
            await self.close()

    async def play(self, track):
        info = await stream_info(track)
        loop = asyncio.get_running_loop()
        done = asyncio.Event()

        def finished(error):  # runs in the audio thread
            if error:
                print(f"Audio error: {error}")
            loop.call_soon_threadsafe(done.set)

        self.voice.play(make_source(info), after=finished)
        await self.announce(
            "🎵 Now playing", f"{track.link} `{track.length}`\nRequested by {track.requester}")
        await done.wait()

    def skip(self):
        """Stop the current song so the loop moves on."""
        if self.voice.is_playing() or self.voice.is_paused():
            self.voice.stop()
            return True
        return False

    async def close(self):
        if self.on_close is None:  # already closed
            return
        on_close, self.on_close = self.on_close, None
        on_close()
        self.queue.clear()
        if self.task is not asyncio.current_task():
            self.task.cancel()
        self.voice.stop()
        await self.voice.disconnect(force=True)
