import datetime
import platform
import discord
from discord.ext import commands
from ..ui import make_embed, success


class Ping(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(description='Checks Boomer response latency and connection status.')
    async def ping(self, ctx):
        latency = round(self.bot.latency * 1000)
        if latency < 150:
            status = "Excellent"
        elif latency < 300:
            status = "Good"
        else:
            status = "A little slow"

        embed = make_embed(
            ctx,
            "Pong!",
            f"Boomer responded successfully.\n\n"
            f"**Latency:** `{latency} ms`\n"
            f"**Connection:** {status}",
            "success"
        )
        await ctx.send(embed=embed)

Ping.ping.category = 'General'
Ping.ping.usage = ''
Ping.ping.help = 'Checks Boomer response latency and connection status.'
Ping.ping.extras = {'permissions': 'Everyone', 'examples': ['{prefix}ping']}

async def setup(bot):
    await bot.add_cog(Ping(bot))
