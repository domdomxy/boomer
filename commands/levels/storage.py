"""SQLite storage for XP, level rewards and per-server settings."""
import sqlite3
from contextlib import contextmanager

SCHEMA = """
    CREATE TABLE IF NOT EXISTS guild_settings (
        guild_id INTEGER PRIMARY KEY,
        enabled INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS member_xp (
        guild_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        total_xp INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (guild_id, user_id)
    );
    CREATE TABLE IF NOT EXISTS level_rewards (
        guild_id INTEGER NOT NULL,
        level INTEGER NOT NULL,
        role_id INTEGER NOT NULL,
        PRIMARY KEY (guild_id, level, role_id)
    );
"""


class LevelStore:
    def __init__(self, path):
        self.path = path
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.path)
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _fetch_all(self, query, *parameters):
        with self._connect() as db:
            return db.execute(query, parameters).fetchall()

    def _write(self, query, *parameters):
        """Run a change and return the number of affected rows."""
        with self._connect() as db:
            return db.execute(query, parameters).rowcount

    # ---- Settings

    def is_enabled(self, guild_id):
        rows = self._fetch_all("SELECT enabled FROM guild_settings WHERE guild_id = ?", guild_id)
        return bool(rows[0][0]) if rows else True

    def set_enabled(self, guild_id, enabled):
        self._write(
            "INSERT INTO guild_settings (guild_id, enabled) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET enabled = excluded.enabled",
            guild_id, int(enabled),
        )

    # ---- XP

    def total_xp(self, guild_id, user_id):
        rows = self._fetch_all(
            "SELECT total_xp FROM member_xp WHERE guild_id = ? AND user_id = ?", guild_id, user_id)
        return rows[0][0] if rows else 0

    def add_xp(self, guild_id, user_id, amount):
        self._write(
            "INSERT INTO member_xp (guild_id, user_id, total_xp) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, user_id) DO UPDATE SET total_xp = total_xp + excluded.total_xp",
            guild_id, user_id, amount,
        )

    def leaderboard(self, guild_id, page, page_size):
        return self._fetch_all(
            "SELECT user_id, total_xp FROM member_xp WHERE guild_id = ? "
            "ORDER BY total_xp DESC, user_id ASC LIMIT ? OFFSET ?",
            guild_id, page_size, page * page_size,
        )

    def ranked_count(self, guild_id):
        return self._fetch_all("SELECT COUNT(*) FROM member_xp WHERE guild_id = ?", guild_id)[0][0]

    def position(self, guild_id, user_id, total_xp):
        ahead = self._fetch_all(
            "SELECT COUNT(*) FROM member_xp WHERE guild_id = ? "
            "AND (total_xp > ? OR (total_xp = ? AND user_id < ?))",
            guild_id, total_xp, total_xp, user_id,
        )[0][0]
        return ahead + 1

    # ---- Role rewards

    def add_reward(self, guild_id, level, role_id):
        self._write(
            "INSERT OR IGNORE INTO level_rewards (guild_id, level, role_id) VALUES (?, ?, ?)",
            guild_id, level, role_id,
        )

    def remove_rewards(self, guild_id, level, role_id=None):
        """Remove one reward, or every reward of the level when no role is given."""
        query = "DELETE FROM level_rewards WHERE guild_id = ? AND level = ?"
        if role_id is None:
            return self._write(query, guild_id, level)
        return self._write(f"{query} AND role_id = ?", guild_id, level, role_id)

    def rewards(self, guild_id):
        """All rewards of a server as (level, role_id) pairs."""
        return self._fetch_all(
            "SELECT level, role_id FROM level_rewards WHERE guild_id = ? ORDER BY level, role_id", guild_id)
