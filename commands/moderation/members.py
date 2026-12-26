"""Commands that act on members: ban, kick, timeout and untimeout."""
import datetime
import functools
import time
from typing import Union

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.durations import format_duration, parse_duration
from core.modstore import ModStore
from core.ui import build_embed, reply

from ..catalog import meta
from ..options import duration_suggestions
from .logs import announce, post_log

MAX_TIMEOUT = 28 * 86400  # Discord's limit
MAX_TEMP_BAN = 365 * 86400
NO_REASON = "No reason provided"
DM_FAILED = "**DM:** I couldn't message them."


def audit_reason(ctx, reason):
    """Discord rejects audit log reasons longer than 512 characters."""
    return f"{ctx.author} | {reason}"[:512]


class Members(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = ModStore()

    async def cog_load(self):
        self.end_temp_bans.start()

    async def cog_unload(self):
        self.end_temp_bans.cancel()

    @tasks.loop(seconds=10)
    async def end_temp_bans(self):
        for guild_id, user_id, reason in self.store.expired_temp_bans(time.time()):
            guild = self.bot.get_guild(guild_id)
            if guild is None:
                continue
            try:
                await self.lift_temp_ban(guild, user_id, reason)
            except discord.HTTPException as error:  # keep the record and try again
                print(f"Could not lift the temporary ban of {user_id} in {guild_id}: {error}")

    @end_temp_bans.before_loop
    async def before_end_temp_bans(self):
        await self.bot.wait_until_ready()

    async def rejoin_link(self, guild):
        """A single-use invite to a channel everyone can see, or None if the bot can't make one."""
        channels = [guild.rules_channel, guild.system_channel, *guild.text_channels]
        for channel in filter(None, channels):
            if (channel.permissions_for(guild.default_role).view_channel
                    and channel.permissions_for(guild.me).create_instant_invite):
                try:
                    invite = await channel.create_invite(
                        max_age=0, max_uses=1, unique=True, reason="Rejoin link after a temporary ban")
                except discord.HTTPException as error:
                    print(f"Could not create a rejoin link in {guild.id}: {error}")
                    return None
                return invite.url
        return None

    async def lift_temp_ban(self, guild, user_id, reason):
        try:
            entry = await guild.fetch_ban(discord.Object(user_id))
        except discord.NotFound:  # already unbanned
            self.store.remove_temp_ban(guild.id, user_id)
            return
        # A different reason means someone banned them again, so that ban stays.
        if (entry.reason or "").strip() != reason.strip():
            self.store.remove_temp_ban(guild.id, user_id)
            return
        await guild.unban(entry.user, reason="Temporary ban expired")
        self.store.remove_temp_ban(guild.id, user_id)
        link = await self.rejoin_link(guild)
        sent = await self.notify(guild, entry.user, "unbanned", NO_REASON,
                                 extra="Your temporary ban has ended." + (f"\nRejoin: {link}" if link else ""))
        details = "" if sent or entry.user.bot else f"\n{DM_FAILED}"
        await post_log(self.bot, guild, "unban", "Temporary ban expired",
                       f"**Member:** {entry.user.mention}{details}")

    @commands.Cog.listener()
    async def on_member_unban(self, guild, user):
        self.store.remove_temp_ban(guild.id, user.id)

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
            problem = ("My role is too low",
                       "Move my role above the target member's highest role.", "error")
        else:
            return True

        await reply(ctx, *problem)
        return False

    async def notify(self, guild, user, action, reason, length=None, extra=None):
        """DM someone about a ban, kick or unban. Returns the message, or None if it can't be sent."""
        if user.bot:
            return None
        server = discord.utils.escape_markdown(guild.name)
        span = f" for **{length}**" if length else ""
        text = f"You have been {action} from **{server}**{span}."
        if reason != NO_REASON:
            text += f"\n\n**Reason:** {discord.utils.escape_markdown(reason)}"
        if extra:
            text += f"\n\n{extra}"
        embed = build_embed(self.bot, None, f"You were {action}", text,
                            "success" if action == "unbanned" else "error")
        try:
            return await user.send(embed=embed)
        except discord.HTTPException:
            return None

    async def act_and_notify(self, ctx, member, action, reason, act, length=None, extra=None):
        """DM first (it may be impossible afterwards), then act. Returns extra report lines."""
        await ctx.defer(ephemeral=True)
        message = await self.notify(ctx.guild, member, action, reason, length, extra)
        try:
            await act(reason=audit_reason(ctx, reason))
        except discord.HTTPException:
            if message:  # it didn't happen, so take the notice back
                await message.delete()
            raise
        return [] if message or member.bot else [DM_FAILED]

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
                if self.store.temp_ban(ctx.guild.id, member.id):
                    self.store.remove_temp_ban(ctx.guild.id, member.id)
                    await self.report(ctx, "Ban made permanent", member, reason)
                else:
                    await reply(ctx, "Already banned", f"{member.mention} is already banned.", "warning")
                return
            details = await self.act_and_notify(
                ctx, member, "banned", reason, functools.partial(ctx.guild.ban, member))
            await self.report(ctx, "Member banned", member, reason, *details)

    @commands.hybrid_command(**meta("softban"))
    @app_commands.default_permissions(ban_members=True)
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.describe(member="Member to ban", duration="How long, e.g. 1h, 7d or 30d (max 365d)",
                           reason="Why they are being banned")
    async def softban(self, ctx, member: Union[discord.Member, discord.User], duration: str, *,
                      reason: str = NO_REASON):
        if not await self.can_act_on(ctx, member, "ban"):
            return
        seconds = parse_duration(duration)
        if seconds is None or seconds > MAX_TEMP_BAN:
            await reply(ctx, "Invalid duration", "Use a duration such as `1h`, `7d` or `30d`, up to 365 days.",
                        "warning")
            return

        length = format_duration(seconds)
        until = time.time() + seconds
        ends = f"**Ends:** <t:{int(until)}:F>"
        try:
            await ctx.guild.fetch_ban(member)
        except discord.NotFound:
            pass
        else:
            current = self.store.temp_ban(ctx.guild.id, member.id)
            if current is None:
                await reply(ctx, "Already banned",
                            f"{member.mention} is already banned permanently. Unban them first.", "warning")
                return
            self.store.add_temp_ban(ctx.guild.id, member.id, until, current[1])
            await ctx.defer()
            await self.notify(ctx.guild, member, "banned", reason, length,  # may not be deliverable
                              f"The ban now ends <t:{int(until)}:F>.")
            await self.report(ctx, "Ban duration updated", member, reason, f"**Duration:** {length}", ends)
            return

        await ctx.defer()
        extra = f"The ban ends <t:{int(until)}:F> (<t:{int(until)}:R>)."
        link = None if member.bot else await self.rejoin_link(ctx.guild)
        if link:
            extra += f"\nAfter that, you can rejoin with this link: {link}"
        details = await self.act_and_notify(
            ctx, member, "banned", reason, functools.partial(ctx.guild.ban, member), length, extra)
        self.store.add_temp_ban(ctx.guild.id, member.id, until, audit_reason(ctx, reason))
        await self.report(ctx, "Member temporarily banned", member, reason,
                          f"**Duration:** {length}", ends, *details)

    @softban.autocomplete("duration")
    async def softban_duration_autocomplete(self, interaction, current: str):
        return await duration_suggestions(interaction, current)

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
        await ctx.defer(ephemeral=True)
        sent = await self.notify(ctx.guild, user, "unbanned", reason)
        await self.report(ctx, "Member unbanned", user, reason, *([] if sent or user.bot else [DM_FAILED]))

    @commands.hybrid_command(**meta("kick"))
    @app_commands.default_permissions(kick_members=True)
    @commands.guild_only()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    @app_commands.describe(member="Member to kick", reason="Why they are being kicked")
    async def kick(self, ctx, member: discord.Member, *, reason: str = NO_REASON):
        if await self.can_act_on(ctx, member, "kick"):
            details = await self.act_and_notify(ctx, member, "kicked", reason, member.kick)
            await self.report(ctx, "Member kicked", member, reason, *details)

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
