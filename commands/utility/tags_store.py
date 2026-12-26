"""SQLite storage for tags and triggers, separate for each server."""
import json
import sqlite3
from contextlib import closing

from core.config import TAGS_DATABASE

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS tags
       (guild_id INTEGER, name TEXT, title TEXT, content TEXT, PRIMARY KEY (guild_id, name))""",
    # action is "react" or "respond", so one phrase can do both
    """CREATE TABLE IF NOT EXISTS triggers
       (guild_id INTEGER, phrase TEXT, action TEXT, type TEXT, value TEXT,
        PRIMARY KEY (guild_id, phrase, action))""",
)


class TagStore:
    def __init__(self, path=TAGS_DATABASE):
        self.path = path
        for statement in SCHEMA:
            self.run(statement)
        columns, _ = self.run("PRAGMA table_info(tags)")
        if "options" not in [column[1] for column in columns]:  # embed look, added later
            self.run("ALTER TABLE tags ADD COLUMN options TEXT NOT NULL DEFAULT '{}'")

    def run(self, query, *parameters):
        """Run one query and return (rows, number of changed rows)."""
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                cursor = db.execute(query, parameters)
                return cursor.fetchall(), cursor.rowcount

    def tag(self, guild_id, name):
        """(title, content, options), or None. With no title and no options it is plain text."""
        rows, _ = self.run("SELECT title, content, options FROM tags WHERE guild_id = ? AND name = ?",
                           guild_id, name)
        return (rows[0][0], rows[0][1], json.loads(rows[0][2])) if rows else None

    def tag_names(self, guild_id):
        rows, _ = self.run("SELECT name FROM tags WHERE guild_id = ? ORDER BY name", guild_id)
        return [name for name, in rows]

    def save_tag(self, guild_id, name, title, content, options=None):
        self.run("INSERT OR REPLACE INTO tags (guild_id, name, title, content, options) VALUES (?, ?, ?, ?, ?)",
                 guild_id, name, title, content, json.dumps(options or {}))

    def delete_tag(self, guild_id, name):
        """Returns (deleted, number of triggers removed with it)."""
        _, deleted = self.run("DELETE FROM tags WHERE guild_id = ? AND name = ?", guild_id, name)
        _, triggers = self.run("DELETE FROM triggers WHERE guild_id = ? AND type = 'tag' AND value = ?",
                               guild_id, name)
        return bool(deleted), triggers

    def triggers(self, guild_id):
        """(phrase, action, type, value) rows, longest phrase first."""
        rows, _ = self.run("SELECT phrase, action, type, value FROM triggers WHERE guild_id = ? "
                           "ORDER BY length(phrase) DESC, phrase", guild_id)
        return rows

    def save_trigger(self, guild_id, phrase, action, kind, value):
        self.run("INSERT OR REPLACE INTO triggers VALUES (?, ?, ?, ?, ?)", guild_id, phrase, action, kind, value)

    def delete_trigger(self, guild_id, phrase):
        _, deleted = self.run("DELETE FROM triggers WHERE guild_id = ? AND phrase = ?", guild_id, phrase)
        return deleted
