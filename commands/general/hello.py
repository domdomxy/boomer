import datetime
import platform
import discord
from discord.ext import commands
from ..ui import make_embed, success


class Hello(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(description='Greets the member who used the command.')
    async def hello(self, ctx):
        await success(
            ctx,
            "Hello there!",
            f"Hey {ctx.author.mention}! 👋\nI'm Boomer, ready to help."
        )

Hello.hello.category = 'General'
Hello.hello.usage = ''
Hello.hello.help = 'Greets the member who used the command.'
Hello.hello.extras = {'permissions': 'Everyone', 'examples': ['{prefix}hello']}

async def setup(bot):
    await bot.add_cog(Hello(bot))
