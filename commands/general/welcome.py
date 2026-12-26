"""Introduce the bot when it joins a server."""
import discord
from discord.ext import commands

from core.ui import bot_name, build_embed


def welcome_channel(guild):
    """The system channel if the bot can post there, else the first channel it can."""
    for channel in [guild.system_channel, *guild.text_channels]:
        if channel:
            allowed = channel.permissions_for(guild.me)
            if allowed.view_channel and allowed.send_messages and allowed.embed_links:
                return channel
    return None


def welcome_embed(bot, guild):
    prefix = bot.prefixes.get(guild)
    embed = build_embed(
        bot, guild, f"Thanks for adding {bot_name(bot, guild)}",
        f"I handle moderation, tickets, levels, music and more.\n"
        f"My prefix is `{prefix}`, and every command also works with `/`.", "brand")
    embed.add_field(name="Start here", value=f"`{prefix}help` shows every command.", inline=False)
    embed.add_field(
        name="Recommended setup",
        value=f"`{prefix}modlog set #channel` to log moderation actions\n"
              f"`{prefix}ticket setup @Staff #channel` to open a support desk\n"
              f"`{prefix}prefix set ?` to change the prefix",
        inline=False)
    embed.add_field(name="Permissions",
                    value="Keep my role above the roles you want me to manage.", inline=False)
    embed.set_thumbnail(url=guild.me.display_avatar.url)
    return embed


class Welcome(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_guild_join(self, guild):
        if self.bot.blacklist.blocks(guild=guild):
            return
        channel = welcome_channel(guild)
        if channel is None:
            return
        try:
            await channel.send(embed=welcome_embed(self.bot, guild))
        except discord.HTTPException as error:
            print(f"Could not send the welcome message in {guild.id}: {error}")


async def setup(bot):
    await bot.add_cog(Welcome(bot))
