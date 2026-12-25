import datetime
import discord
from discord.ext import commands
from ..ui import make_embed
from .common import ModerationTools


class Ban(ModerationTools, commands.Cog):
    def __init__(self, bot):
        self.setup_moderation(bot)

    @commands.hybrid_command(description='Ban a member from this server.')
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    async def ban(self, ctx, member: discord.Member, *, reason="No reason provided"):
        if member.id == ctx.author.id:
            await ctx.send(embed=make_embed(ctx, "Action not allowed", "You cannot ban yourself.", "warning"))
            return
        if member.id == self.bot.user.id:
            await ctx.send(embed=make_embed(ctx, "Action not allowed", "I cannot ban myself.", "warning"))
            return

        await member.ban(reason=reason)
        await ctx.send(embed=make_embed(
            ctx, "Member banned",
            f"**Member:** {member.mention}\n**Moderator:** {ctx.author.mention}\n**Reason:** {reason}",
            "success"
        ))

Ban.ban.category = 'Moderation'
Ban.ban.usage = '<@member> [reason]'
Ban.ban.help = 'Bans a member from the server.'
Ban.ban.extras = {'permissions': 'Ban Members', 'examples': ['{prefix}ban @member Severe rule violation']}

async def setup(bot):
    await bot.add_cog(Ban(bot))
