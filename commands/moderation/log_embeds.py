"""The layout of moderation log entries.

Every entry reads the same way: what happened (heading and colour), who it happened to,
the facts in columns, then the reason. Nothing about the bot or the server, which the
reader already knows.
"""
import re

import discord

NO_REASON = "No reason provided"
RED, ORANGE, YELLOW, GREEN, BLUE, GREY = 0xE74C3C, 0xE67E22, 0xF1C40F, 0x2ECC71, 0x5865F2, 0x95A5A6
COLORS = {
    "ban": RED, "softban": RED, "unban": GREEN, "kick": ORANGE, "timeout": ORANGE,
    "untimeout": GREEN, "mute": ORANGE, "unmute": GREEN, "role": BLUE, "restore": BLUE,
    "clear": GREY, "lock": YELLOW, "unlock": GREEN, "cooldown": GREY,
    "blacklist": RED, "unblacklist": GREEN, "antiraid": BLUE, "antispam": ORANGE, "lockdown": RED,
}
WITH_REASON = frozenset({"ban", "softban", "unban", "kick", "timeout", "untimeout", "mute", "unmute",
                         "blacklist"})
LABELLED = re.compile(r"\*\*(.+?):\*\* (.+)")


def labelled_fields(lines):
    """("Duration", "7d") from "**Duration:** 7d". Other lines are only for the command reply."""
    matches = (LABELLED.fullmatch(line) for line in lines)
    return [(match[1], match[2]) for match in matches if match and match[1] != "DM"]


def build_log(kind, title, *, target=None, moderator=None, reason=None, fields=()):
    """target is a user or member (or just an object with an id); fields are (name, value)."""
    embed = discord.Embed(color=COLORS[kind], timestamp=discord.utils.utcnow())
    # The author line is the only place Discord puts a picture to the left of a heading.
    avatar = getattr(target, "display_avatar", None)
    embed.set_author(name=title, icon_url=avatar.url if avatar else None)
    if target is not None:
        name = f" ({discord.utils.escape_markdown(str(target))})" if hasattr(target, "name") else ""
        embed.add_field(name="User", value=f"<@{target.id}>{name}", inline=False)
        embed.set_footer(text=f"User ID: {target.id}")
    if moderator is not None:
        embed.add_field(name="Moderator", value=getattr(moderator, "mention", moderator))
    for name, value in fields:
        embed.add_field(name=name, value=str(value)[:1024])
    # Actions that take a reason always show the field, so every entry reads the same.
    if reason or kind in WITH_REASON:
        embed.add_field(name="Reason", value=(reason or NO_REASON)[:1024], inline=False)
    return embed
