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

BACKGROUND = (19, 21, 31)
SURFACE = (32, 36, 52)
TRACK = (56, 62, 86)
WHITE = (246, 247, 252)
MUTED = (170, 178, 204)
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

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.image = Image.new("RGBA", (width * DRAW_SCALE, height * DRAW_SCALE))
        self.draw = ImageDraw.Draw(self.image)
        # Transparent corners sit well on both Discord themes.
        self.box((0, 0, width, height), BACKGROUND, 28)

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

def _draw_rank(guild_name, name, avatar, level, current_xp, needed_xp, standings):
    card = Canvas(WIDTH, 380)
    accent = tier_color(level)
    progress = current_xp / needed_xp if needed_xp else 0

    card.circle((96, 92), 68, accent)
    card.circle((96, 92), 63, BACKGROUND)
    card.avatar(avatar, name, (96, 92), 118)
    card.text((188, 56), name, 40, bold=True, anchor="lm", max_width=384)
    card.text((188, 100), f"Level {level}", 30, accent, True, "lm", max_width=384)
    card.text((188, 136), guild_name, 22, MUTED, anchor="lm", max_width=384)

    columns = ((28, 196), (216, 384), (404, 572))
    labels = ("This week", "This month", "Overall")
    for (left, right), label, (position, xp) in zip(columns, labels, standings):
        middle = (left + right) / 2
        card.box((left, 176, right, 286), SURFACE, 18)
        card.text((middle, 199), label, 22, MUTED, anchor="mm")
        card.text((middle, 236), f"#{position}" if position else "-", 40,
                  MEDALS.get(position, WHITE), True, "mm", max_width=156)
        card.text((middle, 268), f"{short_number(xp)} XP", 21, MUTED, anchor="mm", max_width=156)

    card.bar((28, 300, 572, 326), progress, accent)
    card.text((30, 354), f"{short_number(needed_xp - current_xp)} XP to level {level + 1}",
              24, bold=True, anchor="lm")
    card.text((570, 354), f"{short_number(current_xp)} / {short_number(needed_xp)}",
              24, MUTED, anchor="rm")
    return card.to_png()


async def create_rank_card(guild, member, level, current_xp, needed_xp, standings):
    avatar = await _avatar_data(member)
    # Drawing is CPU work, so keep it off the bot's event loop.
    return await asyncio.to_thread(
        _draw_rank, guild.name, member.display_name, avatar,
        level, current_xp, needed_xp, standings)


# ---- Leaderboard card

HEADER = 92
PODIUM = 270
ROW = 72
# place -> (left edge, how far the column is pushed down, avatar diameter)
COLUMNS = {2: (20, 32, 76), 1: (210, 0, 96), 3: (400, 32, 76)}


def _draw_podium(card, place, name, avatar, xp, total_xp):
    left, drop, diameter = COLUMNS[place]
    center, top = left + 90, HEADER + drop
    medal = MEDALS[place]
    level = calculate_level(total_xp)
    avatar_y = top + 14 + diameter / 2

    card.box((left, top, left + 180, HEADER + PODIUM - 12), SURFACE, 20)
    card.circle((center, avatar_y), diameter / 2 + 5, medal)
    card.avatar(avatar, name, (center, avatar_y), diameter)
    badge_y = avatar_y + diameter / 2
    card.circle((center, badge_y), 18, medal)
    card.text((center, badge_y), place, 24, BACKGROUND, True, "mm")

    text_y = badge_y + 38
    card.text((center, text_y), name, 25, bold=True, anchor="mm", max_width=164)
    card.text((center, text_y + 34), f"{short_number(xp)} XP", 25, medal, True, "mm")
    card.text((center, text_y + 66), f"Level {level}", 22, tier_color(level), anchor="mm")


def _draw_row(card, top, place, name, avatar, xp, total_xp):
    level = calculate_level(total_xp)
    current, needed = progress_for(total_xp, level)
    accent = tier_color(level)
    middle = top + 32
    medal = MEDALS.get(place)

    card.box((12, top, 588, top + 64), SURFACE, 16)
    card.text((44, middle), place, 24, medal or MUTED, True, "mm", max_width=56)
    card.avatar(avatar, name, (102, middle), 48)

    card.text((140, top + 21), name, 27, bold=True, anchor="lm", max_width=300)
    card.text((140, top + 47), f"Level {level}", 21, accent, anchor="lm")
    card.bar((260, top + 43, 440, top + 51), current / needed, accent)

    card.text((570, top + 21), short_number(xp), 28, medal or WHITE, True, "rm")
    card.text((570, top + 47), "XP", 20, MUTED, anchor="rm")


TITLES = {"weekly": "This week", "monthly": "This month", "overall": "All time"}


def _draw_leaderboard(guild_name, entries, page, page_count, first_place, period="overall"):
    # The first page opens with a podium; every other place is a row.
    podium = entries[:3] if first_place == 1 else []
    rows = entries[len(podium):]
    rows_top = HEADER + (PODIUM if podium else 0)
    height = rows_top + len(rows) * ROW + 6 if entries else HEADER + 160

    card = Canvas(WIDTH, height)
    card.text((24, 18), TITLES[period], 40, bold=True)
    card.text((26, 74), guild_name, 22, MUTED, anchor="lm", max_width=380)
    card.text((576, 74), f"Page {page + 1} of {page_count}", 22, MUTED, anchor="rm")

    if not entries:
        card.box((12, HEADER, 588, HEADER + 148), SURFACE, 20)
        card.text((300, HEADER + 54), "No rankings yet", 30, bold=True, anchor="mm")
        card.text((300, HEADER + 100), "Send a message to earn your first XP.", 23, MUTED, anchor="mm")

    for place, entry in enumerate(podium, start=1):
        _draw_podium(card, place, *entry)
    for index, entry in enumerate(rows):
        _draw_row(card, rows_top + index * ROW, first_place + len(podium) + index, *entry)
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
        _draw_leaderboard, guild.name, entries, page, page_count, page * page_size + 1, period)
