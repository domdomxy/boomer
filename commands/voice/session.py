"""One speech queue per server, played in a voice channel."""
import asyncio
import os
import tempfile
from collections import deque
from dataclasses import dataclass

import discord

from .speech import synthesize

MAX_QUEUE = 15


@dataclass
class Line:
    text: str
    voice: str
    speed: int
    pitch: int


class Session:
    def __init__(self, voice_client, on_close):
        self.voice = voice_client
        self.on_close = on_close
        self.queue = deque()
        self.added = asyncio.Event()
        self.task = asyncio.create_task(self.run())

    def add(self, line):
        """Queue a line. Returns False when the queue is full."""
        if len(self.queue) >= MAX_QUEUE:
            return False
        self.queue.append(line)
        self.added.set()
        return True

    def skip(self):
        if not self.voice.is_playing():
            return False
        self.voice.stop()
        return True

    async def run(self):
        """Speak queued lines for as long as the session is open."""
        try:
            while True:
                while not self.queue:
                    self.added.clear()
                    await self.added.wait()
                try:
                    await self.speak(self.queue.popleft())
                except Exception as error:  # one bad line must not end the session
                    print(f"Text to speech failed: {type(error).__name__}: {error}")
        finally:
            await self.close()

    async def speak(self, line):
        handle, path = tempfile.mkstemp(suffix=".mp3")
        os.close(handle)
        try:
            await synthesize(line.text, line.voice, line.speed, line.pitch, path)

            loop = asyncio.get_running_loop()
            done = asyncio.Event()

            def finished(error):  # runs in the audio thread
                if error:
                    print(f"Audio error: {error}")
                loop.call_soon_threadsafe(done.set)

            source = discord.FFmpegPCMAudio(path)
            self.voice.play(source, after=finished)
            await done.wait()
            source.cleanup()  # release the file before deleting it (needed on Windows)
        finally:
            try:
                os.remove(path)
            except OSError as error:
                print(f"Could not delete {path}: {error}")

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
