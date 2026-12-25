"""Rank and leaderboard images.

Both cards use a 600-wide design grid so text stays readable when Discord
shrinks them to fit a phone. They are drawn at 3x and saved at 2x, which
smooths every edge. The accent colour follows the member's level tier.
"""
import asyncio
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .progression import calculate_level, progress_for

WIDTH = 600
DRAW_SCALE = 3
OUTPUT_SCALE = 2

BACKGROUND = (34, 35, 39)
SURFACE = (45, 47, 53)
WELL = (25, 26, 29)  # inset behind the numbers in the rank card's side panels
TRACK = (58, 60, 67)
WHITE = (246, 247, 252)
MUTED = (150, 152, 160)
GOLD = (255, 200, 72)
SILVER = (200, 212, 236)
BRONZE = (230, 146, 96)
MEDALS = {1: GOLD, 2: SILVER, 3: BRONZE}
TIERS = (  # (first level, accent colour), highest first
    (35, (255, 146, 82)),   # orange
    (20, (255, 118, 184)),  # pink
    (10, (178, 142, 255)),  # violet
    (5, (86, 188, 255)),    # blue
    (0, (76, 222, 172)),    # mint
)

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


def tier_color(level):
    return next(color for first, color in TIERS if level >= first)


def short_number(value):
    """1234 -> 1,234 and 25400 -> 25.4K, so large totals still fit."""
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 10_000:
        return f"{value / 1_000:.1f}K"
    return f"{value:,}"


class Canvas:
    """A drawing surface that takes design-grid coordinates."""

    def __init__(self, width, height, background=True):
        self.width = width
        self.height = height
        self.image = Image.new("RGBA", (width * DRAW_SCALE, height * DRAW_SCALE))
        self.draw = ImageDraw.Draw(self.image)
        # Transparent corners sit well on both Discord themes.
        if background:  # the rank card draws separate panels instead
            self.box((0, 0, width, height), BACKGROUND, 20)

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

    def circle(self, center, radius, fill):
        x, y = center
        self.draw.ellipse(self._scaled((x - radius, y - radius, x + radius, y + radius)), fill=fill)

    def bar(self, box, progress, color):
        """A rounded progress bar; any progress at all shows at least a dot."""
        left, top, right, bottom = box
        height = bottom - top
        self.box(box, TRACK, height / 2)
        if progress > 0:
            filled = max(height, (right - left) * min(progress, 1))
            self.box((left, top, left + filled, bottom), color, height / 2)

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

def _draw_rank(name, avatar, level, current_xp, needed_xp, standings):
    """A profile panel with the rankings, then Level and XP panels beside it."""
    card = Canvas(WIDTH, 176, background=False)
    accent = tier_color(level)
    position, weekly_position, weekly_xp = standings

    card.box((0, 0, 418, 176), BACKGROUND, 18)
    card.avatar(avatar, name, (70, 82), 100)
    card.text((144, 54), name, 32, accent, True, "ls", max_width=258)

    columns = (
        (182, ("SERVER", "RANK"), f"#{short_number(position)}" if position else "-", MEDALS.get(position, WHITE)),
        (272, ("WEEKLY", "RANK"), f"#{short_number(weekly_position)}" if weekly_position else "-",
         MEDALS.get(weekly_position, WHITE)),
        (362, ("WEEKLY", "XP"), f"{weekly_xp:,}" if weekly_xp < 100_000 else short_number(weekly_xp), WHITE),
    )
    for center, (first, second), value, color in columns:
        card.text((center, 78), first, 15, MUTED, anchor="mm")
        card.text((center, 96), second, 15, MUTED, anchor="mm")
        card.text((center, 128), value, 27, color, anchor="mm", max_width=86)

    card.bar((18, 154, 400, 162), current_xp / needed_xp if needed_xp else 0, accent)

    for top, label in ((0, "LEVEL"), (92, "XP")):
        card.box((426, top, 600, top + 84), BACKGROUND, 18)
        card.text((513, top + 23), label, 16, MUTED, True, "mm")
        card.box((440, top + 40, 586, top + 72), WELL, 8)
    card.text((513, 56), level, 23, accent, True, "mm")

    # Current XP stands out; the amount needed follows it, and both stay centred.
    current, needed = short_number(current_xp), f" / {short_number(needed_xp)}"
    current_width = _font(21 * DRAW_SCALE, True).getlength(current) / DRAW_SCALE
    needed_width = _font(16 * DRAW_SCALE, True).getlength(needed) / DRAW_SCALE
    left = 513 - (current_width + needed_width) / 2
    card.text((left, 155), current, 21, bold=True, anchor="ls")
    card.text((left + current_width, 155), needed, 16, MUTED, True, "ls")
    return card.to_png()


async def create_rank_card(member, level, current_xp, needed_xp, standings):
    """standings is (server rank, weekly rank, weekly XP); a rank is None with no XP."""
    avatar = await _avatar_data(member)
    # Drawing is CPU work, so keep it off the bot's event loop.
    return await asyncio.to_thread(
        _draw_rank, member.display_name, avatar, level, current_xp, needed_xp, standings)


# ---- Leaderboard card

HEADER = 72
ROW = 56


def _draw_row(card, top, place, name, avatar, xp, total_xp):
    level = calculate_level(total_xp)
    middle = top + ROW / 2
    medal = MEDALS.get(place)

    if medal:  # the top three get a raised row instead of a separate podium
        card.box((12, top + 2, 588, top + ROW - 2), SURFACE, 14)
    card.text((44, middle), place, 24, medal or MUTED, True, "mm", max_width=52)
    card.avatar(avatar, name, (98, middle), 40)
    card.text((130, middle), name, 25, bold=True, anchor="lm", max_width=228)
    card.text((442, middle), f"Level {level}", 20, tier_color(level), anchor="rm")
    card.text((570, middle), short_number(xp), 26, medal or WHITE, True, "rm")


TITLES = {"weekly": "This week", "monthly": "This month", "overall": "All time"}


def _draw_leaderboard(entries, page, page_count, first_place, period="overall"):
    height = HEADER + (len(entries) * ROW + 12 if entries else 96)
    card = Canvas(WIDTH, height)
    card.text((28, 38), TITLES[period], 32, bold=True, anchor="lm")
    if entries:  # names the number column once, so rows don't repeat "XP"
        card.text((570, 40), "XP", 20, MUTED, True, "rm")
    if page_count > 1:
        card.text((442, 40), f"Page {page + 1} of {page_count}", 20, MUTED, anchor="rm")

    if not entries:
        card.text((300, HEADER + 24), "No rankings yet", 28, bold=True, anchor="mm")
        card.text((300, HEADER + 60), "Send a message to earn your first XP.", 22, MUTED, anchor="mm")

    for index, entry in enumerate(entries):
        _draw_row(card, HEADER + index * ROW, first_place + index, *entry)
    return card.to_png()


async def create_leaderboard_card(guild, rows, page, total_members, page_size=10, period="overall"):
    members = [guild.get_member(user_id) for user_id, _, _ in rows]
    avatars = await asyncio.gather(*(_avatar_data(member) for member in members))
    entries = [
        (member.display_name if member else "Former member", avatar, xp, total_xp)
        for member, avatar, (_, xp, total_xp) in zip(members, avatars, rows)
    ]
    page_count = max(1, -(-total_members // page_size))
    return await asyncio.to_thread(
        _draw_leaderboard, entries, page, page_count, page * page_size + 1, period)
