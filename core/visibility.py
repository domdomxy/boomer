"""Which slash command replies only the person who ran the command can see.

Anything not listed here is posted normally. Warnings and errors are always private (see core.ui).
Prefix commands are unaffected, since Discord has no private replies for them.
"""

# The command and all its subcommands.
PRIVATE_GROUPS = {
    "blacklist", "servers",              # bot owner
    "modlog", "command", "antiraid", "antispam", "giveaway", "trigger", "ticket", "vc",  # setup, staff and channel owner controls
    "help", "translate",                  # only useful to the person asking
}

# Only these exact commands.
PRIVATE_COMMANDS = {
    "clear", "snipe clear",
    "economyrules", "cooldowns", "gift", "take", "roleshop add", "roleshop remove",
    "tz set", "tz remove",
    "tag create", "tag embed", "tag edit", "tag set", "tag delete",
    "levels enable", "levels disable", "levelreward add", "levelreward remove",
    # personal speech settings and server speech setup
    "tts", "tts voice", "tts voices", "tts speed", "tts pitch", "tts reset", "tts settings",
    "tts channel", "tts maxlength", "tts names", "tts toggle", "tts defaultvoice",
}


def is_private(command):
    if command is None:
        return True
    name = command.qualified_name
    return name in PRIVATE_COMMANDS or name.split()[0] in PRIVATE_GROUPS
