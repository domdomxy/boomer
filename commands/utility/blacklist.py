"""Bot owner only: block users and servers from using the bot."""
import re

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import reply

from ..catalog import meta
from ..moderation.logs import post_bot_ban
from .blacklist_notice import notify_server, notify_unblocked, notify_user
from .blacklist_view import BlacklistView


def parse_id(text):
    """A raw ID or a user mention."""
    match = re.fullmatch(r"<@!?(\d{15,20})>|(\d{15,20})", text.strip())
    return int(match[1] or match[2]) if match else None


class Blacklisting(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def leave(self, guild):
        await notify_server(self.bot, guild)
        try:
            await guild.leave()
        except discord.HTTPException as error:
            print(f"Could not leave blacklisted server {guild.id}: {error}")

    @commands.Cog.listener()
    async def on_guild_join(self, guild):
        if self.bot.blacklist.blocks(guild=guild):
            await self.leave(guild)

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in list(self.bot.guilds):  # added while the bot was offline
            if self.bot.blacklist.blocks(guild=guild):
                await self.leave(guild)

    async def show(self, ctx, search):
        view = BlacklistView(self.bot, ctx.author.id, search.strip()[:100])
        # Keep the list away from other members.
        if ctx.interaction is None and ctx.guild is not None:
            view.message = await ctx.author.send(embed=view.make_embed(), view=view)
            await reply(ctx, "Blacklist", "I sent you the blacklist in your DMs.", "success")
        else:
            view.message = await ctx.send(embed=view.make_embed(), view=view)

    @commands.hybrid_group(hidden=True, invoke_without_command=True, **meta("blacklist"))
    @app_commands.default_permissions(administrator=True)
    @commands.is_owner()
    async def blacklist(self, ctx, *, search: str = ""):
        await self.show(ctx, search)

    @blacklist.command(name="list", **meta("blacklist list"))
    @commands.is_owner()
    @app_commands.describe(search="Name, ID, reason, user or server")
    async def list_entries(self, ctx, *, search: str = ""):
        await self.show(ctx, search)

    async def user_name(self, user_id):
        try:
            return str(self.bot.get_user(user_id) or await self.bot.fetch_user(user_id))
        except discord.HTTPException:
            return ""

    @blacklist.command(name="user", **meta("blacklist user"))
    @commands.is_owner()
    @app_commands.describe(user="User ID or mention", reason="Shown to them in the blacklist notice")
    async def block_user(self, ctx, user: str, *, reason: str = ""):
        target = parse_id(user)
        if target is None:
            await reply(ctx, "Blacklist", "Give a user ID or mention.", "warning")
            return
        if target == self.bot.user.id or await self.bot.is_owner(discord.Object(target)):
            await reply(ctx, "Blacklist", "You can't blacklist the bot or its owner.", "warning")
            return
        await ctx.defer(ephemeral=True)
        already = target in self.bot.blacklist.entries
        self.bot.blacklist.add(target, "user", reason[:100], await self.user_name(target))
        answer = f"<@{target}> can no longer use the bot."
        if not already and not await notify_user(self.bot, target):
            answer += " I couldn't DM them."
        await reply(ctx, "Blacklist", answer, "success")
        if not already:
            await post_bot_ban(self.bot, "blacklist", "User banned from the bot",
                               target=self.bot.get_user(target) or discord.Object(target),
                               reason=reason[:100])

    @blacklist.command(name="server", **meta("blacklist server"))
    @commands.is_owner()
    @app_commands.describe(server="Server ID", reason="Shown to them in the blacklist notice")
    async def block_server(self, ctx, server: str, *, reason: str = ""):
        target = parse_id(server)
        if target is None or server.startswith("<"):
            await reply(ctx, "Blacklist", "Give a server ID.", "warning")
            return
        guild = self.bot.get_guild(target)
        already = target in self.bot.blacklist.entries
        self.bot.blacklist.add(target, "server", reason[:100], guild.name if guild else "")
        answer = f"Server `{target}` is blacklisted." + (" Leaving it now." if guild else "")
        # Answer first: this command may have been used inside that server.
        await reply(ctx, "Blacklist", answer, "success")
        if not already:
            name = discord.utils.escape_markdown(guild.name) if guild else "Unknown"
            await post_bot_ban(self.bot, "blacklist", "Server banned from the bot",
                               fields=[("Server", f"{name}\n`{target}`")], reason=reason[:100])
        if guild:
            await self.leave(guild)

    @blacklist.command(name="remove", **meta("blacklist remove"))
    @commands.is_owner()
    @app_commands.describe(target="User or server ID")
    async def unblock(self, ctx, target: str):
        target_id = parse_id(target)
        kind, _ = self.bot.blacklist.entries.get(target_id, (None, ""))
        if not self.bot.blacklist.remove(target_id):
            await reply(ctx, "Blacklist", "That ID isn't blacklisted.", "warning")
            return
        answer = "Removed from the blacklist."
        if kind == "user":  # the bot has left blacklisted servers, so it can't post there
            await ctx.defer(ephemeral=True)
            if not await notify_unblocked(self.bot, target_id):
                answer += " I couldn't DM them."
        await reply(ctx, "Blacklist", answer, "success")
        if kind == "user":
            details = {"target": self.bot.get_user(target_id) or discord.Object(target_id)}
        else:
            details = {"fields": [("Server", f"`{target_id}`")]}
        await post_bot_ban(self.bot, "unblacklist", "Bot ban lifted", **details)


async def setup(bot):
    await bot.add_cog(Blacklisting(bot))
