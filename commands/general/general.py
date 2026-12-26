"""Everyday commands: ping, info, server and user."""
import datetime
import platform
from typing import Union

import discord
from discord import app_commands
from discord.ext import commands

from core.config import SUPPORT_INVITE
from core.ui import bot_name, make_embed, reply

from ..catalog import meta

INVITE_URL = ("https://discord.com/oauth2/authorize?client_id=1586052378145325269"
              "&permissions=8&integration_type=0&scope=bot")

MAX_ROLES_SHOWN = 20


def timestamp(moment):
    """A Discord date that shows both the day and how long ago it was."""
    seconds = int(moment.timestamp())
    return f"<t:{seconds}:D> (<t:{seconds}:R>)"


def role_list(member):
    """The member's roles from highest to lowest, without @everyone."""
    roles = [role.mention for role in reversed(member.roles[1:])]
    hidden = len(roles) - MAX_ROLES_SHOWN
    shown = " ".join(roles[:MAX_ROLES_SHOWN]) or "None"
    return f"{shown} and {hidden} more" if hidden > 0 else shown


class General(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="ping", aliases=["latency"], **meta("ping"))
    async def ping(self, ctx):
        latency = round(self.bot.latency * 1000)
        if latency < 150:
            status = "Excellent"
        elif latency < 300:
            status = "Good"
        else:
            status = "A little slow"

        await reply(
            ctx, "Pong!",
            f"Pong! **Latency:** `{latency} ms` ({status})",
            "success",
        )

    @commands.hybrid_command(name="info", aliases=["about", "botinfo"], **meta("info"))
    async def info(self, ctx):
        user = self.bot.user
        guild = ctx.guild

        uptime = datetime.datetime.now(datetime.timezone.utc) - self.bot.launch_time
        hours, remainder = divmod(uptime.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        embed = make_embed(
            ctx, f"{bot_name(ctx.bot, ctx.guild)} | Bot Information",
            "Moderation, levels, music and utilities for your server.",
            "brand",
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.add_field(
            name="Bot",
            value=(
                f"**Name:** {user.name}\n"
                f"**ID:** `{user.id}`\n"
                f"**Created:** <t:{int(user.created_at.timestamp())}:R>\n"
                f"**Latency:** `{round(self.bot.latency * 1000)} ms`"
            ),
            inline=False,
        )
        embed.add_field(
            name="Server",
            value=(
                f"**Name:** {guild.name if guild else 'Direct Message'}\n"
                f"**Members:** {guild.member_count if guild else 'N/A'}\n"
                f"**Prefix:** `{self.bot.prefixes.get(guild)}`"
            ),
            inline=False,
        )
        embed.add_field(name="Invite", value=f"[Add {bot_name(ctx.bot, ctx.guild)} to your server]({INVITE_URL})", inline=False)
        embed.add_field(name="Support", value=f"[Join the support server]({SUPPORT_INVITE})", inline=False)
        embed.add_field(
            name="Technical",
            value=(
                f"**Library:** discord.py {discord.__version__}\n"
                f"**Python:** {platform.python_version()}\n"
                f"**Uptime:** `{uptime.days}d {hours}h {minutes}m {seconds}s`"
            ),
            inline=False,
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="server", aliases=["serverinfo"], **meta("server"))
    @commands.guild_only()
    async def server(self, ctx):
        guild = ctx.guild
        bots = sum(member.bot for member in guild.members)
        created = int(guild.created_at.timestamp())

        embed = make_embed(ctx, guild.name, guild.description or "Server information", "brand")
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        if guild.banner:
            embed.set_image(url=guild.banner.url)

        embed.add_field(name="Owner", value=f"<@{guild.owner_id}>", inline=True)
        embed.add_field(name="Created", value=f"<t:{created}:D> (<t:{created}:R>)", inline=True)
        embed.add_field(name="Server ID", value=f"`{guild.id}`", inline=True)
        embed.add_field(
            name="Members",
            value=f"**Total:** {guild.member_count}\n**Humans:** {guild.member_count - bots}\n**Bots:** {bots}",
            inline=True,
        )
        embed.add_field(
            name="Channels",
            value=(f"**Text:** {len(guild.text_channels)}\n**Voice:** {len(guild.voice_channels)}\n"
                   f"**Categories:** {len(guild.categories)}"),
            inline=True,
        )
        embed.add_field(
            name="Extras",
            value=(f"**Roles:** {len(guild.roles) - 1}\n**Emojis:** {len(guild.emojis)}\n"
                   f"**Stickers:** {len(guild.stickers)}"),
            inline=True,
        )
        embed.add_field(
            name="Boosts",
            value=f"Level {guild.premium_tier} ({guild.premium_subscription_count} boosts)",
            inline=True,
        )
        embed.add_field(
            name="Verification",
            value=str(guild.verification_level).replace("_", " ").title(),
            inline=True,
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="user", aliases=["userinfo", "whois"], **meta("user"))
    @app_commands.describe(user="User to look up (defaults to you)")
    async def user(self, ctx, user: Union[discord.Member, discord.User] = None):
        user = user or ctx.author
        member = user if isinstance(user, discord.Member) else None

        embed = make_embed(ctx, user.display_name, user.mention, "brand")
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.add_field(name="Username", value=str(user), inline=True)
        embed.add_field(name="User ID", value=f"`{user.id}`", inline=True)
        embed.add_field(name="Type", value="Bot" if user.bot else "Human", inline=True)
        embed.add_field(name="Account created", value=timestamp(user.created_at), inline=False)

        if member:
            if member.joined_at:
                embed.add_field(name="Joined server", value=timestamp(member.joined_at), inline=False)
            if member.premium_since:
                embed.add_field(name="Boosting since", value=timestamp(member.premium_since), inline=False)
            if member.is_timed_out():
                embed.add_field(name="Timed out until", value=timestamp(member.timed_out_until), inline=False)
            embed.add_field(name=f"Roles ({len(member.roles) - 1})", value=role_list(member), inline=False)
        elif ctx.guild:
            embed.add_field(name="Joined server", value="Not a member of this server", inline=False)

        badges = ", ".join(flag.name.replace("_", " ").title() for flag in user.public_flags.all())
        if badges:
            embed.add_field(name="Badges", value=badges, inline=False)

        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(General(bot))
