"""Project-wide paths and settings."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PREFIX_FILE = ROOT / "prefixes.json"
LEVELS_DATABASE = ROOT / "levels.db"
MODERATION_DATABASE = ROOT / "moderation.db"
TIMEZONE_DATABASE = ROOT / "timezones.db"
TTS_DATABASE = ROOT / "tts.db"
ROOMS_DATABASE = ROOT / "voice_rooms.db"
TICKETS_DATABASE = ROOT / "tickets.db"
BLACKLIST_DATABASE = ROOT / "blacklist.db"
SUPPORT_INVITE = "https://discord.gg/S5FfT9NPe5"  # shown in info and blacklist notices
TAGS_DATABASE = ROOT / "tags.db"
GIVEAWAYS_DATABASE = ROOT / "giveaways.db"
NOODLECORE_URL = "https://noodlecore.net/"
ECONOMY_DATABASE = ROOT / "economy.db"
COIN = "<:coin:1586467132043034774>"  # the face of the noodle coin
DEFAULT_PREFIX = "!"

EXTENSIONS = (
    "core.errors",
    "commands.activity.server",
    "commands.economy.casino",
    "commands.economy.economy",
    "commands.economy.hunting",
    "commands.economy.trading",
    "commands.general.general",
    "commands.general.help",
    "commands.general.welcome",
    "commands.levels.levels",
    "commands.moderation.logs",
    "commands.moderation.antispam",
    "commands.moderation.channels",
    "commands.moderation.members",
    "commands.moderation.raid",
    "commands.moderation.roles",
    "commands.moderation.toggles",
    "commands.music.music",
    "commands.tickets.tickets",
    "commands.utility.blacklist",
    "commands.utility.giveaway",
    "commands.utility.polls",
    "commands.utility.prefix",
    "commands.utility.servers",
    "commands.utility.snipe",
    "commands.utility.tags",
    "commands.utility.timezone",
    "commands.utility.translate",
    "commands.utility.triggers",
    "commands.voice.rooms",
    "commands.voice.tts",
)
