"""Read audio ahead of time so playback never has to wait for the download.

discord.py sends one 20 ms frame at a time on a fixed clock. If reading a frame
blocks, it then sends the late frames back to back to catch up, which sounds sped
up. This source reads in its own thread and never blocks the player.
"""
import queue
import threading

import discord

FRAME_SECONDS = 0.02
SILENCE = bytes(discord.opus.Encoder.FRAME_SIZE)
START_FRAMES = int(2 / FRAME_SECONDS)   # buffered before the song starts
MAX_FRAMES = int(10 / FRAME_SECONDS)    # most audio held in memory


class BufferedSource(discord.AudioSource):
    def __init__(self, source):
        self.source = source
        self.frames = queue.Queue(MAX_FRAMES)
        self.ready = threading.Event()
        self.finished = threading.Event()  # the source has no more audio
        self.closed = threading.Event()
        self.thread = threading.Thread(target=self._fill, daemon=True)
        self.thread.start()

    def _fill(self):
        try:
            while not self.closed.is_set():
                frame = self.source.read()
                if not frame:
                    break
                while not self.closed.is_set():
                    try:
                        self.frames.put(frame, timeout=0.5)
                        break
                    except queue.Full:  # paused or well ahead: wait for room
                        pass
                if self.frames.qsize() >= START_FRAMES:
                    self.ready.set()
        finally:
            self.finished.set()
            self.ready.set()

    def wait_until_ready(self, timeout):
        """Block until enough is buffered to start (or the timeout passes)."""
        self.ready.wait(timeout)

    def read(self):
        try:
            return self.frames.get_nowait()
        except queue.Empty:
            if not self.finished.is_set():
                return SILENCE  # a slow connection pauses briefly and keeps normal speed
            try:  # a last frame may have arrived just before "finished"
                return self.frames.get_nowait()
            except queue.Empty:
                return b""

    def cleanup(self):
        self.closed.set()
        self.ready.set()
        self.source.cleanup()
