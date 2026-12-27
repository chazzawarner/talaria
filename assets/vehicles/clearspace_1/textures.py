"""Paints ClearSpace-1's textures from nothing. See README.md."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

sys.path.insert(0, str(Path(__file__).parent.parent))
from paint import brushed, facets, foil, noise, normal, out, save


def bright_foil(size):
    """Gold foil as ESA draws it, yellower than the amber that `foil` paints."""
    foil(size)
    base = np.asarray(Image.open(out / "foil_base.png"), float) / 255
    save("foil_base", base * [0.95, 1.18, 1.45] + [0.05, 0.03, 0.0])


def cloth(size=1024):
    """White insulation, pulled tight and wrinkled, as over the deck and the arms."""
    h = facets(size, 40, 0.42) + facets(size, 170, 0.34) * 0.7
    h = gaussian_filter(h, 4, mode="wrap")
    save("cloth_normal", normal(h, 0.13))
    low = np.clip((h.mean() - h) / np.ptp(h), 0, 1)
    tone = 0.80 + 0.05 * noise((size, size), 30, 2) - 0.35 * low
    save("cloth_base", tone[..., None] * [1.0, 0.995, 0.985])


def cells(name, wide, high, across, down, ink, line, size=768):
    """Solar cells in even rows, `wide` by `high` metres."""
    rand = np.random.default_rng(5)
    w, h = size, round(size * high / wide)
    im = Image.new("RGB", (w, h), line)
    d = ImageDraw.Draw(im)
    x, y = np.linspace(6, w - 6, across + 1), np.linspace(6, h - 6, down + 1)
    for i in range(across):
        for j in range(down):
            t = rand.uniform(0.85, 1.15)
            box = [x[i] + 1, y[j] + 1, x[i + 1] - 2, y[j + 1] - 2]
            d.rectangle(box, fill=tuple(int(v * t) for v in ink))
            for m in (0.33, 0.67):
                u = x[i] + (x[i + 1] - x[i]) * m
                d.line([(u, y[j] + 2), (u, y[j + 1] - 3)], fill=line, width=1)
    im.save(out / f"{name}.png")


def panel_back(size=768):
    """The side of a panel without cells: black, with inserts and a target to steer by."""
    w, h = size, round(size * 1.2 / 0.85)
    grain = noise((h, w), 1.0, 1) - 0.5
    a = 0.055 + 0.02 * grain + 0.02 * noise((h, w), 60, 2)
    im = Image.fromarray((np.repeat(a[..., None], 3, 2) * 255).astype(np.uint8))
    d, k = ImageDraw.Draw(im), size / 0.85

    def spot(x, y, r, ink):
        d.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=ink)

    # Metres, from the corner of the outer edge.
    for y in np.arange(0.12, 1.15, 0.16):
        for x in (0.10, 0.27, 0.58, 0.75):
            spot(x, y, 0.004, (150, 150, 150))
    for x, y in ((0.30, 0.48), (0.55, 0.48), (0.30, 0.78), (0.55, 0.78)):
        d.rounded_rectangle([(x - 0.034) * k, (y - 0.012) * k, (x + 0.034) * k, (y + 0.012) * k], 6,
                            fill=(190, 190, 188))  # fmt: skip
        for side in (-0.018, 0.018):
            spot(x + side, y, 0.007, (12, 12, 12))
    x, y, r = 0.425, 0.62, 0.042
    d.rectangle([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=(196, 196, 194))
    spot(x, y, 0.028, (14, 14, 14))
    spot(x, y, 0.010, (196, 196, 194))
    im.save(out / "panel_back.png")


cloth(), bright_foil(1024), brushed(256), panel_back()
cells("wing_cells", 0.85, 1.2, 10, 15, (15, 18, 40), (58, 56, 62))
cells("body_cells", 0.52, 0.55, 12, 12, (104, 114, 116), (136, 143, 143), 512)
