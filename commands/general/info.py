import datetime
import platform
import discord
from discord.ext import commands
from ..ui import make_embed, success


class Info(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def get_prefix(self, ctx):
        if ctx.guild:
            return self.bot.prefixes.get(str(ctx.guild.id), self.bot.default_prefix)
        return self.bot.default_prefix

    @commands.hybrid_command(description='Shows Boomer, server, software version and uptime information.')
    async def info(self, ctx):
        bot_user = self.bot.user
        guild = ctx.guild
        prefix = self.get_prefix(ctx)

        uptime = datetime.datetime.now(datetime.timezone.utc) - self.bot.launch_time
        days = uptime.days
        hours, remainder = divmod(uptime.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        uptime_text = f"{days}d {hours}h {minutes}m {seconds}s"

        embed = make_embed(
            ctx,
            "Boomer | Bot Information",
            "Your multipurpose Discord companion for moderation, utilities and translation.",
            "brand"
        )
        embed.set_thumbnail(url=bot_user.display_avatar.url)

        embed.add_field(
            name="🤖 Bot",
            value=(
                f"**Name:** {bot_user.name}\n"
                f"**ID:** `{bot_user.id}`\n"
                f"**Created:** <t:{int(bot_user.created_at.timestamp())}:R>\n"
                f"**Latency:** `{round(self.bot.latency * 1000)} ms`"
            ),
            inline=False
        )
        embed.add_field(
            name="🏠 Server",
            value=(
                f"**Name:** {guild.name if guild else 'Direct Message'}\n"
                f"**Members:** {guild.member_count if guild else 'N/A'}\n"
                f"**Prefix:** `{prefix}`"
            ),
            inline=False
        )
        embed.add_field(
            name="⚙️ Technical",
            value=(
                f"**Library:** discord.py {discord.__version__}\n"
                f"**Python:** {platform.python_version()}\n"
                f"**Uptime:** `{uptime_text}`"
            ),
            inline=False
        )
        await ctx.send(embed=embed)

Info.info.category = 'General'
Info.info.usage = ''
Info.info.help = 'Shows Boomer, server, software version and uptime information.'
Info.info.extras = {'permissions': 'Everyone', 'examples': ['{prefix}info']}

async def setup(bot):
    await bot.add_cog(Info(bot))
