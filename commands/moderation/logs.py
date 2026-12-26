"""The moderation log channel: where it is and which actions are posted there."""
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core.modstore import ModStore
from core.ui import build_embed, reply

from ..catalog import meta

KINDS = ("ban", "softban", "unban", "kick", "timeout", "untimeout", "mute", "unmute",
         "role", "restore", "clear", "lock", "unlock", "cooldown")
Kind = Literal[("all",) + KINDS]


async def post_log(bot, guild, kind, title, description, skip_channel_id=None):
    """Post to the log channel if this kind is on. Never fails the command that called it."""
    cog = bot.get_cog("ModLog")
    if cog is None:
        return
    channel_id = cog.store.log_channel(guild.id)
    if channel_id in (None, skip_channel_id) or kind in cog.store.disabled_logs(guild.id):
        return
    channel = guild.get_channel(channel_id)
    if channel is None:
        return
    try:
        await channel.send(embed=build_embed(bot, guild, title, description, "brand"))
    except discord.HTTPException as error:
        print(f"Could not post to the log channel {channel_id}: {error}")


async def announce(ctx, title, description, **send_options):
    """Answer a moderation command and copy it to the log channel."""
    await reply(ctx, title, description, "success", **send_options)
    if "**Moderator:**" not in description:
        description += f"\n**Moderator:** {ctx.author.mention}"
    kind = (ctx.command.root_parent or ctx.command).name
    # A prefix command typed in the log channel already shows its reply there.
    skip = None if ctx.interaction else ctx.channel.id
    await post_log(ctx.bot, ctx.guild, kind, title, description, skip)


class ModLog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = ModStore()

    async def status(self, ctx):
        channel_id = self.store.log_channel(ctx.guild.id)
        disabled = self.store.disabled_logs(ctx.guild.id)
        on = ", ".join(f"`{kind}`" for kind in KINDS if kind not in disabled) or "None"
        off = ", ".join(f"`{kind}`" for kind in KINDS if kind in disabled) or "None"
        where = f"<#{channel_id}>" if channel_id else "Not set"
        await reply(ctx, "Moderation log", f"**Channel:** {where}\n**Enabled:** {on}\n**Disabled:** {off}")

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

    @modlog.command(name="set", **meta("modlog set"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    @app_commands.describe(channel="Channel that receives the logs (defaults to this one)")
    async def modlog_set(self, ctx, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        allowed = channel.permissions_for(ctx.guild.me)
        if not (isinstance(channel, discord.TextChannel)
                and allowed.view_channel and allowed.send_messages and allowed.embed_links):
            await reply(ctx, "Can't use that channel",
                        "Pick a text channel where I can view, send messages and embed links.", "warning")
            return
        if self.store.log_channel(ctx.guild.id) == channel.id:
            await reply(ctx, "Already set", f"Logs already go to {channel.mention}.", "warning")
            return
        self.store.set_log_channel(ctx.guild.id, channel.id)
        await reply(ctx, "Log channel set", f"Moderation logs will go to {channel.mention}.", "success")

    @modlog.command(name="reset", **meta("modlog reset"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def modlog_reset(self, ctx):
        if self.store.log_channel(ctx.guild.id) is None and not self.store.disabled_logs(ctx.guild.id):
            await reply(ctx, "Nothing to reset", "The moderation log already has its defaults.", "warning")
            return
        self.store.set_log_channel(ctx.guild.id, None)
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
