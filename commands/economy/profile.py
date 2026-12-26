"""The profile and its pages. Several commands open it on a particular page."""
import time

from core.ui import make_embed

from ..levels.progression import calculate_level, progress_for
from . import kitchen, ranks
from .games import HUNT_WAIT
from .shop import kitchen_offers, weapon_offers
from .tabs import send_tabs

TABS = {
    "overview": ("Overview", "Levels, noodles and gear"),
    "kitchen": ("Kitchen", "Tools and recipe book"),
    "hunting": ("Hunting", "Weapons and trophies"),
    "cooldowns": ("Cooldowns", "What's ready now"),
}


def overview(ctx, embed, member, wallets, wallet):
    levels = ctx.bot.get_cog("Levels")
    if levels:
        xp = levels.store.total_xp(ctx.guild.id, member.id)
        level = calculate_level(xp)
        current, needed = progress_for(xp, level)
        embed.add_field(name="Server level", value=f"**{level}** ({current:,}/{needed:,} XP)")
    level, into, takes = ranks.progress(wallet["xp"])
    place = wallets.place(ctx.guild.id, member.id)
    left = wallet["uses"].get(wallet["weapon"])
    embed.add_field(name="Economy level", value=f"**{level}** ({into:,}/{takes:,} XP)")
    embed.add_field(name="Balance", value=kitchen.coins(wallet["balance"]))
    embed.add_field(name="Rich rank", value=f"#{place}" if place else "Unranked")
    embed.add_field(name="Daily streak", value=f"{wallet['streak']} day(s)")
    embed.add_field(name="Weapon", value=wallet["weapon"].title() + (f" ({left} hunts left)" if left else ""))


def kitchen_page(embed, wallet):
    for offer in kitchen_offers(wallet):
        embed.add_field(name=offer.name, value=offer.detail, inline=False)
    found = wallet["dishes"]
    for rarity in kitchen.RARITIES:
        dishes = [name if name in found else "???" for name, kind in kitchen.DISHES.items() if kind == rarity]
        embed.add_field(name=f"{rarity} dishes", value=", ".join(dishes), inline=False)
    embed.description = (f"**Recipe book:** {len(found)}/{len(kitchen.DISHES)}. "
                         f"Fill it for a {kitchen.coins(kitchen.BOOK_BONUS)} bonus.")


def hunting_page(embed, wallet):
    for offer in weapon_offers(wallet):
        status = kitchen.coins(offer.price) if offer.action == "buy" else offer.status
        embed.add_field(name=offer.name, value=f"{status}\n{offer.detail}", inline=False)
    trophies = ", ".join(f"{name} {count}" for name, count in wallet["trophies"].items())
    embed.add_field(name="Trophies", value=trophies or "None yet", inline=False)


def cooldowns_page(embed, wallet):
    now = time.time()
    waits = (
        ("Daily", wallet["daily_at"] + kitchen.DAILY_WAIT),
        ("Cook", wallet["cooked_at"] + kitchen.cook_wait(wallet["upgrades"])),
        ("Deliver", wallet["delivered_at"] + kitchen.DELIVER_WAIT),
        ("Hunt", wallet["hunted_at"] + HUNT_WAIT),
    )
    for name, ready in waits:
        embed.add_field(name=name, value="Ready now" if now >= ready else f"<t:{int(ready) + 1}:R>")
    done = min(kitchen.goal_progress(wallet, now), kitchen.GOAL_COOKS)
    embed.add_field(name="Daily goal", value=f"{done}/{kitchen.GOAL_COOKS} dishes cooked", inline=False)


async def open_profile(ctx, wallets, member, tab="overview"):
    # Cooldowns are only useful to their owner.
    tabs = {key: value for key, value in TABS.items() if key != "cooldowns" or member == ctx.author}

    def render(key):
        wallet = wallets.wallet(ctx.guild.id, member.id)  # read again, so pages stay current
        title = f"{member.display_name}: {tabs[key][0]}"
        embed = make_embed(ctx, title, None, "brand")
        embed.set_thumbnail(url=member.display_avatar.url)
        if key == "overview":
            overview(ctx, embed, member, wallets, wallet)
        elif key == "kitchen":
            kitchen_page(embed, wallet)
        elif key == "hunting":
            hunting_page(embed, wallet)
        else:
            cooldowns_page(embed, wallet)
        return embed

    await send_tabs(ctx, tabs, render, tab)
