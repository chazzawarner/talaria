"""Paints the lander's textures from nothing: foil, carbon weave, solar cells, metal and markings.

uv run --no-project --with numpy,scipy,pillow,resvg-py python textures.py OUT_DIR
"""

import io
import re
import sys
from pathlib import Path

import numpy as np
import resvg_py
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(1)


def save(name, a):
    Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).save(out / f"{name}.png")


def normal(height, strength):
    """Tangent-space normals of a height map that repeats at its edges, OpenGL style."""
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * strength
    dy = (np.roll(height, 1, 0) - np.roll(height, -1, 0)) * strength
    n = np.dstack([-dx, -dy, np.ones_like(height)])
    return n / np.linalg.norm(n, axis=2, keepdims=True) / 2 + 0.5


def facets(size, points, tilt):
    """Crumpled sheet: flat facets round scattered points, each tilted its own way."""
    p = rng.random((points, 2)) * size
    tiled = np.vstack([p + [i * size, j * size] for i in (-1, 0, 1) for j in (-1, 0, 1)])
    slope = np.tile(rng.normal(0, tilt, (points, 2)), (9, 1))
    level = np.tile(rng.normal(0, tilt * size / 40, points), 9)
    y, x = np.mgrid[:size, :size]
    at = np.column_stack([x.ravel(), y.ravel()]) + 0.5
    # Bending the plane first makes creases long and wandering instead of cell-like.
    for wave, push in ((3, 0.05), (7, 0.018)):
        turn = 2 * np.pi * wave / size
        a, b = rng.random(2) * 2 * np.pi
        at = at + push * size * np.column_stack(
            [np.sin(at[:, 1] * turn + a), np.sin(at[:, 0] * turn + b)]
        )
    _, near = cKDTree(tiled).query(at, k=4)
    d = at[:, None, :] - tiled[near]
    h = level[near] + (d * slope[near]).sum(2)
    return h.max(1).reshape(size, size)


def foil(size=1024):
    h = facets(size, 26, 0.5) + facets(size, 90, 0.42) * 0.8
    h = (
        gaussian_filter(h, 5, mode="wrap")
        + gaussian_filter(facets(size, 420, 0.2), 1.6, mode="wrap") * 0.45
    )
    save("foil_normal", normal(h, 0.14))
    tone = gaussian_filter(rng.random((size, size)), 40, mode="wrap")
    tone = (tone - tone.min()) / np.ptp(tone)
    grain = gaussian_filter(rng.random((size, size)), 1.2, mode="wrap") - 0.5
    amber, gold = np.array([0.80, 0.45, 0.12]), np.array([0.97, 0.66, 0.24])
    base = amber + (gold - amber) * tone[..., None] + grain[..., None] * 0.08
    save("foil_base", base)
    rough = 0.27 + 0.12 * tone + 0.15 * np.abs(grain) * 2
    save("foil_orm", np.dstack([np.ones_like(rough), rough, np.ones_like(rough)]))


def carbon(size=512, tows=16):
    """Two-by-two twill."""
    y, x = np.mgrid[:size, :size] / size * tows
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    over = ((i - j) % 4) < 2
    across, along = np.where(over, x % 1, y % 1), np.where(over, y, x)
    bulge = np.sin(np.pi * across) ** 0.5
    strands = 0.5 + 0.5 * np.sin(across * 2 * np.pi * 9)
    save("carbon_normal", normal(bulge * 2 + strands * 0.15, 1.2))
    shade = 0.018 + 0.03 * bulge * np.where(over, 1.0, 0.55) + 0.006 * strands + 0 * along
    save("carbon_base", np.dstack([shade, shade, shade * 1.08]))


def solar(name, wide, high, notch=True):
    """Cells seen face on, with bare panel round them as on the flight article."""
    k = 1536 // max(wide, high)
    w, h = wide * k, high * k
    im = Image.new("RGB", (w, h), (196, 198, 202))
    d = ImageDraw.Draw(im)
    gap = max(1, k // 34)
    for r in range(high):
        for c in range(wide):
            edge = notch and r in (0, high - 1)
            if edge and not any(
                a <= c < b
                for a, b in ((2, 4), (wide // 2 - 1, wide // 2 + 2), (wide - 4, wide - 2))
            ):
                if c % 4 == 1:
                    for a, b in ((0.3, 0.4), (0.7, 0.4), (0.5, 0.65)):
                        x, y, s = (c + a) * k, (r + b) * k, k * 0.07
                        d.ellipse(
                            [x - s, y - s, x + s, y + s],
                            fill=(228, 229, 232),
                            outline=(120, 122, 128),
                        )
                continue
            t = rng.random()
            x, y, cut = c * k + gap, r * k + gap, k * 0.13
            X, Y = x + k - 2 * gap, y + k - 2 * gap
            fill = (int(7 + 5 * t), int(13 + 8 * t), int(52 + 24 * t))
            d.polygon(
                [
                    (x + cut, y),
                    (X - cut, y),
                    (X, y + cut),
                    (X, Y - cut),
                    (X - cut, Y),
                    (x + cut, Y),
                    (x, Y - cut),
                    (x, y + cut),
                ],
                fill=fill,
            )
            for m in range(1, 9):
                q = x + (X - x) * m / 9
                d.line(
                    [(q, y + cut * 0.6), (q, Y - cut * 0.6)],
                    fill=tuple(v + 13 for v in fill),
                    width=1,
                )
            d.line([(x, (y + Y) / 2), (X, (y + Y) / 2)], fill=(92, 98, 122), width=2)
    im.save(out / f"{name}.png")


def brushed(size=512):
    n = gaussian_filter(rng.random((size, size)), (0.6, 24), mode="wrap")
    n = (n - n.min()) / np.ptp(n)
    save("metal_orm", np.dstack([np.ones_like(n), 0.28 + 0.22 * n, np.ones_like(n)]))
    save("metal_base", np.repeat((0.58 + 0.12 * n)[..., None], 3, 2) * [1, 1, 1.02])


def heat(size=512):
    """An engine bell from exit (bottom) to throat (top): bare metal, straw, blue, then grey."""
    stops = [
        (0.0, (0.62, 0.60, 0.58)),
        (0.35, (0.55, 0.52, 0.50)),
        (0.55, (0.52, 0.42, 0.33)),
        (0.68, (0.38, 0.30, 0.36)),
        (0.8, (0.24, 0.27, 0.38)),
        (1.0, (0.26, 0.25, 0.25)),
    ]
    v = np.linspace(1, 0, size)
    column = np.stack(
        [np.interp(v, [s[0] for s in stops], [s[1][i] for s in stops]) for i in range(3)], 1
    )
    n = gaussian_filter(rng.random((size, size)), (30, 1.0), mode="wrap")
    n = (n - n.mean()) / np.ptp(n)
    save("heat_base", column[:, None, :] * (1 + 0.5 * n[..., None]))


def cloth(size=512):
    """The white blanket round the thruster pairs: quilted, slightly dirty."""
    y, x = np.mgrid[:size, :size] / size
    h = np.abs(np.sin(np.pi * 4 * x)) ** 0.4 + np.abs(np.sin(np.pi * 4 * y)) ** 0.4
    h = h * 3 + facets(size, 200, 0.18)
    save("cloth_normal", normal(gaussian_filter(h, 1.2, mode="wrap"), 0.7))
    g = gaussian_filter(rng.random((size, size)), 18, mode="wrap")
    g = (g - g.min()) / np.ptp(g)
    save("cloth_base", (0.72 + 0.14 * g)[..., None] * np.array([1.0, 0.985, 0.95]))


def drawn(name, wide):
    """One of the real markings, `wide` pixels across, on nothing."""
    svg = (Path(__file__).parent / "marks" / f"{name}.svg").read_text()
    # Its size in millimetres or as a share of a page means nothing here; its proportions do.
    head = re.search(r"<svg[^>]*>", svg, re.S)[0]
    svg = svg.replace(
        head, re.sub(r"\s(width|height)=\"[^\"]*\"", "", head) if "viewBox" in head else head
    )
    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, width=wide)))).convert(
        "RGBA"
    )


def sticker(name, file, size=1024, ink=None, border=(244, 244, 240)):
    """A marking on a clear square, recoloured with `ink` and edged as if cut from vinyl."""
    im = drawn(file, round(size * 0.92))
    if im.height > size * 0.92:
        im = im.resize(
            (round(im.width * size * 0.92 / im.height), round(size * 0.92)), Image.LANCZOS
        )
    at = ((size - im.width) // 2, (size - im.height) // 2)
    shape = Image.new("L", (size, size), 0)
    shape.paste(im.getchannel("A"), at)
    # Clear texels keep the edge's colour, or it would bleed dark when seen small.
    edge = border or ink
    out_im = Image.new("RGBA", (size, size), (*edge, 0))
    if border:
        grown = shape.filter(ImageFilter.MaxFilter(23)).filter(ImageFilter.GaussianBlur(2))
        out_im.paste((*border, 255), (0, 0), grown.point(lambda v: 255 if v > 90 else v * 2))
    if ink:
        out_im.paste((*ink, 255), (0, 0), shape)
    else:
        layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        layer.paste(im, at)
        out_im.alpha_composite(layer)
    out_im.save(out / f"{name}.png")


def array(size=512, n=16):
    """The flat X-band antenna's face."""
    im = Image.new("RGB", (size, size), (222, 222, 218))
    d, k = ImageDraw.Draw(im), size / n
    for i in range(n):
        for j in range(n):
            x, y = (i + 0.5) * k, (j + 0.5) * k
            d.rectangle(
                [x - k * 0.17, y - k * 0.17, x + k * 0.17, y + k * 0.17],
                fill=(176, 177, 176),
                outline=(140, 140, 142),
            )
    im.save(out / "array.png")


foil(), carbon(), brushed(), heat(), cloth(), array()
sticker("emblem", "firefly", ink=(12, 12, 14))
sticker("emblem_bare", "firefly", ink=(12, 12, 14), border=None)
sticker("agency", "nasa")
drawn("flag", 1140).convert("RGB").save(out / "flag.png")
solar("solar_side", 16, 14)
solar("solar_top", 12, 12, notch=False)
