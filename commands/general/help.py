"""The help menu: all categories, one category, or one command."""
import discord
from discord import app_commands
from discord.ext import commands

from core.ui import bot_name, make_embed, reply

from ..catalog import CATEGORIES, meta


class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def command_names(self, category):
        """Top-level command names of one category, as a single line."""
        names = sorted(
            command.name for command in self.bot.commands
            if not command.hidden and command.extras.get("category") == category
        )
        return "  ".join(f"`{name}`" for name in names)

    async def send_overview(self, ctx, categories, prefix):
        embed = make_embed(
            ctx, f"{bot_name(ctx.bot, ctx.guild)} | Command Guide",
            f"Your current prefix is `{prefix}`. Every command also works with `/`.\n"
            f"Use `{prefix}help <category>` or `{prefix}help <command>` for more.",
            "brand",
        )
        for category in categories:
            embed.add_field(
                name=category.title(),
                value=self.command_names(category),
                inline=False,
            )
        await ctx.send(embed=embed)

    async def send_details(self, ctx, command, prefix):
        extras = command.extras
        usage = f"{prefix}{command.qualified_name} {command.usage or ''}".strip()
        aliases = ", ".join(f"`{alias}`" for alias in command.aliases) or "None"
        examples = "\n".join(f"`{example.format(prefix=prefix)}`" for example in extras["examples"])

        embed = make_embed(ctx, f"Command: {command.qualified_name}", command.description, "brand")
        embed.add_field(name="Usage", value=f"`{usage}`", inline=False)
        embed.add_field(name="Category", value=extras["category"].title(), inline=True)
        embed.add_field(name="Aliases", value=aliases, inline=True)
        embed.add_field(name="Permissions", value=extras["permissions"], inline=True)
        embed.add_field(name="Examples", value=examples or "No examples available.", inline=False)
        embed.set_footer(text=f"{bot_name(ctx.bot, ctx.guild)} Help • <required> [optional]")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="help", aliases=["commands", "h"], **meta("help"))
    @app_commands.describe(topic="A category or a command (leave empty to see everything)")
    async def help(self, ctx, *, topic: str = None):
        prefix = self.bot.prefixes.get(ctx.guild)
        if topic is None:
            await self.send_overview(ctx, CATEGORIES, prefix)
            return

        topic = topic.strip().lower()
        if topic in CATEGORIES:
            await self.send_overview(ctx, [topic], prefix)
            return

        command = self.bot.get_command(topic.removeprefix(prefix).removeprefix("/"))
        if command is None:
            await reply(ctx, "Not found",
                        f"I couldn't find `{topic}`. Use `{prefix}help` to see all commands.", "warning")
            return
        await self.send_details(ctx, command, prefix)

    @help.autocomplete("topic")
    async def topic_autocomplete(self, interaction: discord.Interaction, current: str):
        current = current.lower()
        topics = [(f"Category: {name.title()}", name) for name in CATEGORIES]
        topics += sorted((c.qualified_name, c.qualified_name) for c in self.bot.walk_commands() if not c.hidden)
        return [
            app_commands.Choice(name=label, value=value)
            for label, value in topics if current in value
        ][:25]


async def setup(bot):
    await bot.add_cog(Help(bot))
