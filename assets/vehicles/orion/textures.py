"""Paints Orion's textures from nothing. See README.md."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter

sys.path.insert(0, str(Path(__file__).parent.parent))
from paint import Skin, brushed, drawn, foil, noise, normal, out, save

MARKS = Path(__file__).parent / "marks"

# Three hulls, unrolled as `Skin` does: across is the angle from +y towards the zenith, down is aft.
# build.py lays them on with the same numbers.
CONE = (4096, 1280), [-0.38, -2.80], [0.98, 2.50]
SHROUD = (4096, 384), [-2.90, -4.12], [2.55, 2.55]
SERVICE = (4096, 1024), [-4.30, -7.55], [2.05, 2.05]


def small(a, size, name):
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    im.resize(size, Image.LANCZOS).save(out / f"{name}.png")


def finish(name, paint, height, shine, metal, bump):
    """Saves a painted hull, with grime along its seams and streaks along x."""
    w, h = paint.size
    cloud, streak = noise((h, w), 60, 2), noise((h, w), (70, 4), 3)
    low = np.asarray(height.im.filter(ImageFilter.GaussianBlur(7)), float) / 255 - 0.5
    dirt = np.clip(0.07 * cloud + 0.06 * (streak - 0.4) + np.clip(-low, 0, 1) * 0.5, 0, 0.3)
    base = np.asarray(paint.im, float) / 255 * (1 - dirt[..., None] * [0.8, 0.95, 1.1])
    save(f"{name}_base", base)
    lift = np.asarray(height.im.filter(ImageFilter.GaussianBlur(1)), float) / 255
    small(normal(lift * 8 + noise((h, w), 22, 4) * bump, 0.5), (w // 2, h // 2), f"{name}_normal")
    rough = np.clip(np.asarray(shine.im, float) / 255 + 0.1 * cloud - 0.03, 0.05, 1)
    metal = np.asarray(metal.im, float) / 255
    small(np.dstack([np.ones_like(rough), rough, metal]), (w // 2, h // 2), f"{name}_orm")


def hulls(shape, ink, rough, metal):
    return (
        Skin("RGB", ink, *shape),
        Skin("L", 128, *shape),
        Skin("L", rough, *shape),
        Skin("L", metal, *shape),
    )


def cone():
    """Tiles under metal tape: strips of teal, blue and violet, with bright squares in rows."""
    rand = np.random.default_rng(3)
    paint, height, shine, metal = hulls(CONE, (58, 82, 98), 96, 150)
    w, h = paint.size
    inks = np.array(
        [(84, 128, 140), (86, 108, 138), (112, 112, 142), (70, 136, 144), (112, 126, 142)]
    )
    rows = np.linspace(0, h, 34).astype(int)
    for a, b in zip(rows, rows[1:], strict=False):  # tape, laid round the cone in short lengths
        u = -rand.integers(0, 300)
        while u < w:
            long = int(rand.integers(120, 620))
            ink = inks[rand.choice(5, p=[0.3, 0.25, 0.2, 0.1, 0.15])] * rand.uniform(0.78, 1.16)
            paint.d.rectangle([u, a, u + long, b], fill=tuple(int(v) for v in ink))
            height.d.line([(u, a), (u, b)], fill=112, width=2)
            u += long
        height.d.line([(0, a), (w, a)], fill=108, width=2)
    for k, x in enumerate(np.linspace(-0.52, -2.7, 15)):  # squares of bright tape
        n = int(2 * np.pi * paint.girth(x) / 0.125)
        for i in range(n):
            if rand.random() < 0.66:
                a = 360 * (i + 0.5 * (k % 2)) / n
                s = 0.016
                paint.shape(a, x, [(-s, -s), (s, -s), (s, s), (-s, s)], (178, 196, 200))
                shine.shape(a, x, [(-s, -s), (s, -s), (s, s), (-s, s)], 50)
    for x in (-0.92, -1.62):  # the cover over the parachutes, and the join in the panels
        for skin, ink in ((paint, (26, 34, 40)), (height, 50)):
            skin.d.line([skin.at(0, x), (w, skin.at(0, x)[1])], fill=ink, width=5)
    for a in range(12, 372, 60):
        for skin, ink in ((paint, (30, 40, 48)), (height, 66)):
            skin.line([(a, -0.95), (a, -2.76)], ink, 4)

    for _ in range(60):  # plugs over the bolts
        a, x = rand.uniform(0, 360), rand.uniform(-2.7, -1.0)
        paint.oval(a, x, 0.026, 0.026, (44, 50, 54))
        height.oval(a, x, 0.026, 0.026, 96)

    def bare(angle, x, a, b, holes):
        """A metal plate with nozzles let into it."""
        for skin, ink in ((paint, (128, 128, 124)), (height, 150), (shine, 90), (metal, 235)):
            skin.oval(angle, x, a, b, ink)
        for across, r in holes:
            for grow, ink, low in (
                (1.0, (70, 68, 64), 90),
                (0.8, (190, 186, 178), 60),
                (0.55, (22, 21, 20), 30),
            ):
                paint.oval(angle, x, r * grow, r * grow * 1.25, ink, across)
                height.oval(angle, x, r * grow, r * grow * 1.25, low, across)

    # Twelve thrusters for coming home, in pairs and alone.
    for a in (28, 152, 208, 332):
        bare(a, -2.30, 0.24, 0.17, ((-0.10, 0.075), (0.10, 0.075)))
    for a in (62, 118, 242, 298):
        bare(a, -2.32, 0.15, 0.20, ((0.0, 0.09),))
    # Four windows look out to the zenith, and the side hatch has one of its own.
    for a, x, wide, high in (
        (56, -1.45, 0.34, 0.30),
        (80, -1.38, 0.40, 0.34),
        (100, -1.38, 0.40, 0.34),
        (124, -1.45, 0.34, 0.30),
        (180, -1.42, 0.24, 0.24),
    ):
        box = [
            (-wide / 2, -high / 2),
            (wide / 2, -high / 2),
            (wide / 2 * 0.86, high / 2),
            (-wide / 2 * 0.86, high / 2),
        ]
        rim = [(p * 1.2, q * 1.2) for p, q in box]
        for skin, ink, glass in (
            (paint, (70, 76, 80), (7, 9, 12)),
            (height, 150, 60),
            (shine, 120, 12),
            (metal, 200, 0),
        ):
            skin.shape(a, x, rim, ink)
            skin.shape(a, x, box, glass)
    for skin, ink in ((paint, (24, 32, 38)), (height, 60)):
        skin.frame(180, -1.72, 1.0, 1.15, 0.16, ink, 6)
        for a in (12, 90, 270):
            skin.frame(a, -2.12, 0.55, 0.62, 0.10, ink, 4)
    flag, logo = drawn(MARKS, "flag", 900), drawn(MARKS, "talaria", 700)
    ink = Image.new("RGBA", logo.size, (232, 236, 240, 255))
    ink.putalpha(logo.getchannel("A"))
    for a in (18, 198):
        paint.decal(flag, a, -1.60, 0.42, 0)
    for a in (-8, 162):
        paint.decal(ink, a, -1.35, 0.36, 0)
    finish("cone", paint, height, shine, metal, 0.4)


def shroud():
    """White panels round the widest part, with rows of fasteners in teardrop fairings."""
    paint, height, shine, metal = hulls(SHROUD, (222, 222, 217), 120, 0)
    for a in range(0, 360, 6):
        for x in (-3.02, -3.10):
            paint.oval(a, x, 0.012, 0.03, (170, 170, 165))
            height.oval(a, x, 0.012, 0.03, 170)
    for a in range(3, 363, 24):
        for x in (-3.20, -3.42, -3.60, -3.95):
            for side in (-0.05, 0.0, 0.05):
                height.oval(a, x, 0.010, 0.045, 178, side)
                paint.oval(a, x, 0.010, 0.045, (182, 182, 176), side)
    for a in (45, 165, 285):  # where its three parts meet
        for side in (-1.2, 1.2):
            for skin, ink in ((paint, (150, 150, 146)), (height, 70)):
                skin.line([(a + side, -2.92), (a + side, -4.10)], ink, 3)
        for x in np.arange(-2.98, -4.08, -0.07):
            for side in (-0.09, 0.09):
                paint.oval(a, x, 0.010, 0.010, (150, 150, 146), side)
                height.oval(a, x, 0.010, 0.010, 170, side)
    for a in (20, 95, 200, 250, 330):
        for skin, ink in ((paint, (186, 186, 181)), (height, 96)):
            skin.frame(a, -3.5, 0.7, 0.62, 0.06, ink, 3)
    finish("shroud", paint, height, shine, metal, 0.3)


def service():
    """White insulation, quilted and stitched, over radiators that run the length of the module."""
    paint, height, shine, metal = hulls(SERVICE, (226, 226, 222), 128, 0)
    for a in range(0, 360, 60):
        for skin, ink in ((paint, (150, 150, 146)), (height, 60)):
            skin.line([(a + 30, -4.32), (a + 30, -7.53)], ink, 6)
    for x in (-5.9, -6.95):
        for skin, ink in ((paint, (142, 142, 138)), (height, 60)):
            skin.d.line([skin.at(0, x), (skin.size[0], skin.at(0, x)[1])], fill=ink, width=6)
    for a in np.arange(0, 360, 5):  # tubes under the radiators' skin
        height.line([(a, -4.4), (a, -5.85)], 137, 3)
        paint.line([(a, -4.4), (a, -5.85)], (217, 217, 213), 2)
    for a in np.arange(2, 362, 4):
        for x in (-4.4, -5.84, -5.96, -6.89, -7.01, -7.48):
            paint.oval(a, x, 0.012, 0.012, (164, 164, 160))
            height.oval(a, x, 0.012, 0.012, 164)
    finish("service", paint, height, shine, metal, 1.0)


def solar(size=1024, cells=18):
    """One panel of a wing: dark cells in strings, gold links between them, bright pins."""
    rand = np.random.default_rng(5)
    im = Image.new("RGB", (size, size), (20, 19, 20))
    d = ImageDraw.Draw(im)
    step = (size - 24) / cells
    for r in range(cells):
        for c in range(cells):
            x, y, t = 12 + c * step, 12 + r * step, rand.random()
            ink = (int(13 + 7 * t), int(15 + 8 * t), int(30 + 18 * t))
            d.rectangle([x + 2, y + 2, x + step - 2, y + step - 2], fill=ink)
            for m in (0.33, 0.66):
                d.line([(x + step * m, y + 3), (x + step * m, y + step - 3)], fill=(44, 44, 54))
    for k in range(0, cells + 1, 6):
        d.line([(12 + k * step, 8), (12 + k * step, size - 8)], fill=(126, 82, 46), width=5)
    for r in (3.5, 9, 14.5):
        for c in (3, 9, 15):
            x, y = 12 + c * step, 12 + r * step
            d.rectangle([x - 15, y - 11, x + 15, y + 11], fill=(150, 98, 56))
            d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(214, 210, 200))
    d.rectangle([0, 0, size - 1, size - 1], outline=(150, 148, 142), width=7)
    im.save(out / "solar.png")
    back = 0.10 + 0.05 * gaussian_filter(rand.random((256, 256)), (0.7, 6), mode="wrap")
    save("wing_back", np.repeat(back[..., None], 3, 2))


cone(), shroud(), service(), solar(), foil(512), brushed(256)
