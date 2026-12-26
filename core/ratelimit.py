"""Slows down anyone who fires commands too quickly."""
import time

from discord.ext import commands

LIMIT, WINDOW = 5, 10.0  # commands per this many seconds


class SlowDown(commands.CheckFailure):
    def __init__(self, retry_after, warn):
        super().__init__("Too many commands")
        self.retry_after = retry_after
        self.warn = warn  # only the first refusal of a burst is announced in chat


class RateLimit:
    def __init__(self, limit=LIMIT, window=WINDOW):
        self.limit, self.window = limit, window
        self.used = {}  # user -> times of recent commands
        self.warned = set()

    def hit(self, user_id, now=None):
        """Record a command, or raise SlowDown."""
        now = time.monotonic() if now is None else now
        recent = [t for t in self.used.get(user_id, ()) if now - t < self.window]
        self.used[user_id] = recent
        if len(recent) >= self.limit:
            warn = user_id not in self.warned
            self.warned.add(user_id)
            raise SlowDown(recent[0] + self.window - now, warn)
        recent.append(now)
        self.warned.discard(user_id)
