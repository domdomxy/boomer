import datetime
import discord
from discord.ext import commands
from ..ui import make_embed
from .common import ModerationTools


class Untimeout(ModerationTools, commands.Cog):
    def __init__(self, bot):
        self.setup_moderation(bot)

    @commands.hybrid_command(name="untimeout", aliases=["unmute"], description='Remove a member’s active server timeout.')
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    async def untimeout_member(
        self,
        ctx,
        member: discord.Member,
        *,
        reason="No reason provided"
    ):
        if member.timed_out_until is None:
            await ctx.send(embed=make_embed(
                ctx, "Member is not timed out",
                f"{member.mention} does not currently have an active timeout.",
                "warning"
            ))
            return

        if member.id == ctx.author.id:
            await ctx.send(embed=make_embed(
                ctx, "Action not allowed",
                "You cannot remove your own timeout using this command.",
                "warning"
            ))
            return

        if member.top_role >= ctx.author.top_role and ctx.guild.owner_id != ctx.author.id:
            await ctx.send(embed=make_embed(
                ctx, "Role hierarchy restriction",
                "You cannot modify a member whose highest role is equal to or higher than yours.",
                "error"
            ))
            return

        if member.top_role >= ctx.guild.me.top_role:
            await ctx.send(embed=make_embed(
                ctx, "Boomer role is too low",
                "Move Boomer's role above the target member's highest role.",
                "error"
            ))
            return

        try:
            await member.timeout(None, reason=f"{ctx.author} | {reason}")
        except discord.Forbidden:
            await ctx.send(embed=make_embed(
                ctx, "Could not remove timeout",
                "Discord denied this action. Check Boomer's permissions and role position.",
                "error"
            ))
            return
        except discord.HTTPException as error:
            print(f"Remove timeout error: {type(error).__name__}: {error}")
            await ctx.send(embed=make_embed(
                ctx, "Could not remove timeout",
                "Discord couldn't remove the timeout. Please try again.",
                "error"
            ))
            return

        await ctx.send(embed=make_embed(
            ctx, "Timeout removed",
            f"**Member:** {member.mention}\n"
            f"**Moderator:** {ctx.author.mention}\n"
            f"**Reason:** {reason}",
            "success"
        ))

Untimeout.untimeout_member.category = 'Moderation'
Untimeout.untimeout_member.usage = '<@member> [reason]'
Untimeout.untimeout_member.help = 'Removes an active Discord server timeout. The `unmute` name is an alias.'
Untimeout.untimeout_member.extras = {'permissions': 'Moderate Members', 'examples': ['{prefix}untimeout @member', '{prefix}unmute @member Appeal accepted']}

async def setup(bot):
    await bot.add_cog(Untimeout(bot))
