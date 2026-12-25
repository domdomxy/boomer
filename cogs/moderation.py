
from discord.ext import commands


class Moderation(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # !clear 10
    @commands.command()
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True)
    async def clear(self, ctx, amount: int):

        if amount < 1 or amount > 100:
            await ctx.send("Choose an amount between 1 and 100.")
            return

        deleted = await ctx.channel.purge(limit=amount + 1)

        await ctx.send(
            f"🧹 Deleted {len(deleted) - 1} messages.",
            delete_after=5
        )

    # !kick @user reason
    @commands.command()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    async def kick(
        self,
        ctx,
        member: commands.MemberConverter,
        *,
        reason="No reason provided"
    ):

        await member.kick(reason=reason)

        await ctx.send(
            f"👢 {member} has been kicked.\nReason: {reason}"
        )

    # !ban @user reason
    @commands.command()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    async def ban(
        self,
        ctx,
        member: commands.MemberConverter,
        *,
        reason="No reason provided"
    ):

        await member.ban(reason=reason)

        await ctx.send(
            f"🔨 {member} has been banned.\nReason: {reason}"
        )


async def setup(bot):
    await bot.add_cog(Moderation(bot))
