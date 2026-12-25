import discord
from discord.ext import commands
from ..ui import make_embed


class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def get_prefix(self, ctx):
        if ctx.guild:
            return self.bot.prefixes.get(str(ctx.guild.id), self.bot.default_prefix)
        return self.bot.default_prefix

    @staticmethod
    def get_command_category(command):
        """Return one of the four public help categories in lowercase."""
        category = getattr(command, "category", None)
        if not category and command.cog:
            category = command.cog.qualified_name

        normalized = str(category or "general").strip().lower()
        if normalized not in {"moderation", "utility", "levels", "general"}:
            return "general"
        return normalized

    @commands.hybrid_command(name="help", aliases=["commands"], description="Browse command categories or view details about a command.")
    async def help(self, ctx, *, command_name: str = None):
        prefix = self.get_prefix(ctx)

        if command_name:
            command = self.bot.get_command(command_name.lower())
            if command is None:
                await ctx.send(embed=make_embed(
                    ctx, "Command not found",
                    f"I couldn't find `{command_name}`. Use `{prefix}help` to see all commands.",
                    "warning"
                ))
                return

            # get_command also accepts qualified names such as "levels enable".
            category = self.get_command_category(command)
            description = command.help or command.description or "No description is available for this command."
            extras = getattr(command, "extras", {}) or {}
            permissions = extras.get("permissions", "Not specified")
            examples = extras.get("examples", [])
            aliases = ", ".join(f"`{alias}`" for alias in command.aliases) if command.aliases else "None"
            example_text = "\n".join(f"`{example.format(prefix=prefix)}`" for example in examples) or "No examples available."

            embed = make_embed(ctx, f"Command: {command.qualified_name}", description, "brand")
            embed.add_field(name="Aliases", value=aliases, inline=True)
            embed.add_field(name="Category", value=category, inline=True)
            embed.add_field(name="Permissions", value=permissions, inline=True)
            embed.add_field(name="Examples", value=example_text, inline=False)
            embed.set_footer(text="Boomer Help • Use the current server prefix")
            await ctx.send(embed=embed)
            return

        categories = {}
        for command in self.bot.commands:
            if command.hidden:
                continue
            category = self.get_command_category(command)
            categories.setdefault(category, []).append(command)

        embed = make_embed(
            ctx, "Boomer | Command Guide",
            f"Use `{prefix}help <command>` to see a command description, permissions and examples.\n"
            f"Your current prefix is `{prefix}`.",
            "brand"
        )
        # Keep the three primary columns exactly like the requested layout.
        order = ["moderation", "utility", "levels", "general"]
        for category in order + [name for name in categories if name not in order]:
            commands_in_category = categories.get(category, [])
            if not commands_in_category:
                continue
            # Show top-level command/group names only; subcommands are documented on demand.
            names = [f"`{command.name}`" for command in sorted(commands_in_category, key=lambda item: item.name)]
            embed.add_field(name=category, value="\n".join(names), inline=True)

        embed.set_footer(text=f"Boomer Help • Try {prefix}help mute")
        await ctx.send(embed=embed)


Help.help.category = "General"
Help.help.usage = "[command]"
Help.help.brief = "Shows command categories or detailed information about one command."
Help.help.help = "Shows the command list, or detailed documentation for a specific command."
Help.help.extras = {"permissions": "Everyone", "examples": ["{prefix}help", "{prefix}help mute", "{prefix}help cooldown"]}


async def setup(bot):
    await bot.add_cog(Help(bot))
