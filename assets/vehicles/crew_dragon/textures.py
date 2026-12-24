"""Paints Crew Dragon's textures from nothing. See README.md."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).parent.parent))
from paint import brushed, drawn, foil, noise, normal, out, save

MARKS = Path(__file__).parent / "marks"

# The capsule's skin, unrolled: across is the angle from +y towards the zenith, down is from the
# seam at the nose back to the heat shield. build.py lays it on with the same numbers.
W, H = 4096, 1536
FRONT, BACK = -0.45, -3.45
X = [-0.45, -0.9, -1.5, -2.2, -2.9, -3.45]
R = [1.10, 1.30, 1.53, 1.75, 1.90, 1.97]


class Skin:
    """Draws in metres on the curved skin."""

    def __init__(self, mode, fill):
        self.im = Image.new(mode, (W, H), fill)
        self.d = ImageDraw.Draw(self.im)

    def at(self, angle, x, across=0.0, along=0.0):
        x = x + along
        r = np.interp(-x, [-v for v in X], R)
        u = (angle / 360 + across / (2 * np.pi * r)) % 1
        return u * W, (x - FRONT) / (BACK - FRONT) * H

    def shape(self, angle, x, points, fill):
        """Points are metres to the left as seen from outside with the nose up, and forward."""
        p = np.array([self.at(angle, x, a, b) for a, b in points])
        if np.ptp(p[:, 0]) > W / 2:
            p[p[:, 0] < W / 2, 0] += W
        for shift in (0, -W):
            self.d.polygon([(a + shift, b) for a, b in p], fill=fill)

    def oval(self, angle, x, a, b, fill, across=0.0, along=0.0, lean=0.0):
        t = np.linspace(0, 2 * np.pi, 40)
        p, q = a * np.cos(t), b * np.sin(t)
        c, s = np.cos(lean), np.sin(lean)
        self.shape(angle, x, np.column_stack([across + c * p - s * q, along + s * p + c * q]), fill)

    def line(self, points, fill, width):
        """Through (angle, x) pairs that do not cross angle zero."""
        self.d.line([self.at(a, x) for a, x in points], fill=fill, width=width, joint="curve")

    def frame(self, angle, x, w, h, r, fill, width):
        """A rounded rectangle."""
        t = np.linspace(0, np.pi / 2, 7)
        p = []
        for sx, sy, k in ((1, 1, 0), (-1, 1, 1), (-1, -1, 2), (1, -1, 3)):
            for v in t + k * np.pi / 2:
                p.append((sx * (w / 2 - r) + r * np.cos(v), sy * (h / 2 - r) + r * np.sin(v)))
        p = [self.at(angle, x, a, b) for a, b in [*p, p[0]]]
        self.d.line(p, fill=fill, width=width, joint="curve")


def clusters():
    return [(sign * 90 + turn * 30, turn * sign) for sign in (1, -1) for turn in (1, -1)]


def skin():
    paint, height = Skin("RGB", (226, 226, 222)), Skin("L", 128)
    shine = Skin("L", 118)

    def seam(points, bolts=0.07):
        paint.line(points, (188, 187, 181), 3)
        height.line(points, 92, 4)
        for (a0, x0), (a1, x1) in zip(points, points[1:], strict=False):
            r = np.interp(-(x0 + x1) / 2, [-v for v in X], R)
            n = int(np.hypot(np.radians(a1 - a0) * r, x1 - x0) / bolts)
            for i in range(n):
                f = (i + 0.5) / n
                for side in (-0.022, 0.022):
                    along = side if abs(x1 - x0) < 0.02 else 0
                    across = 0 if along else side
                    spot = (a0 + (a1 - a0) * f, x0 + (x1 - x0) * f, 0.006, 0.006)
                    paint.oval(*spot, (203, 202, 196), across, along)
                    height.oval(*spot, 146, across, along)

    for a in (62, 118, 242, 298):
        seam([(a, -0.5), (a, -1.7)])
    for a in (68, 112, 248, 292):
        seam([(a, -1.75), (a, -3.4)])
    for x in (-1.72, -2.95):
        seam([(52, x), (128, x)])
        seam([(232, x), (308, x)])
    for a in (0.6, 180):  # the valley between two engine pods
        seam([(a, -0.95), (a, -3.3)], 0.12)
        for skin_, ink, wide in ((paint, (194, 193, 187), 3), (height, 96, 4)):
            skin_.frame(a, -1.75, 0.62, 0.62, 0.30, ink, wide)
            skin_.frame(a, -2.45, 0.20, 0.20, 0.02, ink, wide)
            skin_.frame(a, -0.80, 0.34, 0.40, 0.03, ink, wide)
        paint.oval(a, -0.80, 0.075, 0.095, (14, 14, 16), 0.02)
        height.oval(a, -0.80, 0.075, 0.095, 40, 0.02)
    # The side hatch, below, between two windows.
    for skin_, ink, wide in ((paint, (150, 150, 146), 5), (height, 60, 8)):
        skin_.frame(270, -2.15, 0.98, 1.02, 0.16, ink, wide)
        skin_.frame(270, -2.15, 1.12, 1.16, 0.2, ink, 2)
    for a in (243, 297):
        paint.oval(a, -1.55, 0.20, 0.20, (196, 195, 190))
        paint.oval(a, -1.55, 0.165, 0.165, (52, 56, 60))
        paint.oval(a, -1.55, 0.145, 0.145, (20, 46, 66))
        shine.oval(a, -1.55, 0.145, 0.145, 14)
        height.oval(a, -1.55, 0.165, 0.165, 86)
    # Four groups of Dracos: two together and one behind, each firing out through a scarfed hole.
    for a, side in clusters():
        for cx, w, h in ((-1.98, 0.62, 0.50), (-2.52, 0.40, 0.42)):
            for skin_, ink, wide in ((paint, (176, 160, 128), 4), (height, 84, 4)):
                skin_.frame(a, cx, w, h, 0.02, ink, wide)
        for across, along, rx, ry, lean in (
            (0.11, 0.09, 0.105, 0.17, 0.55),
            (-0.13, 0.04, 0.085, 0.15, -0.75),
            (0.0, -0.46, 0.085, 0.14, 1.15),
        ):
            for grow, ink, low in ((0.022, (108, 98, 84), 100), (0.0, (22, 20, 19), 30)):
                spot = (a, -2.0, rx + grow, ry + grow)
                paint.oval(*spot, ink, side * across, along, side * lean)
                height.oval(*spot, low, side * across, along, side * lean)
            for k in range(3):  # the bell inside, catching light on one wall
                s = 0.62 - 0.17 * k
                ink = (70 + 34 * k, 62 + 30 * k, 54 + 26 * k) if k < 2 else (26, 24, 22)
                spot = (a, -2.0, rx * s, ry * s)
                paint.oval(*spot, ink, side * across * 1.12, along - 0.015, side * lean)
    # Attachment points and access panels.
    for a in range(5, 360, 14):
        for x in (-3.05, -3.3):
            paint.oval(a, x, 0.013, 0.013, (180, 179, 173))
            height.oval(a, x, 0.013, 0.013, 152)
    for a, x, w, h in ((90, -2.35, 0.5, 0.34), (78, -1.25, 0.24, 0.2), (103, -1.35, 0.2, 0.26),
                       (262, -1.25, 0.2, 0.2), (281, -1.3, 0.26, 0.2)):  # fmt: skip
        paint.frame(a, x, w, h, 0.05, (200, 199, 193), 2)
        height.frame(a, x, w, h, 0.05, 106, 3)

    def decal(im, angle, x, wide, turn):
        """`turn` is how far its top leans from the nose."""
        r = np.interp(-x, [-v for v in X], R)
        im = im.rotate(turn, expand=True, resample=Image.BICUBIC)
        size = (
            max(1, round(wide / (2 * np.pi * r) * W)),
            max(1, round(wide * im.height / im.width / (FRONT - BACK) * H)),
        )
        im = im.resize(size, Image.LANCZOS)
        u, v = paint.at(angle, x)
        paint.im.paste(im, (round(u - im.width / 2), round(v - im.height / 2)), im)

    flag = drawn(MARKS, "flag", 1000)
    logo = drawn(MARKS, "talaria", 700)
    ink = Image.new("RGBA", logo.size, (30, 34, 52, 255))
    ink.putalpha(logo.getchannel("A"))
    for angle in (36, 216):
        decal(flag, angle, -1.62, 0.56, 0)
    for angle in (144, 324):
        decal(ink, angle, -1.62, 0.36, 0)

    # Weathering: brown wash along the seams, streaks running aft, and a dull patchy white.
    base = np.asarray(paint.im, float) / 255
    a, b = noise((H, W), 60, 2), noise((H, W), (90, 5), 3)
    wash = np.asarray(height.im.filter(ImageFilter.GaussianBlur(9)), float) / 255 - 0.5
    dirt = np.clip(0.05 * a + 0.05 * (b - 0.4) + np.clip(-wash, 0, 1) * 0.6, 0, 0.3)
    base = base * (1 - dirt[..., None] * [0.75, 0.95, 1.25])
    save("skin_base", base)
    h = np.asarray(height.im.filter(ImageFilter.GaussianBlur(1.2)), float) / 255
    n = normal(h * 9 + noise((H, W), 26, 4) * 1.2, 0.5)
    Image.fromarray((np.clip(n, 0, 1) * 255).astype(np.uint8)).resize((W // 2, H // 2)).save(
        out / "skin_normal.png"
    )
    rough = np.asarray(shine.im.filter(ImageFilter.GaussianBlur(1)), float) / 255
    rough = np.clip(rough + 0.12 * a - 0.03, 0.04, 1)
    orm = np.dstack([np.ones_like(rough), rough, np.zeros_like(rough)])
    Image.fromarray((orm * 255).astype(np.uint8)).resize((W // 4, H // 4)).save(
        out / "skin_orm.png"
    )


def solar(w=2048, h=1280, columns=14, rows=12):
    """Half the trunk: strings of cells under glass, tan between the panels, black at the edges."""
    rand = np.random.default_rng(5)
    im = Image.new("RGB", (w, h), (13, 13, 15))
    d = ImageDraw.Draw(im)
    cw, ch = w / columns, (h - 80) / rows
    for r in range(rows):
        for c in range(columns):
            x, y = c * cw, 40 + r * ch
            t = rand.random()
            fill = (int(6 + 4 * t), int(9 + 6 * t), int(20 + 15 * t))
            d.rectangle([x + 2, y + 2, x + cw - 3, y + ch - 3], fill=fill)
            for m in range(1, 12):
                q = x + cw * m / 12
                d.line([(q, y + 3), (q, y + ch - 4)], fill=tuple(v + 9 for v in fill), width=1)
            d.line([(x + 2, y + ch / 2), (x + cw - 3, y + ch / 2)], fill=(34, 34, 38), width=2)
    for c in range(0, columns + 1, 2):
        d.line([(c * cw, 0), (c * cw, h)], fill=(92, 84, 70), width=3)
    for r in (0, rows // 2, rows):
        d.line([(0, 40 + r * ch), (w, 40 + r * ch)], fill=(120, 108, 88), width=4)
    for c in (2, 7, 12):  # junction boxes at each end
        for y in (6, h - 70):
            d.rectangle([c * cw - 34, y, c * cw + 34, y + 62], fill=(26, 26, 29))
            for i in range(4):
                spot = c * cw - 24 + i * 14
                d.rectangle([spot, y + 14, spot + 7, y + 22], fill=(170, 140, 70))
                d.rectangle([spot, y + 38, spot + 7, y + 46], fill=(150, 150, 152))
    im.save(out / "solar.png")


def radiator(w=1024, h=640, strips=16):
    """The other half: long white panels, one lapped over the next."""
    y, x = np.mgrid[:h, :w]
    q = (x / w * strips) % 1
    lap = np.clip((q - 0.965) / 0.035, 0, 1)
    tone = 0.84 + 0.05 * noise((h, w), 40, 6) - 0.55 * lap
    for band in (0.02, 0.5, 0.98):
        tone -= 0.2 * (np.abs(y / h - band) < 0.0022)
    save("radiator_base", tone[..., None] * np.array([1, 1, 0.985]))
    save("radiator_normal", normal(q * 3 - 3 * lap * q, 0.6))


def scuffed(w=1024, h=256):
    """The bare metal behind the pods: handled, wiped and riveted."""
    a, b = noise((h, w), 14, 7), noise((h, w), (3, 40), 8)
    tone = 0.46 + 0.22 * a + 0.12 * b
    save("scuffed_base", tone[..., None] * np.array([1, 1, 1.01]))
    save("scuffed_orm", np.dstack([np.ones_like(a), 0.34 + 0.3 * b, np.ones_like(a) * 0.9]))


skin(), solar(), radiator(), scuffed(), foil(512), brushed(256)
