"""Rank and leaderboard images.

Layouts are written in a design grid, drawn at 3x and scaled down to 1.5x,
which smooths every edge. The leaderboard uses a narrower grid than the rank
card so its text stays readable when Discord shrinks it to fit a phone.
"""
import asyncio
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .progression import calculate_level, progress_for

RANK_WIDTH = 900
BOARD_WIDTH = 600
DRAW_SCALE = 3
OUTPUT_SCALE = 1.5

BACKGROUND = (24, 27, 46)
SURFACE = (36, 41, 66)
TRACK = (55, 62, 94)
WHITE = (244, 245, 251)
MUTED = (154, 163, 192)
TEAL = (61, 214, 198)  # XP and progress
GOLD = (255, 198, 84)
SILVER = (196, 208, 232)
BRONZE = (224, 142, 98)
MEDALS = {1: GOLD, 2: SILVER, 3: BRONZE}

FONTS = {
    False: ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    True: ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
}


def _font(size, bold=False):
    for path in FONTS[bold]:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def short_number(value):
    """1234 -> 1,234 and 25400 -> 25.4K, so large totals still fit."""
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 10_000:
        return f"{value / 1_000:.1f}K"
    return f"{value:,}"


class Canvas:
    """A drawing surface that takes design-grid coordinates."""

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.image = Image.new("RGB", (width * DRAW_SCALE, height * DRAW_SCALE), BACKGROUND)
        self.draw = ImageDraw.Draw(self.image)

    @staticmethod
    def _scaled(values):
        return tuple(round(value * DRAW_SCALE) for value in values)

    def box(self, box, fill, radius=16):
        self.draw.rounded_rectangle(self._scaled(box), radius=radius * DRAW_SCALE, fill=fill)

    def text(self, position, value, size, fill=WHITE, bold=False, anchor="la", max_width=None):
        """Draw text, shortening it with an ellipsis if it exceeds max_width."""
        font = _font(size * DRAW_SCALE, bold)
        value = str(value)
        if max_width and font.getlength(value) > max_width * DRAW_SCALE:
            while value and font.getlength(value + "…") > max_width * DRAW_SCALE:
                value = value[:-1]
            value += "…"
        self.draw.text(self._scaled(position), value, font=font, fill=fill, anchor=anchor)

    def avatar(self, data, name, center, diameter):
        """A circular avatar, or the member's initial when there is no picture."""
        size = diameter * DRAW_SCALE
        try:
            picture = ImageOps.fit(Image.open(BytesIO(data)).convert("RGB"), (size, size))
        except (OSError, TypeError):
            picture = Image.new("RGB", (size, size), TRACK)
            ImageDraw.Draw(picture).text(
                (size / 2, size / 2), name[:1].upper() or "?", fill=WHITE,
                font=_font(size // 2, True), anchor="mm")

        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
        x, y = self._scaled(center)
        self.image.paste(picture, (x - size // 2, y - size // 2), mask)

    def ring(self, center, radius, width, progress, color=TEAL):
        """A circular progress bar starting at the top."""
        x, y = center
        bounds = self._scaled((x - radius, y - radius, x + radius, y + radius))
        self.draw.arc(bounds, 0, 360, fill=TRACK, width=width * DRAW_SCALE)
        if progress > 0:
            self.draw.arc(bounds, -90, -90 + 360 * min(progress, 1), fill=color, width=width * DRAW_SCALE)

    def to_png(self):
        size = (round(self.width * OUTPUT_SCALE), round(self.height * OUTPUT_SCALE))
        output = BytesIO()
        self.image.resize(size, Image.Resampling.LANCZOS).save(output, "PNG")
        output.seek(0)
        return output


async def _avatar_data(member):
    if member is None:
        return None
    try:
        return await member.display_avatar.replace(size=256).read()
    except Exception:  # a missing picture must never break the card
        return None


# ---- Rank card

def _draw_rank(guild_name, name, avatar, total_xp, level, current_xp, needed_xp, position):
    card = Canvas(RANK_WIDTH, 300)
    card.box((16, 16, 884, 284), SURFACE, 28)

    progress = current_xp / needed_xp if needed_xp else 0
    card.ring((158, 150), 108, 14, progress)
    card.avatar(avatar, name, (158, 150), 176)
    card.box((113, 238, 203, 276), TEAL, 19)
    card.text((158, 257), f"{int(progress * 100)}%", 22, BACKGROUND, True, "mm")

    card.text((304, 44), name, 44, bold=True, max_width=550)
    card.text((306, 101), guild_name, 22, MUTED, max_width=550)

    stats = (
        (306, "Level", str(level), TEAL),
        (470, "Rank", f"#{position}" if position else "-", MEDALS.get(position, WHITE)),
        (680, "Total XP", short_number(total_xp), WHITE),
    )
    for x, label, value, color in stats:
        card.text((x, 146), label, 20, MUTED)
        card.text((x, 172), value, 42, color, True)

    card.text((306, 240), f"{needed_xp - current_xp:,} XP to level {level + 1}", 22)
    card.text((854, 240), f"{current_xp:,} / {needed_xp:,}", 22, MUTED, anchor="ra")
    return card.to_png()


async def create_rank_card(guild, member, total_xp, level, current_xp, needed_xp, rank_position):
    avatar = await _avatar_data(member)
    # Drawing is CPU work, so keep it off the bot's event loop.
    return await asyncio.to_thread(
        _draw_rank, guild.name, member.display_name, avatar,
        total_xp, level, current_xp, needed_xp, rank_position)


# ---- Leaderboard card

HEADER = 100
ROW = 76


def _draw_row(card, top, place, name, avatar, total_xp):
    level = calculate_level(total_xp)
    current, needed = progress_for(total_xp, level)
    middle = top + 34
    medal = MEDALS.get(place)

    card.box((12, top, 588, top + 68), SURFACE, 16)
    if medal:  # the top three get a coloured place badge
        card.box((24, middle - 19, 62, middle + 19), medal, 19)
    card.text((43, middle), place, 23, BACKGROUND if medal else MUTED, True, "mm")
    card.avatar(avatar, name, (102, middle), 52)

    # Name on the first line, level and its progress bar on the second.
    card.text((140, top + 22), name, 28, bold=True, anchor="lm", max_width=290)
    card.text((140, top + 50), f"Level {level}", 21, MUTED, anchor="lm")
    card.box((252, top + 47, 392, top + 54), TRACK, 3)
    if current:
        card.box((252, top + 47, 252 + max(7, 140 * current / needed), top + 54), TEAL, 3)

    card.text((572, middle - 11), short_number(total_xp), 29, medal or WHITE, True, "rm")
    card.text((572, middle + 17), "XP", 19, MUTED, anchor="rm")


def _draw_leaderboard(guild_name, entries, page, page_count, first_place):
    body = len(entries) * ROW or 150
    card = Canvas(BOARD_WIDTH, HEADER + body + 4)
    card.text((20, 16), "Leaderboard", 40, bold=True)
    card.text((22, 66), guild_name, 22, MUTED, max_width=420)
    card.text((580, 78), f"Page {page + 1} of {page_count}", 21, MUTED, anchor="rm")

    if not entries:
        card.box((12, HEADER, 588, HEADER + 138), SURFACE, 20)
        card.text((300, HEADER + 50), "No rankings yet", 30, bold=True, anchor="mm")
        card.text((300, HEADER + 94), "Send a message to earn your first XP.", 22, MUTED, anchor="mm")

    for index, entry in enumerate(entries):
        _draw_row(card, HEADER + index * ROW, first_place + index, *entry)
    return card.to_png()


async def create_leaderboard_card(guild, rows, page, total_members, page_size=10):
    members = [guild.get_member(user_id) for user_id, _ in rows]
    avatars = await asyncio.gather(*(_avatar_data(member) for member in members))
    entries = [
        (member.display_name if member else "Former member", avatar, total_xp)
        for member, avatar, (_, total_xp) in zip(members, avatars, rows)
    ]
    page_count = max(1, -(-total_members // page_size))
    return await asyncio.to_thread(
        _draw_leaderboard, guild.name, entries, page, page_count, page * page_size + 1)
