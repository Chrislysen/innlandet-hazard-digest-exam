"""Draws the home-screen icons in app/icons/ from the mark in the header of app/index.html.

The mark there is an inline SVG on a 32 x 32 grid:
  rect 32 x 32, corner radius 8, fill #2dd4bf
  path "M5 22l7-10 5 7 3-4 7 7z"             fill #0b1220  (the mountain)
  path "M5 27q3-2.4 6 0t6 0 6 0 4 0"          stroke #0b1220, width 2, round caps, no fill  (the water line)
The same shapes are drawn here with Pillow at four times the size and scaled down, so the output is the same every time.

  python scripts/make_icons.py

Writes icon-192.png and icon-512.png (the mark as in the header, rounded corners transparent) and icon-maskable-512.png
(a full square of the teal with the mark scaled to sit inside the central circle that launchers always keep).
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "app" / "icons"
TEAL = (0x2D, 0xD4, 0xBF, 255)
INK = (0x0B, 0x12, 0x20, 255)
GRID = 32
RADIUS = 8
MOUNTAIN = [(5, 22), (12, 12), (17, 19), (20, 15), (27, 22)]
STROKE = 2
SUPER = 4
SAFE_RADIUS = 0.4        # launchers keep a circle of 40 % of the side around the middle; the mark must stay inside it
FIT = 0.96               # a little room inside that circle


def wave_points(step: float = 0.04) -> list[tuple[float, float]]:
    """The water line: M5 27 q3-2.4 6 0 t6 0 6 0 4 0, as dense points along its three quadratic pieces."""
    segs = []
    x, y = 5.0, 27.0
    cx, cy = x + 3, y - 2.4
    segs.append(((x, y), (cx, cy), (x + 6, y)))         # q3-2.4 6 0
    x += 6
    for dx in (6, 6, 4):                                # t6 0, t6 0, t4 0: the control point mirrors the one before
        cx, cy = 2 * x - cx, 2 * y - cy
        segs.append(((x, y), (cx, cy), (x + dx, y)))
        x += dx
    pts = []
    for (x0, y0), (x1, y1), (x2, y2) in segs:
        n = max(2, int(math.hypot(x2 - x0, y2 - y0) / step))
        for i in range(n + 1):
            t = i / n
            pts.append(((1 - t) ** 2 * x0 + 2 * (1 - t) * t * x1 + t * t * x2,
                        (1 - t) ** 2 * y0 + 2 * (1 - t) * t * y1 + t * t * y2))
    return pts


def mark_box(wave) -> tuple[float, float, float, float]:
    """Smallest box around the mountain and the water line, stroke width included."""
    xs = [p[0] for p in MOUNTAIN] + [p[0] for p in wave]
    ys = [p[1] for p in MOUNTAIN] + [p[1] for p in wave]
    r = STROKE / 2
    return min(xs) - r, min(ys) - r, max(xs) + r, max(ys) + r


def draw(size: int, maskable: bool = False) -> Image.Image:
    wave = wave_points()
    big = size * SUPER
    if maskable:
        x0, y0, x1, y1 = mark_box(wave)
        half_diag = math.hypot(x1 - x0, y1 - y0) / 2
        unit = SAFE_RADIUS * big * FIT / half_diag
        ox = big / 2 - unit * (x0 + x1) / 2
        oy = big / 2 - unit * (y0 + y1) / 2
        img = Image.new("RGBA", (big, big), TEAL)
    else:
        unit = big / GRID
        ox = oy = 0.0
        img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def at(p):
        return ox + unit * p[0], oy + unit * p[1]

    if not maskable:
        d.rounded_rectangle([0, 0, big - 1, big - 1], radius=RADIUS * unit, fill=TEAL)
    d.polygon([at(p) for p in MOUNTAIN], fill=INK)
    r = STROKE / 2 * unit
    for p in wave:                                       # a round pen run along the line gives round caps and joins
        cx, cy = at(p)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=INK)
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, maskable in (("icon-192.png", 192, False), ("icon-512.png", 512, False),
                                 ("icon-maskable-512.png", 512, True)):
        draw(size, maskable).save(OUT / name, format="PNG")
        print("wrote", OUT / name)


if __name__ == "__main__":
    main()
