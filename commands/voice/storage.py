"""Text-to-speech settings, saved in SQLite."""
import sqlite3
from contextlib import closing
from dataclasses import dataclass

DEFAULT_VOICE = "en-US-EmmaMultilingualNeural"

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_settings (
    user_id INTEGER PRIMARY KEY,
    voice TEXT,
    speed INTEGER NOT NULL DEFAULT 0,
    pitch INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS server_settings (
    guild_id INTEGER PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 1,
    channel_id INTEGER,
    max_length INTEGER NOT NULL DEFAULT 200,
    say_names INTEGER NOT NULL DEFAULT 1,
    default_voice TEXT);
"""


@dataclass
class UserSettings:
    voice: str = None  # None means "use the server's voice"
    speed: int = 0     # percent
    pitch: int = 0     # hertz


@dataclass
class ServerSettings:
    enabled: bool = True
    channel_id: int = None  # messages here are read aloud
    max_length: int = 200
    say_names: bool = True
    default_voice: str = None

    @property
    def voice(self):
        return self.default_voice or DEFAULT_VOICE


class SpeechStore:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA)

    def _run(self, query, *parameters):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                return db.execute(query, parameters).fetchall()

    def user(self, user_id):
        rows = self._run("SELECT voice, speed, pitch FROM user_settings WHERE user_id = ?", user_id)
        return UserSettings(*rows[0]) if rows else UserSettings()

    def server(self, guild_id):
        rows = self._run(
            "SELECT enabled, channel_id, max_length, say_names, default_voice "
            "FROM server_settings WHERE guild_id = ?", guild_id)
        return ServerSettings(*rows[0]) if rows else ServerSettings()

    def set_user(self, user_id, column, value):
        """column is always a name written in this project, never user input."""
        self._run("INSERT OR IGNORE INTO user_settings (user_id) VALUES (?)", user_id)
        self._run(f"UPDATE user_settings SET {column} = ? WHERE user_id = ?", value, user_id)

    def set_server(self, guild_id, column, value):
        self._run("INSERT OR IGNORE INTO server_settings (guild_id) VALUES (?)", guild_id)
        self._run(f"UPDATE server_settings SET {column} = ? WHERE guild_id = ?", value, guild_id)

    def reset_user(self, user_id):
        self._run("DELETE FROM user_settings WHERE user_id = ?", user_id)
