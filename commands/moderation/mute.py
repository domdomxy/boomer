import datetime
import discord
from discord.ext import commands
from ..ui import make_embed
from .common import ModerationTools


class Timeout(ModerationTools, commands.Cog):
    def __init__(self, bot):
        self.setup_moderation(bot)

    @commands.hybrid_command(name="timeout", aliases=["mute"], description='Apply a temporary server timeout to a member.')
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    async def timeout_member(
        self,
        ctx,
        member: discord.Member,
        duration: str,
        *,
        reason="No reason provided"
    ):
        if member.id == ctx.author.id:
            await ctx.send(embed=make_embed(
                ctx, "Action not allowed",
                "You cannot timeout yourself.",
                "warning"
            ))
            return

        if member.id == self.bot.user.id:
            await ctx.send(embed=make_embed(
                ctx, "Action not allowed",
                "I cannot timeout myself.",
                "warning"
            ))
            return

        if member.guild_permissions.administrator:
            await ctx.send(embed=make_embed(
                ctx, "Cannot timeout this member",
                "Discord does not allow server timeouts on administrators.",
                "warning"
            ))
            return

        seconds = self.parse_duration(duration)

        if seconds is None:
            await ctx.send(embed=make_embed(
                ctx, "Invalid timeout duration",
                f"Use a duration such as `10s`, `5m`, `2h` or `1d`.\n"
                f"Maximum duration: **28 days**.\n\n"
                f"**Example:** `{self.prefix(ctx)}timeout @member 10m Spamming`",
                "warning"
            ))
            return

        if seconds > 28 * 86400:
            await ctx.send(embed=make_embed(
                ctx, "Timeout duration too long",
                "Discord allows a maximum timeout of **28 days**.",
                "warning"
            ))
            return

        if member.top_role >= ctx.author.top_role and ctx.guild.owner_id != ctx.author.id:
            await ctx.send(embed=make_embed(
                ctx, "Role hierarchy restriction",
                "You cannot timeout a member whose highest role is equal to or higher than yours.",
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
            await member.timeout(
                __import__("datetime").timedelta(seconds=seconds),
                reason=f"{ctx.author} | {reason}"
            )
        except discord.Forbidden:
            await ctx.send(embed=make_embed(
                ctx, "Timeout failed",
                "Discord denied this action. Check Boomer's permissions and role position.",
                "error"
            ))
            return
        except discord.HTTPException as error:
            print(f"Timeout error: {type(error).__name__}: {error}")
            await ctx.send(embed=make_embed(
                ctx, "Timeout failed",
                "Discord couldn't apply the timeout. Please try again.",
                "error"
            ))
            return

        until = member.timed_out_until
        until_text = f"<t:{int(until.timestamp())}:F>" if until else "Not available"

        await ctx.send(embed=make_embed(
            ctx, "Member timed out",
            f"**Member:** {member.mention}\n"
            f"**Duration:** {self.format_duration(seconds)}\n"
            f"**Expires:** {until_text}\n"
            f"**Moderator:** {ctx.author.mention}\n"
            f"**Reason:** {reason}",
            "success"
        ))

Timeout.timeout_member.category = 'Moderation'
Timeout.timeout_member.usage = '<@member> <duration> [reason]'
Timeout.timeout_member.help = 'Applies a Discord server timeout to a member. The `mute` name is an alias.'
Timeout.timeout_member.extras = {'permissions': 'Moderate Members', 'examples': ['{prefix}timeout @member 10m Spamming', '{prefix}mute @member 1h']}

async def setup(bot):
    await bot.add_cog(Timeout(bot))
