"""Voice room settings, saved in SQLite so rooms survive a restart."""
import sqlite3
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS hubs (guild_id INTEGER PRIMARY KEY, channel_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS rooms (channel_id INTEGER PRIMARY KEY, guild_id INTEGER, owner_id INTEGER);
CREATE TABLE IF NOT EXISTS preferences (
    guild_id INTEGER, user_id INTEGER, name TEXT, user_limit INTEGER,
    PRIMARY KEY (guild_id, user_id));
"""


class RoomStore:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA)

    def _run(self, query, *parameters):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                return db.execute(query, parameters).fetchall()

    # ---- The "join to create" channel

    def hub(self, guild_id):
        rows = self._run("SELECT channel_id FROM hubs WHERE guild_id = ?", guild_id)
        return rows[0][0] if rows else None

    def set_hub(self, guild_id, channel_id):
        if channel_id is None:
            self._run("DELETE FROM hubs WHERE guild_id = ?", guild_id)
        else:
            self._run("INSERT OR REPLACE INTO hubs VALUES (?, ?)", guild_id, channel_id)

    # ---- Rooms that currently exist

    def owner(self, channel_id):
        """The owner's ID, or None if the channel is not a room."""
        rows = self._run("SELECT owner_id FROM rooms WHERE channel_id = ?", channel_id)
        return rows[0][0] if rows else None

    def rooms(self, guild_id):
        """(channel_id, owner_id) pairs."""
        return self._run("SELECT channel_id, owner_id FROM rooms WHERE guild_id = ?", guild_id)

    def save_room(self, channel_id, guild_id, owner_id):
        self._run("INSERT OR REPLACE INTO rooms VALUES (?, ?, ?)", channel_id, guild_id, owner_id)

    def forget_room(self, channel_id):
        self._run("DELETE FROM rooms WHERE channel_id = ?", channel_id)

    # ---- What each member likes their room to look like

    def preferences(self, guild_id, user_id):
        """(name, user_limit); either may be None."""
        rows = self._run(
            "SELECT name, user_limit FROM preferences WHERE guild_id = ? AND user_id = ?", guild_id, user_id)
        return rows[0] if rows else (None, None)

    def remember(self, guild_id, user_id, column, value):
        """column is always a name written in this project, never user input."""
        self._run("INSERT OR IGNORE INTO preferences (guild_id, user_id) VALUES (?, ?)", guild_id, user_id)
        self._run(f"UPDATE preferences SET {column} = ? WHERE guild_id = ? AND user_id = ?",
                  value, guild_id, user_id)

    def reset_preferences(self, guild_id, user_id):
        self._run("DELETE FROM preferences WHERE guild_id = ? AND user_id = ?", guild_id, user_id)
