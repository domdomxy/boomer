"""Which commands are switched off, per server and per channel.

A rule is (channel_id, key) -> enabled. channel_id 0 means the whole server, and a key is
"cmd:<qualified name>" or "cat:<category>". Channel rules beat server rules; inside one of
those, a command beats its parent group, which beats its category.
"""
import sqlite3
from contextlib import closing

from .config import MODERATION_DATABASE

SERVER = 0
# Never switched off: without these a server could lock itself out, or block the bot owner.
PROTECTED = frozenset({"command", "help", "prefix", "blacklist", "servers"})


def command_keys(name, category):
    words = name.split()
    keys = [f"cmd:{' '.join(words[:end])}" for end in range(len(words), 0, -1)]
    return keys + [f"cat:{category}"]


def is_enabled(rules, keys, scopes):
    """scopes: channel IDs from most to least specific. The server is always checked last."""
    for scope in (*scopes, SERVER):
        for key in keys:
            if (scope, key) in rules:
                return rules[scope, key]
    return True


class GateStore:
    def __init__(self, path=MODERATION_DATABASE):
        self.path = path
        self._cache = {}  # guild -> rules; read on every command
        self._run("CREATE TABLE IF NOT EXISTS command_rules (guild_id INTEGER, channel_id INTEGER, "
                  "key TEXT, enabled INTEGER NOT NULL, PRIMARY KEY (guild_id, channel_id, key))")

    def _run(self, query, *parameters):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                return db.execute(query, parameters).fetchall()

    def rules(self, guild_id):
        if guild_id not in self._cache:
            rows = self._run(
                "SELECT channel_id, key, enabled FROM command_rules WHERE guild_id = ?", guild_id)
            self._cache[guild_id] = {(channel, key): bool(on) for channel, key, on in rows}
        return self._cache[guild_id]

    def set(self, guild_id, channel_id, keys, covered, enabled):
        """Turn a target on or off in one scope.

        keys: the target's own key, then what it inherits from. covered: keys of everything
        inside the target, whose rules in this scope are replaced. A rule is only stored
        when inheritance wouldn't already give the wanted result. Returns False if nothing changed.
        """
        before = dict(self.rules(guild_id))
        after = {rule: on for rule, on in before.items()
                 if not (rule[0] == channel_id and rule[1] in {keys[0], *covered})}
        scopes = () if channel_id == SERVER else (channel_id,)
        if is_enabled(after, keys, scopes) != enabled:
            after[channel_id, keys[0]] = enabled
        if after == before:
            return False
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute("DELETE FROM command_rules WHERE guild_id = ?", (guild_id,))
                db.executemany("INSERT INTO command_rules VALUES (?, ?, ?, ?)",
                               [(guild_id, channel, key, on) for (channel, key), on in after.items()])
        self._cache[guild_id] = after
        return True

    def reset(self, guild_id):
        changed = bool(self.rules(guild_id))
        self._run("DELETE FROM command_rules WHERE guild_id = ?", guild_id)
        self._cache.pop(guild_id, None)
        return changed
