"""The moderation log: which channels receive it and which actions are posted."""
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from core.config import SUPPORT_INVITE
from core.modstore import ModStore
from core.ui import reply

from ..catalog import meta
from .log_embeds import build_log

KINDS = ("ban", "softban", "unban", "kick", "timeout", "untimeout", "mute", "unmute",
         "role", "restore", "clear", "lock", "unlock", "cooldown", "blacklist", "unblacklist", "antiraid", "antispam", "lockdown")
Kind = Literal[("all",) + KINDS]
# Punishments go to "public" channels; every other kind goes to "private" ones.
PUBLIC_KINDS = frozenset({"ban", "softban", "unban", "kick", "timeout", "untimeout", "mute", "unmute",
                          "blacklist", "unblacklist"})
Shows = Literal["all", "public", "private"]
MAX_LOG_CHANNELS = 5  # every entry is sent once per channel


def usable(channel, guild):
    allowed = channel.permissions_for(guild.me)
    return (isinstance(channel, discord.TextChannel)
            and allowed.view_channel and allowed.send_messages and allowed.embed_links)


async def post_log(bot, guild, kind, title, *, skip_channel_id=None, **details):
    """Post to the log channels for this kind, if it is on. Never fails the command that called it.

    details are passed to build_log: target, moderator, reason and fields.
    """
    cog = bot.get_cog("ModLog")
    if cog is None:
        return
    if kind in cog.store.disabled_logs(guild.id):
        return
    group = "public" if kind in PUBLIC_KINDS else "private"
    if group == "public":  # punishments never name the staff member
        details.pop("moderator", None)
    message = {"embed": build_log(kind, title, **details)}
    target = details.get("target")
    if target is not None:  # a mention only notifies when it is outside the embed
        message["content"] = f"<@{target.id}>"
        message["allowed_mentions"] = discord.AllowedMentions(
            everyone=False, roles=False, users=[discord.Object(target.id)])
    for channel_id, shows in cog.store.log_targets(guild.id).items():
        if shows not in ("all", group):
            continue
        channel = guild.get_channel(channel_id)
        if channel is None or channel_id == skip_channel_id:
            continue
        try:  # one broken channel must not stop the others
            await channel.send(**message)
        except discord.HTTPException as error:
            print(f"Could not post to the log channel {channel_id}: {error}")


async def post_bot_ban(bot, kind, title, **details):
    """Log a bot blacklist change in the support server only. Never fails the caller."""
    try:
        invite = await bot.fetch_invite(SUPPORT_INVITE)
    except discord.HTTPException as error:
        print(f"Could not find the support server for the blacklist log: {error}")
        return
    guild = invite.guild and bot.get_guild(invite.guild.id)
    if guild:
        await post_log(bot, guild, kind, title, **details)


async def announce(ctx, title, description, *, target=None, reason=None, fields=(), **send_options):
    """Answer a moderation command with description, and log it from the structured details."""
    await reply(ctx, title, description, "success", **send_options)
    kind = (ctx.command.root_parent or ctx.command).name
    # A prefix command typed in the log channel already shows its reply there.
    skip = None if ctx.interaction else ctx.channel.id
    await post_log(ctx.bot, ctx.guild, kind, title, skip_channel_id=skip, target=target,
                   moderator=ctx.author, reason=reason, fields=fields)


class ModLog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = ModStore()

    async def status(self, ctx):
        targets = self.store.log_targets(ctx.guild.id)
        disabled = self.store.disabled_logs(ctx.guild.id)
        on = ", ".join(f"`{kind}`" for kind in KINDS if kind not in disabled) or "None"
        off = ", ".join(f"`{kind}`" for kind in KINDS if kind in disabled) or "None"
        where = "\n".join(f"<#{channel_id}>: {shows}" for channel_id, shows in targets.items()) or "Not set"
        await reply(ctx, "Moderation log", f"**Channels:**\n{where}\n**Enabled:** {on}\n**Disabled:** {off}")

    async def toggle(self, ctx, kind, enabled):
        names = KINDS if kind == "all" else (kind,)
        disabled = self.store.disabled_logs(ctx.guild.id)
        if all((name not in disabled) == enabled for name in names):
            what = "All logs are" if kind == "all" else f"`{kind}` logs are"
            await reply(ctx, "Nothing to change",
                        f"{what} already {'enabled' if enabled else 'disabled'}.", "warning")
            return
        for name in names:
            self.store.set_log_enabled(ctx.guild.id, name, enabled)
        what = "All logs" if kind == "all" else f"`{kind}` logs"
        state = "enabled" if enabled else "disabled"
        await reply(ctx, "Moderation log updated", f"{what} are now **{state}**.", "success")

    @commands.hybrid_group(aliases=["logs"], invoke_without_command=True, **meta("modlog"))
    @app_commands.default_permissions(administrator=True)
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def modlog(self, ctx):
        await self.status(ctx)

    @modlog.command(name="status", **meta("modlog status"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def modlog_status(self, ctx):
        await self.status(ctx)

    async def check_usable(self, ctx, channel):
        if usable(channel, ctx.guild):
            return True
        await reply(ctx, "Can't use that channel",
                    "Pick a text channel where I can view, send messages and embed links.", "warning")
        return False

    @modlog.command(name="set", **meta("modlog set"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    @app_commands.describe(channel="The only channel that receives the logs (defaults to this one)")
    async def modlog_set(self, ctx, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        if not await self.check_usable(ctx, channel):
            return
        if self.store.log_targets(ctx.guild.id) == {channel.id: "all"}:
            await reply(ctx, "Already set", f"Logs already go only to {channel.mention}.", "warning")
            return
        self.store.clear_log_channels(ctx.guild.id)
        self.store.add_log_channel(ctx.guild.id, channel.id)
        await reply(ctx, "Log channel set", f"Moderation logs will go to {channel.mention}.", "success")

    @modlog.command(name="add", **meta("modlog add"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    @app_commands.describe(channel="Log channel to add or change (defaults to this one)",
                           shows="public: bans, kicks, mutes. private: roles, locks, clears. Or all")
    async def modlog_add(self, ctx, channel: Optional[discord.TextChannel] = None, shows: Shows = "all"):
        channel = channel or ctx.channel
        if not await self.check_usable(ctx, channel):
            return
        current = self.store.log_targets(ctx.guild.id)
        if current.get(channel.id) == shows:
            await reply(ctx, "Already set", f"{channel.mention} already shows {shows} logs.", "warning")
        elif channel.id not in current and len(current) >= MAX_LOG_CHANNELS:
            await reply(ctx, "Too many channels",
                        f"You can have up to {MAX_LOG_CHANNELS} log channels.", "warning")
        else:
            self.store.add_log_channel(ctx.guild.id, channel.id, shows)
            await reply(ctx, "Log channel saved",
                        f"{channel.mention} will get **{shows}** logs.", "success")

    @modlog.command(name="remove", **meta("modlog remove"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    @app_commands.describe(channel="Channel that should stop receiving logs (defaults to this one)")
    async def modlog_remove(self, ctx, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        if channel.id not in self.store.log_channels(ctx.guild.id):
            await reply(ctx, "Not a log channel", f"Logs don't go to {channel.mention}.", "warning")
            return
        self.store.remove_log_channel(ctx.guild.id, channel.id)
        left = len(self.store.log_channels(ctx.guild.id))
        await reply(ctx, "Log channel removed",
                    f"{channel.mention} removed. {left} log channel(s) left.", "success")

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        self.store.remove_log_channel(channel.guild.id, channel.id)

    @modlog.command(name="reset", **meta("modlog reset"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def modlog_reset(self, ctx):
        if not self.store.log_channels(ctx.guild.id) and not self.store.disabled_logs(ctx.guild.id):
            await reply(ctx, "Nothing to reset", "The moderation log already has its defaults.", "warning")
            return
        self.store.clear_log_channels(ctx.guild.id)
        for kind in KINDS:
            self.store.set_log_enabled(ctx.guild.id, kind, True)
        await reply(ctx, "Moderation log reset",
                    "Moderation log reset. Logging is off until you set a channel again.", "success")

    @modlog.command(name="enable", **meta("modlog enable"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    @app_commands.describe(kind="Which logs to turn on")
    async def modlog_enable(self, ctx, kind: Kind):
        await self.toggle(ctx, kind, True)

    @modlog.command(name="disable", **meta("modlog disable"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    @app_commands.describe(kind="Which logs to turn off")
    async def modlog_disable(self, ctx, kind: Kind):
        await self.toggle(ctx, kind, False)


async def setup(bot):
    await bot.add_cog(ModLog(bot))
