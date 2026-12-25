
import discord
from discord.ext import commands


class General(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # !hello
    @commands.command()
    async def hello(self, ctx):
        await ctx.send(f"Hello {ctx.author.mention}! 👋")

    # !ping
    @commands.command()
    async def ping(self, ctx):
        latency = round(self.bot.latency * 1000)
        await ctx.send(f"🏓 Pong! Latency: {latency}ms")

    # !info
    @commands.command()
    async def info(self, ctx):

        embed = discord.Embed(
            title="Boomer Information",
            description="A simple Discord bot created with Python.",
            color=discord.Color.green()
        )

        embed.add_field(
            name="Bot Name",
            value=self.bot.user.name,
            inline=True
        )

        embed.add_field(
            name="Server",
            value=ctx.guild.name if ctx.guild else "Direct Message",
            inline=True
        )

        embed.add_field(
            name="Library",
            value="discord.py",
            inline=True
        )

        await ctx.send(embed=embed)


    # Help command
    @commands.command()
    async def help(self, ctx):

        prefix = self.bot.prefixes.get(
            str(ctx.guild.id) if ctx.guild else "",
            self.bot.default_prefix
        )

        embed = discord.Embed(
            title="Boomer Commands",
            description="Here are the available commands:",
            color=discord.Color.blurple()
        )

        embed.add_field(
            name="General",
            value=(
                f"`{prefix}hello`\n"
                f"`{prefix}ping`\n"
                f"`{prefix}info`\n"
                f"`{prefix}help`\n"
                f"`{prefix}translate <language> <text>`\n"
                f"`{prefix}prefix`"
                
            ),
            inline=False
        )

        embed.add_field(
            name="Moderation",
            value=(
                f"`{prefix}clear <amount>`\n"
                f"`{prefix}kick @user [reason]`\n"
                f"`{prefix}ban @user [reason]`"
            ),
            inline=False
        )

        await ctx.send(embed=embed)



async def setup(bot):
    await bot.add_cog(General(bot))

