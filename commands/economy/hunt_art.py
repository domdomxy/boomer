"""Draws the hunting scene."""
import io

from PIL import Image, ImageDraw

from .games import COLUMNS, ROWS

W, H = 800, 480
TOP = 180  # where the meadow starts
CELL_W, CELL_H = W // COLUMNS, (H - TOP) // ROWS


def _scenery(d):
    for y in range(TOP):  # sunset sky
        t = y / TOP
        d.line([(0, y), (W, y)], fill=(int(90 + 160 * t), int(130 + 70 * t), int(200 - 60 * t)))
    d.ellipse([620, 30, 690, 100], fill=(255, 232, 160))
    d.polygon([(0, TOP), (170, 70), (340, TOP)], fill=(96, 110, 140))
    d.polygon([(230, TOP), (470, 50), (700, TOP)], fill=(78, 92, 122))
    for i in range(17):
        x, height = i * 50, 55 + (i * 37) % 45
        d.polygon([(x - 34, TOP + 6), (x, TOP - height), (x + 34, TOP + 6)],
                  fill=(30, 74 + (i % 3) * 9, 52))
    d.rectangle([0, TOP, W, H], fill=(104, 150, 72))
    for i in range(260):  # grass tufts
        x, y = (i * 137) % W, TOP + (i * 89) % (H - TOP)
        d.line([(x, y), (x + 3, y - 8), (x + 6, y)], fill=(76, 122, 56), width=2)


def _animal(d, name, x, y):
    def oval(a, b, c, e, fill):
        d.ellipse([x + a, y + b, x + c, y + e], fill=fill, outline=(35, 25, 20), width=2)

    def line(*points, fill, width=5):
        d.line([(x + a, y + b) for a, b in points], fill=fill, width=width, joint="curve")

    eye = (20, 15, 10)
    d.ellipse([x - 36, y + 24, x + 36, y + 38], fill=(72, 112, 54))  # shadow
    if name == "rabbit":
        fur = (190, 180, 170)
        oval(8, -42, 19, -6, fur)
        oval(22, -40, 33, -4, fur)
        oval(-30, -4, 18, 30, fur)
        oval(2, -16, 36, 16, fur)
        oval(-38, 4, -22, 20, (250, 250, 245))
        oval(22, -6, 27, -1, eye)
    elif name == "duck":
        line((-4, 22), (-4, 34), fill=(230, 140, 40))
        line((10, 22), (10, 34), fill=(230, 140, 40))
        oval(-34, -4, 22, 28, (140, 100, 70))
        oval(4, -26, 32, 2, (40, 120, 80))
        d.polygon([(x + 29, y - 15), (x + 47, y - 10), (x + 29, y - 5)], fill=(240, 180, 40))
        oval(-22, 4, 10, 20, (110, 78, 55))
        oval(20, -18, 25, -13, eye)
    elif name == "boar":
        fur = (92, 66, 52)
        for a in (-24, -10, 10, 22):
            line((a, 14), (a, 34), fill=(60, 42, 34), width=7)
        oval(-38, -18, 24, 24, fur)
        oval(8, -14, 46, 22, fur)
        d.polygon([(x + 14, y - 10), (x + 18, y - 28), (x + 28, y - 12)], fill=fur)
        oval(36, 0, 52, 16, (180, 130, 115))
        line((36, 16), (44, 22), (46, 12), fill=(245, 240, 220), width=3)
        oval(28, -4, 33, 1, eye)
    else:  # deer and golden stag
        gold = name == "golden stag"
        fur = (232, 184, 48) if gold else (166, 112, 66)
        horn = (255, 236, 150) if gold else (222, 205, 170)
        for a in (-24, -12, 8, 18):
            line((a, 8), (a, 36), fill=fur, width=6)
        oval(-34, -12, 22, 18, fur)
        line((14, 2), (26, -26), fill=fur, width=14)
        oval(16, -40, 44, -20, fur)
        line((24, -36), (16, -56), (6, -62), fill=horn, width=4)
        line((30, -38), (36, -58), (48, -64), fill=horn, width=4)
        line((17, -54), (22, -66), fill=horn, width=4)
        line((35, -54), (30, -66), fill=horn, width=4)
        oval(32, -34, 36, -30, eye)
        if gold:
            for a, b in ((-42, -34), (50, -8), (-6, -44)):
                line((a - 6, b), (a + 6, b), fill=(255, 250, 200), width=2)
                line((a, b - 6), (a, b + 6), fill=(255, 250, 200), width=2)


def render(hunt):
    """PNG of the current state, as a file-like object."""
    image = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(image)
    _scenery(d)
    for column in range(1, COLUMNS):
        d.line([(column * CELL_W, TOP), (column * CELL_W, H)], fill=(128, 172, 94))
    for row in range(1, ROWS):
        d.line([(0, TOP + row * CELL_H), (W, TOP + row * CELL_H)], fill=(128, 172, 94))

    def centre(cell):
        return cell[0] * CELL_W + CELL_W // 2, TOP + cell[1] * CELL_H + CELL_H // 2

    tx, ty = centre(hunt.target)
    if hunt.state != "escaped":
        _animal(d, hunt.animal, tx, ty)
    ax, ay = centre(hunt.aim)
    red = (225, 45, 45)
    d.ellipse([ax - 46, ay - 46, ax + 46, ay + 46], outline=red, width=4)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        d.line([(ax + dx * 30, ay + dy * 30), (ax + dx * 62, ay + dy * 62)], fill=red, width=4)
    if hunt.state == "hit":
        for a, b in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            d.line([(tx + a * 20, ty + b * 20), (tx + a * 56, ty + b * 56)], fill=(255, 240, 90), width=7)
    for shot in range(hunt.shots):  # remaining ammunition
        x = 18 + shot * 24
        d.rounded_rectangle([x, 20, x + 14, 56], radius=6, fill=(240, 196, 70), outline=(60, 45, 20), width=2)

    data = io.BytesIO()
    image.save(data, "PNG")
    data.seek(0)
    return data
