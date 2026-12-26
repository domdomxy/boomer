"""Consistent embeds for every message."""
import datetime

import discord

COLORS = {
    "success": discord.Color.from_rgb(46, 204, 113),
    "error": discord.Color.from_rgb(231, 76, 60),
    "warning": discord.Color.from_rgb(241, 196, 15),
    "info": discord.Color.from_rgb(52, 152, 219),
    "brand": discord.Color.from_rgb(88, 101, 242),
}


def bot_name(bot, guild=None):
    """The name members see: the server nickname if set, otherwise the bot's username."""
    if guild:
        return guild.me.display_name
    return bot.user.display_name if bot.user else "Bot"


def build_embed(bot, guild, title, description, kind="info"):
    """Build a branded embed. Use this when there is no command context."""
    embed = discord.Embed(
        title=title,
        description=description,
        color=COLORS[kind],
        timestamp=datetime.datetime.now(datetime.timezone.utc),
    )
    if bot.user:
        avatar = guild.me.display_avatar if guild else bot.user.display_avatar
        embed.set_author(name=bot_name(bot, guild), icon_url=avatar.url)
    embed.set_footer(text=f"{guild.name if guild else 'Direct Message'} • {bot_name(bot, guild)}")
    return embed


def make_embed(ctx, title, description, kind="info"):
    return build_embed(ctx.bot, ctx.guild, title, description, kind)


async def reply(ctx, title, description, kind="info", **send_options):
    """Answer a command: short notices as plain text, anything longer as a branded embed.

    The title only shows on embeds, so a short description must make sense without it.
    """
    if kind in ("warning", "error"):  # nobody else needs to see a mistake
        send_options.setdefault("ephemeral", True)
    if kind != "brand" and description.count("\n") <= 1:
        # Plain text could ping the people and roles it mentions, or preview links.
        send_options.setdefault("allowed_mentions", discord.AllowedMentions.none())
        send_options.setdefault("suppress_embeds", True)
        await ctx.send(description, **send_options)
        return
    await ctx.send(embed=make_embed(ctx, title, description, kind), **send_options)
