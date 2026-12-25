"""Single source of truth for every command's category and documentation.

The same description is shown by slash commands, prefix commands and help.
"""

# Category name -> emoji, in the order the help menu shows them.
CATEGORIES = {
    "moderation": "🛡️",
    "utility": "🧰",
    "levels": "🏆",
    "music": "🎵",
    "general": "💬",
}


def _entry(category, description, usage="", permissions="Everyone", examples=(), aliases=()):
    return {
        "description": description,  # Discord limit: 100 characters
        "help": description,
        "usage": usage,
        "extras": {
            "category": category,
            "permissions": permissions,
            "examples": list(examples),
        },
    }


COMMANDS = {
    # Moderation
    "ban": _entry("moderation", "Permanently ban a member from the server.",
                  "<@member> [reason]", "Ban Members", ["{prefix}ban @member Severe rule violation"]),
    "kick": _entry("moderation", "Kick a member out of the server. They can rejoin with an invite.",
                   "<@member> [reason]", "Kick Members", ["{prefix}kick @member Rule violation"]),
    "timeout": _entry("moderation", "Mute a member for a set time using a Discord timeout.",
                      "<@member> <duration> [reason]", "Moderate Members",
                      ["{prefix}timeout @member 10m Spamming", "{prefix}mute @member 1h"]),
    "untimeout": _entry("moderation", "End a member's timeout early so they can talk again.",
                        "<@member> [reason]", "Moderate Members",
                        ["{prefix}untimeout @member", "{prefix}unmute @member Appeal accepted"]),
    "clear": _entry("moderation", "Bulk delete 1 to 100 recent messages in this channel.",
                    "<amount>", "Manage Messages", ["{prefix}clear 20"]),
    "lock": _entry("moderation", "Stop @everyone from sending messages in a channel.",
                   "[#channel] [duration]", "Manage Channels",
                   ["{prefix}lock #general", "{prefix}lock #general 5m"]),
    "unlock": _entry("moderation", "Let @everyone send messages in a locked channel again.",
                     "[#channel] [duration]", "Manage Channels",
                     ["{prefix}unlock #general", "{prefix}unlock #general 5m"]),
    "cooldown": _entry("moderation", "Check, set or reset a channel's slowmode.",
                       "[#channel] | set [#channel] <duration> | reset [#channel]", "Manage Channels",
                       ["{prefix}cooldown", "{prefix}cooldown set #general 30s",
                        "{prefix}cooldown reset #general"]),
    # Utility
    "prefix": _entry("utility", "Show or change the prefix used for text commands.",
                     "[set <new_prefix>]", "Everyone to view; Administrator to change",
                     ["{prefix}prefix", "{prefix}prefix set ?"]),
    "translate": _entry("utility", "Translate text from one language to another.",
                        "<source> <target> [text]", "Everyone",
                        ["{prefix}tr en ar Hello", "Reply to a message with: {prefix}tr en ar"]),
    "servers": _entry("utility", "Bot owner only: list Boomer's servers and leave one.",
                      permissions="Bot owner", examples=["{prefix}servers"]),
    # Levels
    "rank": _entry("levels", "Show the level, XP and server rank of you or another member.",
                   "[@member]", examples=["{prefix}rank", "{prefix}rank @member"]),
    "leaderboard": _entry("levels", "Show the weekly, monthly or overall XP ranking, 10 per page.",
                          "[weekly|monthly|overall]",
                          examples=["{prefix}leaderboard", "{prefix}lb weekly"]),
    "levels": _entry("levels", "Manage the XP system: turn it on, off or check it.",
                     "[enable|disable|status]", "Everyone to view; Administrator to change",
                     ["{prefix}levels status"]),
    "levels enable": _entry("levels", "Turn on XP earning and level-up messages.",
                            permissions="Administrator", examples=["{prefix}levels enable"]),
    "levels disable": _entry("levels", "Pause XP earning. Saved progress is kept.",
                             permissions="Administrator", examples=["{prefix}levels disable"]),
    "levels status": _entry("levels", "Check whether the XP system is on or off.",
                            examples=["{prefix}levels status"]),
    "levelreward": _entry("levels", "Manage the roles given when members reach a level.",
                          "[add|remove|list]", "Everyone to view; Administrator to change",
                          ["{prefix}levelreward list"]),
    "levelreward add": _entry("levels", "Give a role automatically at a chosen level.",
                              "<level> <@role>", "Administrator",
                              ["{prefix}levelreward add 10 @Veteran"]),
    "levelreward remove": _entry("levels", "Delete one or all role rewards from a level.",
                                 "<level> [@role]", "Administrator",
                                 ["{prefix}levelreward remove 10 @Veteran"]),
    "levelreward list": _entry("levels", "List every level that has a role reward.",
                               examples=["{prefix}levelreward list"]),
    # Music
    "play": _entry("music", "Play a song in your voice channel, or add it to the queue.",
                   "<song or link>", examples=["{prefix}play lofi beats"]),
    "pause": _entry("music", "Pause the current song.",
                   examples=["{prefix}pause"]),
    "resume": _entry("music", "Continue a paused song.",
                   examples=["{prefix}resume"]),
    "skip": _entry("music", "Skip to the next song in the queue.",
                   examples=["{prefix}skip"]),
    "stop": _entry("music", "Clear the queue and leave the voice channel.",
                   examples=["{prefix}stop", "{prefix}leave"]),
    "queue": _entry("music", "Show the song playing now and what comes next.",
                   examples=["{prefix}queue", "{prefix}np"]),
    # General
    "help": _entry("general", "Browse commands by category or look up a single command.",
                   "[category|command]",
                   examples=["{prefix}help", "{prefix}help moderation", "{prefix}help mute"]),
    "hello": _entry("general", "Say hi to Boomer and get a greeting back.", examples=["{prefix}hello"]),
    "ping": _entry("general", "Check how fast Boomer is responding.", examples=["{prefix}ping"]),
    "server": _entry("general", "Show information about this server.",
                     examples=["{prefix}server", "{prefix}serverinfo"]),
    "user": _entry("general", "Show information about you or another user.",
                   "[@user]", examples=["{prefix}user", "{prefix}whois @member"]),
    "info": _entry("general", "Show details about Boomer, this server and uptime.", examples=["{prefix}info"]),
}


def meta(name):
    """Keyword arguments for a command decorator."""
    return COMMANDS[name]
