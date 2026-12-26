"""Single source of truth for every command's category and documentation.

The same description is shown by slash commands, prefix commands and help.
"""

# Categories, in the order the help menu shows them.
CATEGORIES = ("moderation", "utility", "levels", "music", "general")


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
        **({"aliases": list(aliases)} if aliases else {}),
    }


COMMANDS = {
    # Moderation
    "ban": _entry("moderation", "Ban a user and delete their last 24 hours of messages.",
                  "<@user|ID> [reason]", "Ban Members", ["{prefix}ban @member Severe rule violation"]),
    "unban": _entry("moderation", "Lift a ban, using the user's ID.",
                    "<user ID> [reason]", "Ban Members", ["{prefix}unban 123456789012345678 Appeal accepted"]),
    "kick": _entry("moderation", "Kick a member out of the server. They can rejoin with an invite.",
                   "<@member> [reason]", "Kick Members", ["{prefix}kick @member Rule violation"]),
    "timeout": _entry("moderation", "Time out a member for a set time using a Discord timeout.",
                      "<@member> <duration> [reason]", "Moderate Members",
                      ["{prefix}timeout @member 10m Spamming"]),
    "untimeout": _entry("moderation", "End a member's timeout early so they can talk again.",
                        "<@member> [reason]", "Moderate Members",
                        ["{prefix}untimeout @member", "{prefix}untimeout @member Appeal accepted"]),
    "mute": _entry("moderation", "Give a member the Muted role, for a set time or until unmuted.",
                   "<@member> [duration] [reason]", "Moderate Members", ["{prefix}mute @member 10m Spamming"]),
    "unmute": _entry("moderation", "Take the Muted role off a member.",
                     "<@member> [reason]", "Moderate Members", ["{prefix}unmute @member"]),
    "role": _entry("moderation", "Give a role to a member, or take one away.",
                   "add|remove <@member> <role>", "Manage Roles",
                   ["{prefix}role add @member Veteran", "{prefix}role r @member Veteran"]),
    "role add": _entry("moderation", "Give a role to a member.",
                       "<@member> <role>", "Manage Roles", ["{prefix}role a @member Veteran"]),
    "role remove": _entry("moderation", "Take a role from a member.",
                          "<@member> <role>", "Manage Roles", ["{prefix}role r @member Veteran"]),
    "modlog": _entry("moderation", "Choose where moderation logs go and what gets logged.",
                     "[status|set|reset|enable|disable]", "Administrator",
                     ["{prefix}modlog set #logs", "{prefix}modlog disable clear"]),
    "modlog status": _entry("moderation", "Show the log channel and enabled log types.",
                            permissions="Administrator", examples=["{prefix}modlog status"]),
    "modlog set": _entry("moderation", "Set or change the moderation log channel.",
                         "[#channel]", "Administrator", ["{prefix}modlog set #logs"]),
    "modlog reset": _entry("moderation", "Remove the log channel and enable every log type again.",
                           permissions="Administrator", examples=["{prefix}modlog reset"]),
    "modlog enable": _entry("moderation", "Turn on one log type, or all of them.",
                            "<type|all>", "Administrator", ["{prefix}modlog enable ban"]),
    "modlog disable": _entry("moderation", "Turn off one log type, or all of them.",
                             "<type|all>", "Administrator", ["{prefix}modlog disable role"]),
    "clear": _entry("moderation", "Delete 1 to 100 recent messages here. Pinned messages are kept.",
                    "<amount>", "Manage Messages", ["{prefix}clear 20", "{prefix}purge 50"], ["purge"]),
    "lock": _entry("moderation", "Stop @everyone from sending messages in a channel.",
                   "[#channel] [duration]", "Manage Channels",
                   ["{prefix}lock #general", "{prefix}lock #general 5m"]),
    "unlock": _entry("moderation", "Let @everyone send messages in a locked channel again.",
                     "[#channel] [duration]", "Manage Channels",
                     ["{prefix}unlock #general", "{prefix}unlock #general 5m"]),
    "cooldown": _entry("moderation", "Check, set or reset a channel's slowmode.",
                       "[#channel] | set [#channel] <duration> | reset [#channel]", "Manage Channels",
                       ["{prefix}cooldown", "{prefix}cooldown set #general 30s",
                        "{prefix}slowmode reset #general"], ["slowmode"]),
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
