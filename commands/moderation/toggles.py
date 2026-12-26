"""Turn commands or whole categories off, for the server or one channel."""
from typing import Union

import discord
from discord import app_commands
from discord.ext import commands

from core.gates import PROTECTED, SERVER, GateStore, command_keys, is_enabled
from core.ui import reply

from ..catalog import CATEGORIES, meta

Channel = Union[discord.TextChannel, discord.VoiceChannel, discord.StageChannel, discord.ForumChannel]


class CommandOff(commands.CheckFailure):
    """The command is switched off where it was used."""


class Toggles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = GateStore()

    async def cog_load(self):
        self.bot.add_check(self.check_enabled)  # covers prefix and slash

    async def cog_unload(self):
        self.bot.remove_check(self.check_enabled)

    def allows(self, channel, name, category):
        """Whether a command may be used in this server channel."""
        if name.split()[0] in PROTECTED:
            return True
        # A thread follows its own rules first, then its parent channel's.
        scopes = [channel.id]
        if isinstance(channel, discord.Thread):
            scopes.append(channel.parent_id)
        rules = self.store.rules(channel.guild.id)
        return is_enabled(rules, command_keys(name, category), scopes)

    def check_enabled(self, ctx):
        command = ctx.command
        if ctx.guild and not self.allows(
                ctx.channel, command.qualified_name, command.extras.get("category")):
            raise CommandOff()
        return True

    def find(self, text):
        """(label, keys, covered keys) for a command or category name, or None."""
        text = " ".join(text.lower().split()).removeprefix("/")
        walk = list(self.bot.walk_commands())
        if text in CATEGORIES:
            covered = [f"cmd:{c.qualified_name}" for c in walk if c.extras.get("category") == text]
            return f"the **{text}** category", [f"cat:{text}"], covered
        command = self.bot.get_command(text)  # also resolves aliases such as "lb"
        if command is None or (command.root_parent or command).name in PROTECTED:
            return None
        name = command.qualified_name
        covered = [f"cmd:{c.qualified_name}" for c in walk if c.qualified_name.startswith(name + " ")]
        return f"`{name}`", command_keys(name, command.extras.get("category")), covered

    async def toggle(self, ctx, target, channel, enabled):
        found = self.find(target)
        if found is None:
            await reply(ctx, "Unknown or protected",
                        f"`{target[:50]}` isn't a command or category that can be turned off.", "warning")
            return
        label, keys, covered = found
        where = channel.mention if channel else "this server"
        state = "enabled" if enabled else "disabled"
        channel_id = channel.id if channel else SERVER
        if not self.store.set(ctx.guild.id, channel_id, keys, covered, enabled):
            await reply(ctx, "Nothing to change", f"{label} is already {state} in {where}.", "warning")
            return
        note = ""
        if channel is None:
            own = {keys[0], *covered}
            others = sorted({f"<#{c}>" for (c, key), on in self.store.rules(ctx.guild.id).items()
                             if c != SERVER and key in own and on != enabled})
            if others:
                note = f"\nChannel rules still apply in {', '.join(others[:10])}."
        await reply(ctx, "Commands updated", f"{label} is now **{state}** in {where}.{note}", "success")

    @commands.hybrid_group(name="command", aliases=["cmd"], fallback="list",
                           invoke_without_command=True, **meta("command"))
    @app_commands.default_permissions(manage_guild=True)
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def command_group(self, ctx):
        lines = []
        for (channel_id, key), enabled in sorted(self.store.rules(ctx.guild.id).items()):
            kind, name = key.split(":", 1)
            what = f"**{name}** category" if kind == "cat" else f"`{name}`"
            where = f"<#{channel_id}>" if channel_id else "whole server"
            lines.append(f"{'✅' if enabled else '⛔'} {what} in {where}")
        text = "\n".join(lines) or "Every command is enabled everywhere."
        if len(text) > 4000:
            text = text[:4000].rsplit("\n", 1)[0] + "\n…"
        await reply(ctx, "Command rules", text, "brand")

    @command_group.command(name="disable", **meta("command disable"))
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    @app_commands.describe(target="Command or category", channel="Leave empty for the whole server")
    async def command_disable(self, ctx, target: str, channel: Channel = None):
        await self.toggle(ctx, target, channel, False)

    @command_group.command(name="enable", **meta("command enable"))
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    @app_commands.describe(target="Command or category", channel="Leave empty for the whole server")
    async def command_enable(self, ctx, target: str, channel: Channel = None):
        await self.toggle(ctx, target, channel, True)

    @command_group.command(name="reset", **meta("command reset"))
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def command_reset(self, ctx):
        if self.store.reset(ctx.guild.id):
            await reply(ctx, "Command rules reset", "Every command is enabled again.", "success")
        else:
            await reply(ctx, "Nothing to reset", "There are no command rules.", "warning")

    @command_disable.autocomplete("target")
    @command_enable.autocomplete("target")
    async def target_autocomplete(self, interaction, current):
        current = current.lower()
        names = [(f"Category: {name}", name) for name in CATEGORIES]
        names += sorted((c.qualified_name, c.qualified_name) for c in self.bot.walk_commands()
                        if (c.root_parent or c).name not in PROTECTED)
        return [app_commands.Choice(name=label, value=value)
                for label, value in names if current in value][:25]


async def setup(bot):
    await bot.add_cog(Toggles(bot))
