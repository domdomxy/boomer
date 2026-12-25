"""Project-wide paths and settings."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PREFIX_FILE = ROOT / "prefixes.json"
LEVELS_DATABASE = ROOT / "levels.db"
DEFAULT_PREFIX = "!"

EXTENSIONS = (
    "core.errors",
    "commands.activity.server",
    "commands.general.general",
    "commands.general.help",
    "commands.levels.levels",
    "commands.moderation.channels",
    "commands.moderation.members",
    "commands.music.music",
    "commands.utility.prefix",
    "commands.utility.servers",
    "commands.utility.translate",
)
