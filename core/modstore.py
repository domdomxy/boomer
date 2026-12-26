"""Moderation settings and active mutes, saved in SQLite so restarts keep them."""
import sqlite3
from contextlib import closing

from .config import MODERATION_DATABASE

SCHEMA = """
CREATE TABLE IF NOT EXISTS log_channels (guild_id INTEGER PRIMARY KEY, channel_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS log_disabled (guild_id INTEGER, kind TEXT, PRIMARY KEY (guild_id, kind));
CREATE TABLE IF NOT EXISTS mutes (guild_id INTEGER, user_id INTEGER, until REAL, PRIMARY KEY (guild_id, user_id));
"""


class ModStore:
    def __init__(self, path=MODERATION_DATABASE):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA)

    def _run(self, query, *parameters):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                return db.execute(query, parameters).fetchall()

    # ---- Log channel

    def log_channel(self, guild_id):
        rows = self._run("SELECT channel_id FROM log_channels WHERE guild_id = ?", guild_id)
        return rows[0][0] if rows else None

    def set_log_channel(self, guild_id, channel_id):
        """Save the log channel, or remove it when channel_id is None."""
        if channel_id is None:
            self._run("DELETE FROM log_channels WHERE guild_id = ?", guild_id)
        else:
            self._run("INSERT OR REPLACE INTO log_channels VALUES (?, ?)", guild_id, channel_id)

    def disabled_logs(self, guild_id):
        return {kind for kind, in self._run("SELECT kind FROM log_disabled WHERE guild_id = ?", guild_id)}

    def set_log_enabled(self, guild_id, kind, enabled):
        query = ("DELETE FROM log_disabled WHERE guild_id = ? AND kind = ?" if enabled
                 else "INSERT OR IGNORE INTO log_disabled VALUES (?, ?)")
        self._run(query, guild_id, kind)

    # ---- Mutes (until is a Unix time, or None for no end)

    def add_mute(self, guild_id, user_id, until):
        self._run("INSERT OR REPLACE INTO mutes VALUES (?, ?, ?)", guild_id, user_id, until)

    def remove_mute(self, guild_id, user_id):
        self._run("DELETE FROM mutes WHERE guild_id = ? AND user_id = ?", guild_id, user_id)

    def is_muted(self, guild_id, user_id, now):
        return bool(self._run(
            "SELECT 1 FROM mutes WHERE guild_id = ? AND user_id = ? AND (until IS NULL OR until > ?)",
            guild_id, user_id, now))

    def expired_mutes(self, now):
        return self._run("SELECT guild_id, user_id FROM mutes WHERE until <= ?", now)
