"""Tell a server or user about the blacklist: added (with where to appeal) or removed."""
import discord

from core.config import SUPPORT_INVITE
from core.ui import bot_name, build_embed

from ..general.welcome import welcome_channel

APPEAL = f"If you think this is a mistake, join our server:\n{SUPPORT_INVITE}"


def reason_line(reason):
    return f"**Reason:** {discord.utils.escape_markdown(reason)}\n\n" if reason else ""


async def notify_server(bot, guild):
    """Post in the server before leaving. Never stops the bot from leaving."""
    channel = welcome_channel(guild)
    if channel is None:
        return
    reason = bot.blacklist.entries.get(guild.id, ("server", ""))[1]
    embed = build_embed(
        bot, guild, "Server blacklisted",
        f"This server has been blacklisted from {bot_name(bot, guild)}, so I'm leaving.\n\n{reason_line(reason)}{APPEAL}", "error")
    try:
        await channel.send(embed=embed)
    except discord.HTTPException as error:
        print(f"Could not send the blacklist notice in {guild.id}: {error}")


async def send_dm(bot, user_id, embed):
    """Returns False if Discord wouldn't deliver it."""
    try:
        user = bot.get_user(user_id) or await bot.fetch_user(user_id)
        await user.send(embed=embed)
    except discord.HTTPException as error:
        print(f"Could not DM user {user_id} about the blacklist: {error}")
        return False
    return True


async def notify_unblocked(bot, user_id):
    embed = build_embed(
        bot, None, "Removed from the blacklist",
        f"You can use {bot_name(bot)} again.", "success")
    return await send_dm(bot, user_id, embed)


async def notify_user(bot, user_id):
    """DM the user. Returns False if Discord wouldn't deliver it."""
    reason = bot.blacklist.entries.get(user_id, ("user", ""))[1]
    embed = build_embed(
        bot, None, "You have been blacklisted",
        f"You can no longer use {bot_name(bot)}.\n\n{reason_line(reason)}{APPEAL}", "error")
    return await send_dm(bot, user_id, embed)
