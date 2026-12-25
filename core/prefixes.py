"""Per-server command prefixes, saved to a JSON file."""
import json

from .config import DEFAULT_PREFIX, PREFIX_FILE


class PrefixStore:
    def __init__(self, path=PREFIX_FILE):
        self.path = path
        self._prefixes = self._load()

    def _load(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def get(self, guild):
        """Return the prefix for a server, or the default one in direct messages."""
        if guild is None:
            return DEFAULT_PREFIX
        return self._prefixes.get(str(guild.id), DEFAULT_PREFIX)

    def set(self, guild, prefix):
        self._prefixes[str(guild.id)] = prefix
        self.path.write_text(json.dumps(self._prefixes, indent=4), encoding="utf-8")
