import datetime
import discord
from discord.ext import commands
from ..ui import make_embed
from .common import ModerationTools


class Kick(ModerationTools, commands.Cog):
    def __init__(self, bot):
        self.setup_moderation(bot)

    @commands.hybrid_command(description='Remove a member from this server.')
    @commands.guild_only()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason="No reason provided"):
        if member.id == ctx.author.id:
            await ctx.send(embed=make_embed(ctx, "Action not allowed", "You cannot kick yourself.", "warning"))
            return
        if member.id == self.bot.user.id:
            await ctx.send(embed=make_embed(ctx, "Action not allowed", "I cannot kick myself.", "warning"))
            return

        await member.kick(reason=reason)
        await ctx.send(embed=make_embed(
            ctx, "Member kicked",
            f"**Member:** {member.mention}\n**Moderator:** {ctx.author.mention}\n**Reason:** {reason}",
            "success"
        ))

Kick.kick.category = 'Moderation'
Kick.kick.usage = '<@member> [reason]'
Kick.kick.help = 'Removes a member from the server.'
Kick.kick.extras = {'permissions': 'Kick Members', 'examples': ['{prefix}kick @member Rule violation']}

async def setup(bot):
    await bot.add_cog(Kick(bot))
