"""Commands that act on channels: clear, lock, unlock and cooldown."""
import asyncio
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from core.durations import format_duration, parse_duration
from core.ui import build_embed, reply

from ..catalog import meta
from ..options import duration_suggestions, slowmode_suggestions

MAX_SLOWMODE = 6 * 3600  # Discord's limit


class Channels(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Temporary lock/unlock timers, and the permission to restore afterwards.
        self.restore_tasks = {}
        self.original_permissions = {}

    def cog_unload(self):
        for task in self.restore_tasks.values():
            task.cancel()

    # ---- Permission handling

    def cancel_timer(self, channel_id):
        task = self.restore_tasks.pop(channel_id, None)
        if task:
            task.cancel()

    async def set_send_permission(self, channel, allowed, reason):
        """Set whether @everyone can send messages (None removes the override)."""
        role = channel.guild.default_role
        overwrite = channel.overwrites_for(role)
        overwrite.send_messages = allowed
        await channel.set_permissions(role, overwrite=overwrite, reason=reason)

    async def change_temporarily(self, channel, allowed, seconds):
        current = channel.overwrites_for(channel.guild.default_role).send_messages
        # Keep the value from before the first temporary change if timers overlap.
        original = self.original_permissions.setdefault(channel.id, current)
        await self.set_send_permission(channel, allowed, "Temporary channel permission change")
        self.cancel_timer(channel.id)
        self.restore_tasks[channel.id] = asyncio.create_task(self.restore_later(channel, seconds, original))

    async def restore_later(self, channel, seconds, original):
        await asyncio.sleep(seconds)
        try:
            await self.set_send_permission(channel, original, "Temporary channel permission expired")
            state = "locked" if original is False else "unlocked"
            await channel.send(embed=build_embed(
                self.bot, channel.guild, "Temporary channel change expired",
                f"{channel.mention} has been **{state}** again. Its previous permission setting has been restored.",
            ))
        except discord.HTTPException as error:
            print(f"Could not restore permissions in {channel.id}: {error}")
        finally:
            if self.restore_tasks.get(channel.id) is asyncio.current_task():
                del self.restore_tasks[channel.id]
                self.original_permissions.pop(channel.id, None)

    async def apply_lock(self, ctx, channel, duration, locking):
        """Shared logic of lock and unlock."""
        channel = channel or ctx.channel
        verb = "lock" if locking else "unlock"
        allowed = False if locking else None

        if duration:
            seconds = parse_duration(duration)
            if seconds is None:
                await reply(
                    ctx, "Invalid duration",
                    "Use a duration such as `30s`, `10m`, `2h` or `1d`.\n"
                    f"Example: `{self.bot.prefixes.get(ctx.guild)}{verb} #general 5m`",
                    "warning",
                )
                return
            # A temporary unlock explicitly allows messages until it expires.
            await self.change_temporarily(channel, False if locking else True, seconds)
            await reply(
                ctx, f"Channel {verb}ed temporarily",
                f"**Channel:** {channel.mention}\n**Duration:** {format_duration(seconds)}\n"
                "The previous permission setting will be restored automatically.",
                "success",
            )
            return

        self.cancel_timer(channel.id)
        self.original_permissions.pop(channel.id, None)
        await self.set_send_permission(channel, allowed, f"Channel {verb}ed by {ctx.author}")
        outcome = ("@everyone can no longer send messages." if locking
                   else "The @everyone send-message restriction has been removed.")
        await reply(ctx, f"Channel {verb}ed", f"{channel.mention} has been {verb}ed. {outcome}", "success")

    # ---- Commands

    @commands.hybrid_command(**meta("clear"))
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True)
    @app_commands.describe(amount="Number of messages to delete (1-100)")
    async def clear(self, ctx, amount: int):
        if not 1 <= amount <= 100:
            await reply(
                ctx, "Invalid message amount",
                f"Choose a number between **1 and 100**.\nExample: `{self.bot.prefixes.get(ctx.guild)}clear 25`",
                "warning",
            )
            return

        # Purging can take longer than the 3 seconds Discord gives slash commands.
        await ctx.defer(ephemeral=True)
        # A prefix command adds its own message to the channel; a slash command does not.
        own_message = 0 if ctx.interaction else 1
        deleted = await ctx.channel.purge(limit=amount + own_message)
        await reply(
            ctx, "Messages cleared",
            f"Successfully deleted **{max(0, len(deleted) - own_message)} message(s)** from {ctx.channel.mention}.",
            "success", delete_after=6,
        )

    @commands.hybrid_command(**meta("lock"))
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @app_commands.describe(channel="Channel to lock (defaults to this one)",
                           duration="Optional: how long, e.g. 10m or 2h")
    async def lock(self, ctx, channel: Optional[discord.TextChannel] = None, duration: str = None):
        await self.apply_lock(ctx, channel, duration, locking=True)

    @commands.hybrid_command(**meta("unlock"))
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @app_commands.describe(channel="Channel to unlock (defaults to this one)",
                           duration="Optional: how long, e.g. 10m or 2h")
    async def unlock(self, ctx, channel: Optional[discord.TextChannel] = None, duration: str = None):
        await self.apply_lock(ctx, channel, duration, locking=False)

    @lock.autocomplete("duration")
    @unlock.autocomplete("duration")
    async def lock_duration_autocomplete(self, interaction, current: str):
        return await duration_suggestions(interaction, current)

    @commands.hybrid_command(**meta("cooldown"))
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @app_commands.describe(action="What to do with slowmode", channel="Channel to edit (defaults to this one)",
                           duration="Slowmode duration for set, such as 30s or 5m")
    async def cooldown(self, ctx, action: Optional[Literal["status", "set", "reset"]] = "status",
                       channel: Optional[discord.TextChannel] = None, duration: str = None):
        channel = channel or ctx.channel
        seconds = parse_duration(duration) if duration else None

        if action == "status" and duration is None:
            delay = channel.slowmode_delay
            current = format_duration(delay) if delay else "Disabled"
            await reply(ctx, "Slowmode status",
                        f"**Channel:** {channel.mention}\n**Current slowmode:** {current}")
        elif action == "reset" and duration is None:
            await channel.edit(slowmode_delay=0)
            await reply(ctx, "Slowmode disabled", f"Slowmode has been disabled in {channel.mention}.", "success")
        elif action == "set" and seconds and seconds <= MAX_SLOWMODE:
            await channel.edit(slowmode_delay=seconds)
            await reply(ctx, "Slowmode updated",
                        f"**Channel:** {channel.mention}\n**New slowmode:** {format_duration(seconds)}", "success")
        else:
            prefix = self.bot.prefixes.get(ctx.guild)
            await reply(
                ctx, "Incorrect command usage",
                f"**Check slowmode:** `{prefix}cooldown [#channel]`\n"
                f"**Set slowmode:** `{prefix}cooldown set [#channel] 30s` (1 second to 6 hours)\n"
                f"**Reset slowmode:** `{prefix}cooldown reset [#channel]`",
                "warning",
            )

    @cooldown.autocomplete("duration")
    async def cooldown_duration_autocomplete(self, interaction, current: str):
        return await slowmode_suggestions(interaction, current)


async def setup(bot):
    await bot.add_cog(Channels(bot))
