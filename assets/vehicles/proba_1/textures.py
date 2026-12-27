"""Paints PROBA-1's textures from nothing. See README.md."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent.parent))
from paint import brushed, foil, noise, out, save

PX = 1150  # to the metre
CELL = (0.0372, 0.0745)
RIM = 0.022  # the bright edge that build.py leaves round each face


def bright_foil(size):
    """Gold foil as ESA draws it, yellower than the amber that `foil` paints."""
    foil(size)
    base = np.asarray(Image.open(out / "foil_base.png"), float) / 255
    save("foil_base", base * [0.95, 1.18, 1.45] + [0.05, 0.03, 0.0])


def face(name, wide, high, bare=()):
    """One side covered in cells, seen from outside. `bare` are left out: x, y, width, height in
    metres from its middle."""
    rand = np.random.default_rng(sum(map(ord, name)))
    w, h = round((wide - 2 * RIM) * PX), round((high - 2 * RIM) * PX)
    im = Image.new("RGB", (w, h), (15, 18, 30))
    d = ImageDraw.Draw(im)
    nx, ny = round(w / PX / CELL[0]), round(h / PX / CELL[1])
    x, y = np.linspace(4, w - 4, nx + 1), np.linspace(4, h - 4, ny + 1)
    for i in range(nx):
        for j in range(ny):
            t = rand.uniform(0.75, 1.25)
            ink = tuple(int(v * t) for v in (24, 34, 96))
            d.rectangle([x[i] + 1, y[j] + 1, x[i + 1] - 2, y[j + 1] - 2], fill=ink)
            d.line([(x[i] + 2, y[j] + 5), (x[i + 1] - 3, y[j] + 5)], fill=(96, 104, 140), width=1)
    for a, b, c, e in bare:
        at = [w / 2 + (a - c / 2) * PX, h / 2 - (b + e / 2) * PX, w / 2 + (a + c / 2) * PX,
              h / 2 - (b - e / 2) * PX]  # fmt: skip
        d.rectangle(at, fill=(120, 96, 52))
    grime = 1 - 0.14 * noise((h, w), 26, 3)[..., None]
    Image.fromarray((np.asarray(im, float) * grime).astype(np.uint8)).save(out / f"{name}.png")


bright_foil(512), brushed(256)
# As in build.py. Long sides are 0.805 m along x; the end is 0.6 m square.
face("side_plain", 0.805, 0.60, ((0.31, -0.21, 0.13, 0.13),))
face("side_windows", 0.805, 0.60, ((-0.16, 0.10, 0.14, 0.14), (0.14, 0.10, 0.14, 0.14)))
face("end", 0.60, 0.60, ((-0.13, 0.12, 0.17, 0.17), (0.15, -0.10, 0.11, 0.17)))
