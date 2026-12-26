"""Anti-raid (kick very new accounts) and server-wide lockdown."""
import asyncio
import datetime
from collections import defaultdict

import discord
from discord import app_commands
from discord.ext import commands

from core.durations import format_duration, parse_duration
from core.raidstore import RaidStore
from core.ui import reply

from ..catalog import meta
from .lockdown import is_public, plan_lock, plan_unlock
from .logs import announce, post_log

DEFAULT_AGE = "7d"
MAX_AGE = 365 * 86400


class Raid(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = RaidStore()
        self.locks = defaultdict(asyncio.Lock)  # one lockdown change per server at a time

    # ---- Anti-raid

    @commands.Cog.listener()
    async def on_member_join(self, member):
        min_age = self.store.min_age(member.guild.id)
        if min_age is None or member.bot:  # bots are added by an administrator
            return
        if discord.utils.utcnow() - member.created_at >= datetime.timedelta(seconds=min_age):
            return
        reason = f"Anti-raid: account younger than {format_duration(min_age)}"
        try:
            message = await member.send(
                f"You were kicked from **{discord.utils.escape_markdown(member.guild.name)}** because your "
                f"account is too new. You can join once it is {format_duration(min_age)} old.")
        except discord.HTTPException:
            message = None
        try:
            await member.kick(reason=reason)
        except discord.HTTPException as error:
            print(f"Anti-raid could not kick {member.id} in {member.guild.id}: {error}")
            if message:  # it didn't happen, so take the notice back
                await message.delete()
            return
        await post_log(self.bot, member.guild, "kick", "Member kicked", target=member, reason=reason)

    async def show_antiraid(self, ctx):
        min_age = self.store.min_age(ctx.guild.id)
        text = "Anti-raid is **off**." if min_age is None else (
            f"Anti-raid is **on**: accounts younger than {format_duration(min_age)} are kicked when they join.")
        await reply(ctx, "Anti-raid", text)

    @commands.hybrid_group(fallback="status", invoke_without_command=True, **meta("antiraid"))
    @app_commands.default_permissions(manage_guild=True)
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def antiraid(self, ctx):
        await self.show_antiraid(ctx)

    @antiraid.command(name="on", **meta("antiraid on"))
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    @commands.bot_has_guild_permissions(kick_members=True)
    @app_commands.describe(age="Minimum account age, such as 12h, 7d or 30d")
    async def antiraid_on(self, ctx, age: str = DEFAULT_AGE):
        seconds = parse_duration(age)
        if seconds is None or seconds > MAX_AGE:
            await reply(ctx, "Invalid age", "Use an age such as `12h`, `7d` or `30d`, up to 365 days.", "warning")
            return
        self.store.set_min_age(ctx.guild.id, seconds)
        await announce(ctx, "Anti-raid enabled",
                       f"Accounts younger than {format_duration(seconds)} will be kicked when they join.",
                       fields=[("Minimum account age", format_duration(seconds))])

    @antiraid.command(name="off", **meta("antiraid off"))
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def antiraid_off(self, ctx):
        if self.store.min_age(ctx.guild.id) is None:
            await reply(ctx, "Already off", "Anti-raid is already off.", "warning")
            return
        self.store.set_min_age(ctx.guild.id, None)
        await announce(ctx, "Anti-raid disabled", "Anti-raid is now off.")

    # ---- Lockdown

    @commands.hybrid_group(fallback="start", invoke_without_command=True, **meta("lockdown"))
    @app_commands.default_permissions(administrator=True)
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    @app_commands.describe(reason="Why the server is being locked")
    async def lockdown(self, ctx, *, reason: str = None):
        async with self.locks[ctx.guild.id]:
            if self.store.locked_channels(ctx.guild.id):
                await reply(ctx, "Already locked", f"The server is already locked down. Use "
                            f"`{self.bot.prefixes.get(ctx.guild)}lockdown end`.", "warning")
                return
            await ctx.defer()
            locked, failed = 0, 0
            for channel in ctx.guild.channels:
                if isinstance(channel, discord.CategoryChannel) or not is_public(channel):
                    continue
                overwrites, changes = plan_lock(channel)
                if not changes:
                    continue
                # Save first: if the bot stops halfway, "lockdown end" still knows what to undo.
                self.store.save_channel(ctx.guild.id, channel.id, changes)
                try:
                    await channel.edit(overwrites=overwrites, reason=f"Lockdown by {ctx.author}")
                    locked += 1
                except discord.HTTPException as error:
                    self.store.forget_channel(ctx.guild.id, channel.id)
                    print(f"Lockdown failed in {channel.id}: {error}")
                    failed += 1
        note = f" I couldn't lock {failed}; check my permissions." if failed else ""
        if not locked:
            await reply(ctx, "Nothing locked", f"No channels were locked.{note}", "warning")
            return
        await announce(ctx, "Server locked down", f"The server is locked down ({locked} channels).{note}",
                       reason=reason, fields=[("Channels", locked)])

    @lockdown.command(name="end", **meta("lockdown end"))
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def lockdown_end(self, ctx):
        async with self.locks[ctx.guild.id]:
            saved = self.store.locked_channels(ctx.guild.id)
            if not saved:
                await reply(ctx, "Not locked", "The server isn't locked down.", "warning")
                return
            await ctx.defer()
            restored, failed = 0, 0
            for channel_id, changes in saved.items():
                channel = ctx.guild.get_channel(channel_id)
                if channel is None:  # deleted during the lockdown
                    self.store.forget_channel(ctx.guild.id, channel_id)
                    continue
                try:
                    await channel.edit(overwrites=plan_unlock(channel, changes),
                                       reason=f"Lockdown ended by {ctx.author}")
                except discord.HTTPException as error:
                    print(f"Could not unlock {channel_id}: {error}")
                    failed += 1
                    continue  # keep the record so it can be retried
                self.store.forget_channel(ctx.guild.id, channel_id)
                restored += 1
        note = f" {failed} failed; fix my permissions and run it again." if failed else ""
        await announce(ctx, "Lockdown ended", f"The lockdown is over ({restored} channels restored).{note}",
                       fields=[("Channels", restored)])


async def setup(bot):
    await bot.add_cog(Raid(bot))
