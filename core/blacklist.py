"""Users and servers the bot refuses to serve, saved in SQLite."""
import sqlite3
from contextlib import closing

import discord
from discord import app_commands

from .config import BLACKLIST_DATABASE

BLOCKED_MESSAGE = "You can't use this bot."


class Blacklist:
    def __init__(self, path=BLACKLIST_DATABASE):
        self.path = path
        self._run("CREATE TABLE IF NOT EXISTS blacklist (target_id INTEGER PRIMARY KEY, kind TEXT, reason TEXT)")
        if "name" not in [column[1] for column in self._run("PRAGMA table_info(blacklist)")]:
            self._run("ALTER TABLE blacklist ADD COLUMN name TEXT NOT NULL DEFAULT ''")
        # Names are only for listing and searching.
        self.names = dict(self._run("SELECT target_id, name FROM blacklist"))
        # Checked on every message, so keep it in memory.
        self.entries = {target: (kind, reason) for target, kind, reason
                        in self._run("SELECT target_id, kind, reason FROM blacklist")}

    def _run(self, query, *parameters):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                return db.execute(query, parameters).fetchall()

    def add(self, target_id, kind, reason, name=""):
        """kind is "user" or "server"."""
        self._run("INSERT OR REPLACE INTO blacklist (target_id, kind, reason, name) VALUES (?, ?, ?, ?)",
                  target_id, kind, reason, name)
        self.names[target_id] = name
        self.entries[target_id] = (kind, reason)

    def remove(self, target_id):
        self._run("DELETE FROM blacklist WHERE target_id = ?", target_id)
        self.names.pop(target_id, None)
        return self.entries.pop(target_id, None) is not None

    def blocks(self, user=None, guild=None):
        return any(target and target.id in self.entries for target in (user, guild))


async def allow_interaction(interaction):
    """False, with a private notice, when the user or server is blacklisted."""
    if not interaction.client.blacklist.blocks(interaction.user, interaction.guild):
        return True
    if interaction.type is not discord.InteractionType.autocomplete:
        await interaction.response.send_message(BLOCKED_MESSAGE, ephemeral=True)
    return False


class BoomerTree(app_commands.CommandTree):
    """Covers slash commands and right-click menus."""

    async def interaction_check(self, interaction):
        return await allow_interaction(interaction)
