import datetime
import discord

COLORS = {
    "success": discord.Color.from_rgb(46, 204, 113),
    "error": discord.Color.from_rgb(231, 76, 60),
    "warning": discord.Color.from_rgb(241, 196, 15),
    "info": discord.Color.from_rgb(52, 152, 219),
    "brand": discord.Color.from_rgb(88, 101, 242),
}


def make_embed(ctx, title, description, kind="info"):
    embed = discord.Embed(
        title=title,
        description=description,
        color=COLORS.get(kind, COLORS["info"]),
        timestamp=datetime.datetime.now(datetime.timezone.utc)
    )

    bot_user = getattr(ctx.bot, "user", None)
    if bot_user:
        embed.set_author(
            name="Boomer",
            icon_url=bot_user.display_avatar.url
        )

    if ctx.guild:
        embed.set_footer(text=f"{ctx.guild.name} • Boomer")
    else:
        embed.set_footer(text="Boomer • Direct Message")

    return embed


async def success(ctx, title, description):
    await ctx.send(embed=make_embed(ctx, title, description, "success"))


async def error(ctx, title, description):
    await ctx.send(embed=make_embed(ctx, title, description, "error"))


async def warning(ctx, title, description):
    await ctx.send(embed=make_embed(ctx, title, description, "warning"))


async def info(ctx, title, description):
    await ctx.send(embed=make_embed(ctx, title, description, "info"))
