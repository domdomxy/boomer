"""Giveaways and their entries, saved so they survive restarts."""
import json
import sqlite3
from contextlib import closing

from .config import GIVEAWAYS_DATABASE

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS giveaways
       (message_id INTEGER PRIMARY KEY, guild_id INTEGER, channel_id INTEGER, ends REAL,
        ended INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL)""",
    "CREATE TABLE IF NOT EXISTS entries (message_id INTEGER, user_id INTEGER, PRIMARY KEY (message_id, user_id))",
)


class GiveawayStore:
    def __init__(self, path=GIVEAWAYS_DATABASE):
        self.path = path
        for statement in SCHEMA:
            self._run(statement)

    def _run(self, query, *parameters):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                cursor = db.execute(query, parameters)
                return cursor.fetchall(), cursor.rowcount

    def create(self, message_id, guild_id, channel_id, ends, data):
        self._run("INSERT INTO giveaways VALUES (?, ?, ?, ?, 0, ?)",
                  message_id, guild_id, channel_id, ends, json.dumps(data))

    def _rows(self, where, *parameters):
        rows, _ = self._run("SELECT message_id, guild_id, channel_id, ends, ended, data FROM giveaways "
                            f"WHERE {where} ORDER BY ends", *parameters)
        return [{**json.loads(data), "message_id": message_id, "guild_id": guild_id,
                 "channel_id": channel_id, "ends": ends, "ended": bool(ended)}
                for message_id, guild_id, channel_id, ends, ended, data in rows]

    def get(self, message_id):
        rows = self._rows("message_id = ?", message_id)
        return rows[0] if rows else None

    def active(self, guild_id):
        return self._rows("guild_id = ? AND ended = 0", guild_id)

    def ended(self, guild_id):
        return self._rows("guild_id = ? AND ended = 1", guild_id)

    def due(self, now):
        return self._rows("ended = 0 AND ends <= ?", now)

    def finish(self, message_id, now):
        """Mark as ended. False if it already was, so it is only drawn once."""
        _, changed = self._run("UPDATE giveaways SET ended = 1, ends = ? WHERE message_id = ? AND ended = 0",
                               now, message_id)
        return changed == 1

    def set_winners(self, message_id, winner_ids):
        self._run("UPDATE giveaways SET data = json_set(data, '$.winner_ids', json(?)) WHERE message_id = ?",
                  json.dumps(winner_ids), message_id)

    def toggle_entry(self, message_id, user_id):
        """Enter, or leave if already in. True when the user is now entered."""
        _, removed = self._run("DELETE FROM entries WHERE message_id = ? AND user_id = ?", message_id, user_id)
        if removed:
            return False
        self._run("INSERT INTO entries VALUES (?, ?)", message_id, user_id)
        return True

    def entries(self, message_id):
        rows, _ = self._run("SELECT user_id FROM entries WHERE message_id = ?", message_id)
        return [user_id for user_id, in rows]

    def delete(self, message_id):
        self._run("DELETE FROM giveaways WHERE message_id = ?", message_id)
        self._run("DELETE FROM entries WHERE message_id = ?", message_id)
