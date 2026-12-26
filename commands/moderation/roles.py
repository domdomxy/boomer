"""Mute and unmute with a Muted role, and give or take any other role."""
import re
import time
from typing import Optional, Union

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.durations import format_duration, parse_duration
from core.modstore import ModStore
from core.ui import reply

from ..catalog import meta
from ..options import duration_suggestions
from .log_embeds import labelled_fields
from .logs import announce, post_log
from .members import NO_REASON, audit_reason

MUTED_ROLE = "Muted"
MAX_MUTE = 365 * 86400
# What the Muted role is denied in every channel.
DENIED = ("send_messages", "send_messages_in_threads", "create_public_threads",
          "create_private_threads", "add_reactions", "speak")


def find_muted_role(guild):
    return discord.utils.find(lambda role: role.name.lower() == MUTED_ROLE.lower(), guild.roles)


async def deny_in(channel, role):
    """Stop the role from talking in one channel. Returns False if Discord refused."""
    overwrite = channel.overwrites_for(role)
    if all(getattr(overwrite, name) is False for name in DENIED):
        return True
    overwrite.update(**{name: False for name in DENIED})
    try:
        await channel.set_permissions(role, overwrite=overwrite, reason="Muted role setup")
    except discord.HTTPException as error:
        print(f"Could not set up the Muted role in {channel.id}: {error}")
        return False
    return True


def role_snapshot(member):
    """The row to save for a member: only roles that can be given back later."""
    roles = [role.id for role in member.roles
             if not role.is_default() and not role.managed
             and role.name.lower() != MUTED_ROLE.lower()]  # mutes are tracked on their own
    return member.guild.id, member.id, member.joined_at.timestamp(), roles


class Duration(commands.Converter):
    """Seconds from text such as 10m. Anything else is left for the reason."""

    async def convert(self, ctx, argument):
        seconds = parse_duration(argument)
        if seconds is None or seconds > MAX_MUTE:
            raise commands.BadArgument("Not a duration.")
        return seconds


def role_problem(ctx, member, role):
    """Why the caller can't give or take this role, or None if they can."""
    is_owner = ctx.author.id == ctx.guild.owner_id
    if role.is_default() or role.managed:
        return "That role is managed by Discord and can't be given or removed."
    if role >= ctx.guild.me.top_role:
        return f"Move my role above {role.mention} first."
    if not is_owner and role >= ctx.author.top_role:
        return "You can only manage roles below your own highest role."
    if not is_owner and member != ctx.author and member.top_role >= ctx.author.top_role:
        return "You can't change the roles of someone ranked equal to or above you."
    return None


class Roles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = ModStore()

    async def cog_load(self):
        self.end_mutes.start()

    async def cog_unload(self):
        self.end_mutes.cancel()

    @tasks.loop(seconds=10)
    async def end_mutes(self):
        for guild_id, user_id in self.store.expired_mutes(time.time()):
            guild = self.bot.get_guild(guild_id)
            if guild is None:
                continue
            member = guild.get_member(user_id)
            role = find_muted_role(guild)
            if member and role in member.roles:
                try:
                    await member.remove_roles(role, reason="Mute expired")
                except discord.HTTPException as error:
                    print(f"Could not unmute {user_id} in {guild_id}: {error}")
                    continue  # keep the record and try again
                await post_log(self.bot, guild, "unmute", "Mute expired",
                               target=member, moderator="Automatic")
            self.store.remove_mute(guild_id, user_id)

    @end_mutes.before_loop
    async def before_end_mutes(self):
        await self.bot.wait_until_ready()

    # ---- Remember roles for !restore

    def remember(self, *members):
        self.store.save_roles(
            [role_snapshot(m) for m in members if not m.bot and m.joined_at is not None])

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            self.remember(*guild.members)

    @commands.Cog.listener()
    async def on_guild_join(self, guild):
        self.remember(*guild.members)

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        """Runs for leaves, kicks and bans."""
        self.remember(member)

    @commands.Cog.listener()
    async def on_member_join(self, member):
        """Leaving and rejoining doesn't clear a mute."""
        self.remember(member)
        role = find_muted_role(member.guild)
        if role and self.store.is_muted(member.guild.id, member.id, time.time()):
            try:
                await member.add_roles(role, reason="Still muted")
            except discord.HTTPException as error:
                print(f"Could not mute {member.id} again: {error}")

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        """Removing the role by hand also ends the mute."""
        if before.roles != after.roles:
            self.remember(after)
        role = find_muted_role(after.guild)
        if role and role in before.roles and role not in after.roles:
            self.store.remove_mute(after.guild.id, after.id)

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        role = find_muted_role(channel.guild)
        if role:
            await deny_in(channel, role)

    # ---- Mute

    @commands.hybrid_command(**meta("mute"))
    @app_commands.default_permissions(moderate_members=True)
    @commands.guild_only()
    @commands.has_guild_permissions(moderate_members=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    @app_commands.describe(member="Member to mute", duration="Optional: how long, e.g. 10m or 2h",
                           reason="Why they are being muted")
    async def mute(self, ctx, member: discord.Member, duration: Optional[Duration] = None,
                   *, reason: str = NO_REASON):
        # "10min" isn't a duration; don't turn a typo into a mute with no end.
        first = reason.split(maxsplit=1)[0]
        if duration is None and re.fullmatch(r"\d+[a-zA-Z]+", first):
            await reply(ctx, "Invalid duration",
                        "Use a duration such as `10m`, `2h` or `1d12h`, up to 365 days.", "warning")
            return
        moderation = self.bot.get_cog("Members")
        if not await moderation.can_act_on(ctx, member, "mute"):
            return
        if member.guild_permissions.administrator:
            await reply(ctx, "Cannot mute this member",
                        "Administrators can't be muted.", "warning")
            return

        # Setting up every channel can take longer than a slash command allows.
        await ctx.defer(ephemeral=True)
        role = find_muted_role(ctx.guild)
        if role is None:
            role = await ctx.guild.create_role(name=MUTED_ROLE, reason="Needed for mute")
        if role >= ctx.guild.me.top_role:
            await reply(ctx, "My role is too low",
                        f"Move my role above {role.mention}.", "error")
            return
        if role in member.roles and duration is None:
            await reply(ctx, "Already muted", f"{member.mention} is already muted.", "warning")
            return

        title = "Mute updated" if role in member.roles else "Member muted"
        failed = [channel for channel in ctx.guild.channels if not await deny_in(channel, role)]
        await member.add_roles(role, reason=audit_reason(ctx, reason))
        until = time.time() + duration if duration else None
        self.store.add_mute(ctx.guild.id, member.id, until)
        details = [f"**Duration:** {format_duration(duration)}\n**Expires:** <t:{int(until)}:R>"
                   if duration else "**Duration:** until unmuted"]
        if failed:
            details.append(f"**Note:** they can still talk in {len(failed)} channel(s) "
                           "that I don't have access to edit.")
        await moderation.report(ctx, title, member, reason, *details)

    @mute.autocomplete("duration")
    async def mute_duration_autocomplete(self, interaction, current: str):
        return await duration_suggestions(interaction, current)

    @commands.hybrid_command(**meta("unmute"))
    @app_commands.default_permissions(moderate_members=True)
    @commands.guild_only()
    @commands.has_guild_permissions(moderate_members=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    @app_commands.describe(member="Member to unmute", reason="Why they are being unmuted")
    async def unmute(self, ctx, member: discord.Member, *, reason: str = NO_REASON):
        moderation = self.bot.get_cog("Members")
        role = find_muted_role(ctx.guild)
        if role is None or role not in member.roles:
            await reply(ctx, "Not muted", f"{member.mention} is not muted.", "warning")
            return
        if await moderation.can_act_on(ctx, member, "unmute"):
            await member.remove_roles(role, reason=audit_reason(ctx, reason))
            self.store.remove_mute(ctx.guild.id, member.id)
            await moderation.report(ctx, "Member unmuted", member, reason)

    # ---- Give and take roles

    @commands.hybrid_group(invoke_without_command=True, **meta("role"))
    @app_commands.default_permissions(manage_roles=True)
    @commands.guild_only()
    @commands.has_guild_permissions(manage_roles=True)
    async def role(self, ctx):
        prefix = self.bot.prefixes.get(ctx.guild)
        await reply(ctx, "Roles",
                    f"**Give a role:** `{prefix}role add @member <role>`\n"
                    f"**Take a role:** `{prefix}role remove @member <role>`", "warning")

    @role.command(name="add", aliases=["a"], **meta("role add"))
    @commands.guild_only()
    @commands.has_guild_permissions(manage_roles=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    @app_commands.describe(member="Member who gets the role", role="Role to give")
    async def role_add(self, ctx, member: discord.Member, *, role: discord.Role):
        await self.change_role(ctx, member, role, adding=True)

    @role.command(name="remove", aliases=["r"], **meta("role remove"))
    @commands.guild_only()
    @commands.has_guild_permissions(manage_roles=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    @app_commands.describe(member="Member who loses the role", role="Role to take")
    async def role_remove(self, ctx, member: discord.Member, *, role: discord.Role):
        await self.change_role(ctx, member, role, adding=False)

    async def change_role(self, ctx, member, role, adding):
        problem = role_problem(ctx, member, role)
        if problem:
            await reply(ctx, "Role not allowed", problem, "error")
            return
        if (role in member.roles) == adding:
            state = "already has" if adding else "doesn't have"
            await reply(ctx, "Nothing to change", f"{member.mention} {state} {role.mention}.", "warning")
            return

        reason = audit_reason(ctx, "role command")
        if adding:
            await member.add_roles(role, reason=reason)
            await announce(ctx, "Role added", f"Gave {role.mention} to {member.mention}.",
                           target=member, fields=[("Role", role.mention)])
        else:
            await member.remove_roles(role, reason=reason)
            await announce(ctx, "Role removed", f"Took {role.mention} from {member.mention}.",
                           target=member, fields=[("Role", role.mention)])

    # ---- Restore roles

    @commands.hybrid_command(**meta("restore"))
    @app_commands.default_permissions(manage_roles=True)
    @commands.guild_only()
    @commands.has_guild_permissions(manage_roles=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    @app_commands.describe(member="Member who gets their old roles back")
    async def restore(self, ctx, member: Union[discord.Member, discord.User]):
        if not isinstance(member, discord.Member):
            await reply(ctx, "Not in the server",
                        f"{member.mention} has to rejoin before I can restore their roles. "
                        "If they're banned, unban them first.", "warning")
            return

        saved = self.store.previous_roles(ctx.guild.id, member.id, member.joined_at.timestamp())
        if not saved:
            await reply(ctx, "Nothing to restore",
                        f"I have no saved roles from before {member.mention} last joined.", "warning")
            return

        missing = [role for role in map(ctx.guild.get_role, saved) if role not in member.roles]
        deleted = missing.count(None)
        to_add, blocked = [], []
        for role in filter(None, missing):
            (blocked if role_problem(ctx, member, role) else to_add).append(role)

        if not to_add and not blocked and not deleted:
            await reply(ctx, "Nothing to change",
                        f"{member.mention} already has all their saved roles.", "warning")
            return

        lines = [f"**Member:** {member.mention}"]
        if to_add:
            await ctx.defer(ephemeral=True)
            await member.add_roles(*to_add, reason=audit_reason(ctx, "restore command"))
            lines.append("**Restored:** " + " ".join(role.mention for role in to_add))
        if blocked:
            lines.append("**Skipped (ranked too high):** " + " ".join(role.mention for role in blocked))
        if deleted:
            lines.append(f"**Skipped:** {deleted} deleted role(s)")

        if to_add:
            await announce(ctx, "Roles restored", "\n".join(lines), target=member,
                           fields=labelled_fields(lines[1:]))
        else:
            await reply(ctx, "No roles restored", "\n".join(lines), "warning")


async def setup(bot):
    await bot.add_cog(Roles(bot))
