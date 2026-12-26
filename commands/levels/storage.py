"""SQLite storage for XP, level rewards and per-server settings."""
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta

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
    CREATE TABLE IF NOT EXISTS daily_xp (
        guild_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        day TEXT NOT NULL,
        xp INTEGER NOT NULL,
        PRIMARY KEY (guild_id, day, user_id)
    );
    CREATE TABLE IF NOT EXISTS level_rewards (
        guild_id INTEGER NOT NULL,
        level INTEGER NOT NULL,
        role_id INTEGER NOT NULL,
        PRIMARY KEY (guild_id, level, role_id)
    );
"""


PERIODS = ("weekly", "monthly", "overall")


def period_start(period, today=None):
    """First day of the current week (Monday) or month, on the host's clock."""
    today = today or date.today()
    if period == "weekly":
        return today - timedelta(days=today.weekday())
    return today.replace(day=1)


def _scores(guild_id, period):
    """A (user_id, xp) subquery for one period, and its parameters."""
    if period == "overall":
        return "(SELECT user_id, total_xp AS xp FROM member_xp WHERE guild_id = ?)", (guild_id,)
    return ("(SELECT user_id, SUM(xp) AS xp FROM daily_xp WHERE guild_id = ? AND day >= ? "
            "GROUP BY user_id)", (guild_id, period_start(period).isoformat()))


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
        with self._connect() as db:  # one transaction for both tables
            db.execute(
                "INSERT INTO member_xp (guild_id, user_id, total_xp) VALUES (?, ?, ?) "
                "ON CONFLICT(guild_id, user_id) DO UPDATE SET total_xp = total_xp + excluded.total_xp",
                (guild_id, user_id, amount))
            db.execute(
                "INSERT INTO daily_xp (guild_id, user_id, day, xp) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(guild_id, day, user_id) DO UPDATE SET xp = xp + excluded.xp",
                (guild_id, user_id, date.today().isoformat(), amount))

    def leaderboard(self, guild_id, page, page_size, period="overall"):
        """(user_id, XP in the period, total XP), best first."""
        scores, parameters = _scores(guild_id, period)
        return self._fetch_all(
            f"SELECT s.user_id, s.xp, m.total_xp FROM {scores} AS s "
            "JOIN member_xp AS m ON m.guild_id = ? AND m.user_id = s.user_id "
            "ORDER BY s.xp DESC, s.user_id ASC LIMIT ? OFFSET ?",
            *parameters, guild_id, page_size, page * page_size,
        )

    def ranked_count(self, guild_id, period="overall"):
        scores, parameters = _scores(guild_id, period)
        return self._fetch_all(f"SELECT COUNT(*) FROM {scores}", *parameters)[0][0]

    def standing(self, guild_id, user_id, period="overall"):
        """(rank, XP) of a member in the period; rank is None with no XP."""
        scores, parameters = _scores(guild_id, period)
        rows = self._fetch_all(f"SELECT xp FROM {scores} WHERE user_id = ?", *parameters, user_id)
        if not rows or not rows[0][0]:
            return None, 0
        xp = rows[0][0]
        ahead = self._fetch_all(
            f"SELECT COUNT(*) FROM {scores} WHERE xp > ? OR (xp = ? AND user_id < ?)",
            *parameters, xp, xp, user_id)[0][0]
        return ahead + 1, xp

    # ---- Role rewards

    def add_reward(self, guild_id, level, role_id):
        return self._write(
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
