import datetime
import discord
from discord.ext import commands
from ..ui import make_embed
from .common import ModerationTools


class Clear(ModerationTools, commands.Cog):
    def __init__(self, bot):
        self.setup_moderation(bot)

    @commands.hybrid_command(description='Delete a number of recent messages from this channel.')
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True)
    @commands.guild_only()
    async def clear(self, ctx, amount: int):
        # Purging can take longer than Discord's 3-second interaction window.
        # Defer slash invocations privately before doing the API work.
        if ctx.interaction is not None and not ctx.interaction.response.is_done():
            await ctx.defer(ephemeral=True)

        if amount < 1 or amount > 100:
            await ctx.send(embed=make_embed(
                ctx, "Invalid message amount",
                "Choose a number between **1 and 100**.\n"
                f"Example: `{self.prefix(ctx)}clear 25`",
                "warning"
            ))
            return

        deleted = await ctx.channel.purge(limit=amount + 1)
        count = max(0, len(deleted) - 1)

        await ctx.send(embed=make_embed(
            ctx, "Messages cleared",
            f"Successfully deleted **{count} message(s)** from {ctx.channel.mention}.",
            "success"
        ), delete_after=6)

Clear.clear.category = 'Moderation'
Clear.clear.usage = '<amount>'
Clear.clear.help = 'Deletes a number of recent messages from the current channel.'
Clear.clear.extras = {'permissions': 'Manage Messages', 'examples': ['{prefix}clear 20']}

async def setup(bot):
    await bot.add_cog(Clear(bot))
