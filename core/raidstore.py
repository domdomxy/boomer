"""Anti-raid settings and the permissions a lockdown changed, so restarts keep them."""
import json
import sqlite3
from contextlib import closing

from .config import MODERATION_DATABASE


class RaidStore:
    def __init__(self, path=MODERATION_DATABASE):
        self.path = path
        self._run("CREATE TABLE IF NOT EXISTS antiraid (guild_id INTEGER PRIMARY KEY, min_age INTEGER NOT NULL)")
        self._run("CREATE TABLE IF NOT EXISTS lockdown (guild_id INTEGER, channel_id INTEGER, "
                  "changes TEXT NOT NULL, PRIMARY KEY (guild_id, channel_id))")

    def _run(self, query, *parameters):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                return db.execute(query, parameters).fetchall()

    def min_age(self, guild_id):
        """Minimum account age in seconds, or None when anti-raid is off."""
        rows = self._run("SELECT min_age FROM antiraid WHERE guild_id = ?", guild_id)
        return rows[0][0] if rows else None

    def set_min_age(self, guild_id, seconds):
        if seconds is None:
            self._run("DELETE FROM antiraid WHERE guild_id = ?", guild_id)
        else:
            self._run("INSERT OR REPLACE INTO antiraid VALUES (?, ?)", guild_id, seconds)

    def locked_channels(self, guild_id):
        """{channel_id: changes}"""
        rows = self._run("SELECT channel_id, changes FROM lockdown WHERE guild_id = ?", guild_id)
        return {channel_id: json.loads(changes) for channel_id, changes in rows}

    def save_channel(self, guild_id, channel_id, changes):
        self._run("INSERT OR REPLACE INTO lockdown VALUES (?, ?, ?)", guild_id, channel_id, json.dumps(changes))

    def forget_channel(self, guild_id, channel_id):
        self._run("DELETE FROM lockdown WHERE guild_id = ? AND channel_id = ?", guild_id, channel_id)
