"""Commands that act on members: ban, kick, timeout and untimeout."""
import datetime

import discord
from discord import app_commands
from discord.ext import commands

from core.durations import format_duration, parse_duration
from core.ui import reply

from ..catalog import meta
from ..options import duration_suggestions

MAX_TIMEOUT = 28 * 86400  # Discord's limit
NO_REASON = "No reason provided"


class Members(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def can_act_on(self, ctx, member, action):
        """Check that the action is allowed, and explain why when it isn't."""
        if member.id == ctx.author.id:
            problem = ("Action not allowed", f"You cannot {action} yourself.", "warning")
        elif member.id == self.bot.user.id:
            problem = ("Action not allowed", f"I cannot {action} myself.", "warning")
        elif member.top_role >= ctx.author.top_role and ctx.guild.owner_id != ctx.author.id:
            problem = ("Role hierarchy restriction",
                       f"You cannot {action} a member whose highest role is equal to or higher than yours.",
                       "error")
        elif member.top_role >= ctx.guild.me.top_role:
            problem = ("Boomer role is too low",
                       "Move Boomer's role above the target member's highest role.", "error")
        else:
            return True

        await reply(ctx, *problem)
        return False

    async def report(self, ctx, title, member, reason, *details):
        """Confirm a moderation action."""
        lines = [f"**Member:** {member.mention}", *details,
                 f"**Moderator:** {ctx.author.mention}", f"**Reason:** {reason}"]
        await reply(ctx, title, "\n".join(lines), "success")

    @commands.hybrid_command(**meta("ban"))
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.describe(member="Member to ban", reason="Why they are being banned")
    async def ban(self, ctx, member: discord.Member, *, reason: str = NO_REASON):
        if await self.can_act_on(ctx, member, "ban"):
            await member.ban(reason=f"{ctx.author} | {reason}")
            await self.report(ctx, "Member banned", member, reason)

    @commands.hybrid_command(**meta("kick"))
    @commands.guild_only()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    @app_commands.describe(member="Member to kick", reason="Why they are being kicked")
    async def kick(self, ctx, member: discord.Member, *, reason: str = NO_REASON):
        if await self.can_act_on(ctx, member, "kick"):
            await member.kick(reason=f"{ctx.author} | {reason}")
            await self.report(ctx, "Member kicked", member, reason)

    @commands.hybrid_command(name="timeout", aliases=["mute"], **meta("timeout"))
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @app_commands.describe(member="Member to time out", duration="How long, e.g. 10m, 2h or 1d (max 28d)",
                           reason="Why they are being timed out")
    async def timeout_member(self, ctx, member: discord.Member, duration: str, *, reason: str = NO_REASON):
        if not await self.can_act_on(ctx, member, "timeout"):
            return
        if member.guild_permissions.administrator:
            await reply(ctx, "Cannot timeout this member",
                        "Discord does not allow server timeouts on administrators.", "warning")
            return

        seconds = parse_duration(duration)
        if seconds is None or seconds > MAX_TIMEOUT:
            await reply(
                ctx, "Invalid timeout duration",
                "Use a duration such as `10s`, `5m`, `2h` or `1d`.\nMaximum duration: **28 days**.\n\n"
                f"**Example:** `{self.bot.prefixes.get(ctx.guild)}timeout @member 10m Spamming`",
                "warning",
            )
            return

        length = datetime.timedelta(seconds=seconds)
        await member.timeout(length, reason=f"{ctx.author} | {reason}")
        expires = int((discord.utils.utcnow() + length).timestamp())
        await self.report(ctx, "Member timed out", member, reason,
                          f"**Duration:** {format_duration(seconds)}", f"**Expires:** <t:{expires}:F>")

    @timeout_member.autocomplete("duration")
    async def timeout_duration_autocomplete(self, interaction, current: str):
        return await duration_suggestions(interaction, current)

    @commands.hybrid_command(name="untimeout", aliases=["unmute"], **meta("untimeout"))
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @app_commands.describe(member="Member whose timeout you want to end", reason="Why the timeout is being removed")
    async def untimeout_member(self, ctx, member: discord.Member, *, reason: str = NO_REASON):
        if not member.is_timed_out():
            await reply(ctx, "Member is not timed out",
                        f"{member.mention} does not currently have an active timeout.", "warning")
            return
        if await self.can_act_on(ctx, member, "untimeout"):
            await member.timeout(None, reason=f"{ctx.author} | {reason}")
            await self.report(ctx, "Timeout removed", member, reason)


async def setup(bot):
    await bot.add_cog(Members(bot))
