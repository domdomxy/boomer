"""Compact, mobile-friendly Pillow cards for rank and leaderboard commands."""
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

WIDTH = 900
BG_TOP = (15, 19, 32)
BG_BOTTOM = (25, 33, 53)
PANEL = (29, 38, 59)
ROW = (36, 47, 70)
WHITE = (245, 247, 252)
MUTED = (151, 165, 190)
ACCENT = (119, 139, 255)
GOLD = (255, 202, 105)
SILVER = (197, 210, 229)
BRONZE = (211, 151, 111)


def _font(size, bold=False):
    candidates = (
        ["C:/Windows/Fonts/seguisb.ttf", "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold else
        ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


def _background(height):
    image = Image.new("RGB", (WIDTH, height), BG_TOP)
    pixels = image.load()
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(round(BG_TOP[i] * (1 - t) + BG_BOTTOM[i] * t) for i in range(3))
        for x in range(WIDTH):
            pixels[x, y] = color
    return image


def _rounded(draw, box, radius=18, fill=PANEL):
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def _fit(draw, value, font, max_width):
    value = str(value)
    if draw.textbbox((0, 0), value, font=font)[2] <= max_width:
        return value
    while value and draw.textbbox((0, 0), value + "…", font=font)[2] > max_width:
        value = value[:-1]
    return value + "…"


def _avatar(canvas, avatar_bytes, x, y, size, border=ACCENT):
    avatar = None
    if avatar_bytes:
        try:
            avatar = Image.open(BytesIO(avatar_bytes)).convert("RGBA")
        except Exception:
            pass
    if avatar is None:
        avatar = Image.new("RGBA", (size, size), (67, 81, 111, 255))
        d = ImageDraw.Draw(avatar)
        d.ellipse((size*.30, size*.14, size*.70, size*.54), fill=(185, 195, 215, 255))
        d.rounded_rectangle((size*.16, size*.55, size*.84, size*1.08), radius=size*.24, fill=(185, 195, 215, 255))
    avatar = ImageOps.fit(avatar, (size, size), centering=(.5, .5))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size-1, size-1), fill=255)
    ImageDraw.Draw(canvas).ellipse((x-3, y-3, x+size+3, y+size+3), fill=border)
    canvas.paste(avatar, (x, y), mask)


async def _avatar_bytes(member):
    if member is None:
        return None
    try:
        return await member.display_avatar.replace(size=128).read()
    except Exception:
        return None


def _png(image):
    output = BytesIO()
    image.save(output, "PNG", optimize=True)
    output.seek(0)
    return output


async def create_leaderboard_card(guild, rows, page, total_members, page_size=10):
    # 900px wide and a short header keep the whole card legible in a phone feed.
    header_h, row_h, bottom_pad = 112, 61, 20
    height = header_h + max(1, len(rows)) * row_h + bottom_pad
    image = _background(height)
    draw = ImageDraw.Draw(image)

    draw.text((34, 22), "LEADERBOARD", font=_font(31, True), fill=WHITE)
    server = _fit(draw, guild.name, _font(16), 560)
    draw.text((36, 66), server, font=_font(16), fill=MUTED)
    page_text = f"{page + 1}  /  {max(1, (total_members + page_size - 1) // page_size)}"
    page_font = _font(17, True)
    page_w = draw.textbbox((0, 0), page_text, font=page_font)[2]
    draw.text((WIDTH - 36 - page_w, 39), page_text, font=page_font, fill=ACCENT)

    if not rows:
        _rounded(draw, (24, header_h, WIDTH-24, height-16), 18)
        draw.text((48, header_h + 38), "No rankings yet", font=_font(23, True), fill=WHITE)
        draw.text((48, header_h + 73), "Chat to earn your first XP.", font=_font(16), fill=MUTED)
    else:
        for index, (user_id, total_xp) in enumerate(rows):
            rank = page * page_size + index + 1
            y = header_h + index * row_h
            _rounded(draw, (24, y, WIDTH-24, y + row_h - 7), 13, ROW if index % 2 == 0 else PANEL)
            rank_color = GOLD if rank == 1 else SILVER if rank == 2 else BRONZE if rank == 3 else MUTED
            rank_font = _font(18, True)
            rank_label = f"{rank:02}"
            draw.text((40, y+16), rank_label, font=rank_font, fill=rank_color)
            member = guild.get_member(user_id)
            await_data = await _avatar_bytes(member)
            _avatar(image, await_data, 88, y+7, 39, rank_color if rank <= 3 else ACCENT)
            name = member.display_name if member else "Former member"
            draw.text((143, y+15), _fit(draw, name, _font(18, True), 390), font=_font(18, True), fill=WHITE)
            level = _level_for_xp(total_xp)
            level_text = f"LVL {level}"
            lf = _font(14, True)
            _rounded(draw, (568, y+13, 660, y+43), 10, (48, 61, 91))
            draw.text((580, y+20), level_text, font=lf, fill=ACCENT)
            xp_text = f"{total_xp:,} XP"
            xp_font = _font(17, True)
            xp_w = draw.textbbox((0, 0), xp_text, font=xp_font)[2]
            draw.text((WIDTH-43-xp_w, y+16), xp_text, font=xp_font, fill=WHITE)

    return _png(image)


def _level_for_xp(total_xp):
    level = 0
    while total_xp >= 100 * (level + 1) + 25 * (level + 1) * level:
        level += 1
    return level


async def create_rank_card(guild, member, total_xp, level, current_xp, needed_xp, rank_position, total_members):
    height = 370
    image = _background(height)
    draw = ImageDraw.Draw(image)

    draw.text((32, 24), "YOUR RANK", font=_font(27, True), fill=WHITE)
    server = _fit(draw, guild.name, _font(15), 600)
    draw.text((34, 62), server, font=_font(15), fill=MUTED)

    _rounded(draw, (24, 101, WIDTH-24, 345), 22)
    avatar_data = await _avatar_bytes(member)
    _avatar(image, avatar_data, 52, 132, 94)

    name_font = _font(25, True)
    name = _fit(draw, member.display_name, name_font, 430)
    draw.text((170, 132), name, font=name_font, fill=WHITE)
    draw.text((172, 176), f"LEVEL {level}", font=_font(19, True), fill=ACCENT)
    draw.text((172, 211), f"{total_xp:,} XP", font=_font(17, True), fill=MUTED)

    rank_label = f"#{rank_position}" if rank_position else "-"
    rank_font = _font(37, True)
    rank_w = draw.textbbox((0, 0), rank_label, font=rank_font)[2]
    draw.text((WIDTH-54-rank_w, 137), rank_label, font=rank_font, fill=GOLD)
    rank_caption = "SERVER RANK"
    cap_font = _font(12, True)
    cap_w = draw.textbbox((0, 0), rank_caption, font=cap_font)[2]
    draw.text((WIDTH-54-cap_w, 181), rank_caption, font=cap_font, fill=MUTED)

    percent = min(1.0, current_xp / needed_xp) if needed_xp else 1.0
    left, top, right, bottom = 52, 267, WIDTH-52, 283
    _rounded(draw, (left, top, right, bottom), 8, (58, 69, 91))
    if percent > 0:
        _rounded(draw, (left, top, left + max(12, int((right-left)*percent)), bottom), 8, ACCENT)
    progress = f"{current_xp:,} / {needed_xp:,} XP"
    draw.text((52, 299), progress, font=_font(14, True), fill=WHITE)
    pct = f"{int(percent*100)}%"
    pct_w = draw.textbbox((0, 0), pct, font=_font(14, True))[2]
    draw.text((WIDTH-52-pct_w, 299), pct, font=_font(14, True), fill=MUTED)
    return _png(image)
