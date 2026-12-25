import discord
from discord.ext import commands
from ..ui import make_embed


class Prefix(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(description='View or change this server’s command prefix.')
    @commands.guild_only()
    async def prefix(self, ctx, action=None, new_prefix=None):
        guild_id = str(ctx.guild.id)
        current = self.bot.prefixes.get(guild_id, self.bot.default_prefix)

        if action is None:
            await ctx.send(embed=make_embed(
                ctx,
                "Server Prefix",
                f"The current command prefix is `{current}`.\n"
                f"Example: `{current}help`",
                "info"
            ))
            return

        if not ctx.author.guild_permissions.administrator:
            await ctx.send(embed=make_embed(
                ctx,
                "Administrator permission required",
                "Only server administrators can change the command prefix.",
                "error"
            ))
            return

        if action.lower() != "set" or new_prefix is None:
            await ctx.send(embed=make_embed(
                ctx,
                "Incorrect command usage",
                f"Use this format:\n`{current}prefix set <new_prefix>`",
                "warning"
            ))
            return

        if (
            len(new_prefix) < 1
            or len(new_prefix) > 5
            or any(char.isspace() for char in new_prefix)
        ):
            await ctx.send(embed=make_embed(
                ctx,
                "Invalid prefix",
                "Your prefix must contain **1 to 5 characters** and cannot contain spaces.",
                "warning"
            ))
            return

        if new_prefix.startswith("<@"):
            await ctx.send(embed=make_embed(
                ctx,
                "Invalid prefix",
                "A user or role mention cannot be used as the prefix.",
                "warning"
            ))
            return

        self.bot.prefixes[guild_id] = new_prefix
        self.bot.save_prefixes()

        await ctx.send(embed=make_embed(
            ctx,
            "Prefix updated",
            f"The server prefix has been changed successfully.\n\n"
            f"**Previous prefix:** `{current}`\n"
            f"**New prefix:** `{new_prefix}`\n\n"
            f"Try `{new_prefix}help` to see the commands.",
            "success"
        ))

Prefix.prefix.category = 'Utility'
Prefix.prefix.usage = '[set <new_prefix>]'
Prefix.prefix.help = 'Displays the current server prefix or changes it. Changing the prefix requires Administrator permission.'
Prefix.prefix.extras = {'permissions': 'Everyone to view; Administrator to change', 'examples': ['{prefix}prefix', '{prefix}prefix set ?']}

async def setup(bot):
    await bot.add_cog(Prefix(bot))
