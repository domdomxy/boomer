"""Time zone images, drawn in the same style as the rank and leaderboard cards."""
import asyncio

import discord

from ..levels.cards import (BACKGROUND, MUTED, SURFACE, TIERS, WELL, WIDTH, Canvas,
                            _avatar_data)

ACCENT = TIERS[-1][1]  # mint
HEADER = 72
ROW = 64


def _draw_member(name, avatar, location, zone, time, day, offset):
    card = Canvas(WIDTH, 176, background=False)
    card.box((0, 0, 418, 176), BACKGROUND, 18)
    card.avatar(avatar, name, (70, 88), 100)
    card.text((144, 60), name, 32, ACCENT, True, "ls", max_width=258)
    card.text((144, 100), location, 23, bold=True, anchor="ls", max_width=258)
    card.text((144, 134), zone, 19, MUTED, anchor="ls", max_width=258)

    for top, label, value in ((0, "LOCAL TIME", time), (92, day.upper(), offset)):
        card.box((426, top, 600, top + 84), BACKGROUND, 18)
        card.text((513, top + 23), label, 16, MUTED, True, "mm")
        card.box((440, top + 40, 586, top + 72), WELL, 8)
        card.text((513, top + 56), value, 23 if top == 0 else 20, bold=True, anchor="mm")
    return card.to_png()


def _draw_list(entries, page, page_count):
    card = Canvas(WIDTH, HEADER + len(entries) * ROW + 12)
    card.text((28, 38), "Time zones", 32, bold=True, anchor="lm")
    if page_count > 1:
        card.text((570, 40), f"Page {page + 1} of {page_count}", 20, MUTED, anchor="rm")

    for index, (name, avatar, location, time, day, offset) in enumerate(entries):
        top = HEADER + index * ROW
        middle = top + ROW / 2
        card.box((12, top + 2, 588, top + ROW - 2), SURFACE, 14)
        card.avatar(avatar, name, (48, middle), 44)
        card.text((82, middle - 11), name, 23, bold=True, anchor="lm", max_width=330)
        card.text((82, middle + 15), location, 17, MUTED, anchor="lm", max_width=330)
        card.text((570, middle - 11), time, 26, ACCENT, True, "rm")
        card.text((570, middle + 15), f"{day[:3]} · {offset}", 16, MUTED, anchor="rm")
    return card.to_png()


def _clock(now):
    """(14:05, Saturday, UTC+01:00) for an aware datetime."""
    offset = now.strftime("%z")
    return f"{now:%H:%M}", f"{now:%A}", f"UTC{offset[:3]}:{offset[3:5]}"


async def create_member_card(member, location, zone, now):
    avatar = await _avatar_data(member)
    image = await asyncio.to_thread(
        _draw_member, member.display_name, avatar, location, zone, *_clock(now))
    return discord.File(image, filename="timezone.png")


async def create_list_card(entries, page, page_count):
    """entries is a list of (member, location, now) for one page."""
    avatars = await asyncio.gather(*(_avatar_data(member) for member, _, _ in entries))
    rows = [(member.display_name, avatar, location, *_clock(now))
            for (member, location, now), avatar in zip(entries, avatars)]
    image = await asyncio.to_thread(_draw_list, rows, page, page_count)
    return discord.File(image, filename="timezones.png")
