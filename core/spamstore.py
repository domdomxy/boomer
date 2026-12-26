"""Anti-spam settings, saved per server so restarts keep them."""
import json
import sqlite3
from contextlib import closing

from .config import MODERATION_DATABASE

DEFAULTS = {
    "enabled": False,
    "messages": 5,     # this many messages...
    "seconds": 5,      # ...within this time is flooding
    "timeout": 300,    # seconds
    "channels": [],    # ignored channel IDs
    "roles": [],       # ignored role IDs
}


class SpamStore:
    def __init__(self, path=MODERATION_DATABASE):
        self.path = path
        self.cache = {}  # read on every message
        self._run("CREATE TABLE IF NOT EXISTS antispam (guild_id INTEGER PRIMARY KEY, settings TEXT NOT NULL)")

    def _run(self, query, *parameters):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                return db.execute(query, parameters).fetchall()

    def settings(self, guild_id):
        if guild_id not in self.cache:
            rows = self._run("SELECT settings FROM antispam WHERE guild_id = ?", guild_id)
            saved = json.loads(rows[0][0]) if rows else {}
            self.cache[guild_id] = json.loads(json.dumps({**DEFAULTS, **saved}))  # a private copy
        return self.cache[guild_id]

    def update(self, guild_id, **changes):
        settings = {**self.settings(guild_id), **changes}
        self._run("INSERT OR REPLACE INTO antispam VALUES (?, ?)", guild_id, json.dumps(settings))
        self.cache[guild_id] = settings
