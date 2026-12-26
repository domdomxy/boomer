"""Commands that act on members: ban, kick, timeout and untimeout."""
import datetime
from typing import Union

import discord
from discord import app_commands
from discord.ext import commands

from core.durations import format_duration, parse_duration
from core.ui import reply

from ..catalog import meta
from ..options import duration_suggestions
from .logs import announce

MAX_TIMEOUT = 28 * 86400  # Discord's limit
NO_REASON = "No reason provided"


def audit_reason(ctx, reason):
    """Discord rejects audit log reasons longer than 512 characters."""
    return f"{ctx.author} | {reason}"[:512]


class Members(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def can_act_on(self, ctx, member, action):
        """Check that the action is allowed, and explain why when it isn't."""
        if member.id == ctx.author.id:
            problem = ("Action not allowed", f"You cannot {action} yourself.", "warning")
        elif member.id == self.bot.user.id:
            problem = ("Action not allowed", f"I cannot {action} myself.", "warning")
        elif member.id == ctx.guild.owner_id:
            problem = ("Action not allowed", "The server owner can't be targeted.", "error")
        elif not isinstance(member, discord.Member):  # not in the server, so no roles
            return True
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
        await announce(ctx, title, "\n".join(lines))

    @commands.hybrid_command(**meta("ban"))
    @app_commands.default_permissions(ban_members=True)
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.describe(member="Member to ban", reason="Why they are being banned")
    async def ban(self, ctx, member: Union[discord.Member, discord.User], *, reason: str = NO_REASON):
        if await self.can_act_on(ctx, member, "ban"):
            try:
                await ctx.guild.fetch_ban(member)
            except discord.NotFound:
                pass
            else:
                await reply(ctx, "Already banned", f"{member.mention} is already banned.", "warning")
                return
            await ctx.guild.ban(member, reason=audit_reason(ctx, reason))
            await self.report(ctx, "Member banned", member, reason)

    @commands.hybrid_command(**meta("unban"))
    @app_commands.default_permissions(ban_members=True)
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.describe(user="User ID of the banned person", reason="Why they are being unbanned")
    async def unban(self, ctx, user: discord.User, *, reason: str = NO_REASON):
        try:
            await ctx.guild.unban(user, reason=audit_reason(ctx, reason))
        except discord.NotFound:
            await reply(ctx, "Not banned", f"{user.mention} is not banned from this server.", "warning")
            return
        await self.report(ctx, "Member unbanned", user, reason)

    @commands.hybrid_command(**meta("kick"))
    @app_commands.default_permissions(kick_members=True)
    @commands.guild_only()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    @app_commands.describe(member="Member to kick", reason="Why they are being kicked")
    async def kick(self, ctx, member: discord.Member, *, reason: str = NO_REASON):
        if await self.can_act_on(ctx, member, "kick"):
            await member.kick(reason=audit_reason(ctx, reason))
            await self.report(ctx, "Member kicked", member, reason)

    @commands.hybrid_command(name="timeout", **meta("timeout"))
    @app_commands.default_permissions(moderate_members=True)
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

        title = "Timeout updated" if member.is_timed_out() else "Member timed out"
        length = datetime.timedelta(seconds=seconds)
        await member.timeout(length, reason=audit_reason(ctx, reason))
        expires = int((discord.utils.utcnow() + length).timestamp())
        await self.report(ctx, title, member, reason,
                          f"**Duration:** {format_duration(seconds)}", f"**Expires:** <t:{expires}:F>")

    @timeout_member.autocomplete("duration")
    async def timeout_duration_autocomplete(self, interaction, current: str):
        return await duration_suggestions(interaction, current)

    @commands.hybrid_command(name="untimeout", **meta("untimeout"))
    @app_commands.default_permissions(moderate_members=True)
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
            await member.timeout(None, reason=audit_reason(ctx, reason))
            await self.report(ctx, "Timeout removed", member, reason)


async def setup(bot):
    await bot.add_cog(Members(bot))
