"""View or change the server's prefix."""
from discord import app_commands
from discord.ext import commands

from core.ui import reply

from ..catalog import meta


class Prefix(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(**meta("prefix"))
    @commands.guild_only()
    @app_commands.describe(action="Choose set to change it; leave empty to view",
                           new_prefix="New prefix, 1-5 characters without spaces")
    @app_commands.choices(action=[app_commands.Choice(name="set", value="set")])
    async def prefix(self, ctx, action: str = None, new_prefix: str = None):
        current = self.bot.prefixes.get(ctx.guild)

        if action is None:
            await reply(ctx, "Server Prefix",
                        f"The current command prefix is `{current}`.\nExample: `{current}help`")
        elif not ctx.author.guild_permissions.administrator:
            await reply(ctx, "Administrator permission required",
                        "Only server administrators can change the command prefix.", "error")
        elif action.lower() != "set" or new_prefix is None:
            await reply(ctx, "Incorrect command usage",
                        f"Use this format:\n`{current}prefix set <new_prefix>`", "warning")
        elif not 1 <= len(new_prefix) <= 5 or any(char.isspace() for char in new_prefix):
            await reply(ctx, "Invalid prefix",
                        "Your prefix must contain **1 to 5 characters** and cannot contain spaces.", "warning")
        elif new_prefix.startswith(("<", "/")) or "`" in new_prefix:
            await reply(ctx, "Invalid prefix",
                        "A prefix can't start with `/` or `<`, or contain a backtick.", "warning")
        else:
            self.bot.prefixes.set(ctx.guild, new_prefix)
            await reply(
                ctx, "Prefix updated",
                "The server prefix has been changed successfully.\n\n"
                f"**Previous prefix:** `{current}`\n**New prefix:** `{new_prefix}`\n\n"
                f"Try `{new_prefix}help` to see the commands.",
                "success",
            )


async def setup(bot):
    await bot.add_cog(Prefix(bot))
