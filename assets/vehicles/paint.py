"""What the models' texture scripts share: noise, normals, foil, metal and artwork.

Each textures.py runs with `uv run --no-project --with numpy,scipy,pillow,resvg-py`.
"""

import io
import re
import sys
from pathlib import Path

import numpy as np
import resvg_py
from PIL import Image, ImageDraw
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


def noise(shape, scale, seed=0):
    """Smooth noise from 0 to 1 that repeats at the edges."""
    a = gaussian_filter(np.random.default_rng(seed).random(shape), scale, mode="wrap")
    return (a - a.min()) / np.ptp(a)


def brushed(size=512):
    n = gaussian_filter(rng.random((size, size)), (0.6, 24), mode="wrap")
    n = (n - n.min()) / np.ptp(n)
    save("metal_orm", np.dstack([np.ones_like(n), 0.28 + 0.22 * n, np.ones_like(n)]))
    save("metal_base", np.repeat((0.58 + 0.12 * n)[..., None], 3, 2) * [1, 1, 1.02])


def drawn(marks, name, wide):
    """One of the markings, `wide` pixels across, on nothing."""
    svg = (marks / f"{name}.svg").read_text()
    # Its size in millimetres or as a share of a page means nothing here; its proportions do.
    head = re.search(r"<svg[^>]*>", svg, re.S)[0]
    svg = svg.replace(
        head, re.sub(r"\s(width|height)=\"[^\"]*\"", "", head) if "viewBox" in head else head
    )
    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, width=wide)))).convert(
        "RGBA"
    )


class Skin:
    """Draws in metres on a round hull along x, unrolled. Its radius is `r` at `x`, front first."""

    def __init__(self, mode, fill, size, x, r):
        self.size, self.x, self.r = size, x, r
        self.im = Image.new(mode, size, fill)
        self.d = ImageDraw.Draw(self.im)

    def girth(self, x):
        return np.interp(-x, [-v for v in self.x], self.r)

    def at(self, angle, x, across=0.0, along=0.0):
        x = x + along
        r = self.girth(x)
        u = (angle / 360 + across / (2 * np.pi * r)) % 1
        return u * self.size[0], (x - self.x[0]) / (self.x[-1] - self.x[0]) * self.size[1]

    def shape(self, angle, x, points, fill):
        """Points are metres to the left as seen from outside with the nose up, and forward."""
        wide = self.size[0]
        p = np.array([self.at(angle, x, a, b) for a, b in points])
        if np.ptp(p[:, 0]) > wide / 2:
            p[p[:, 0] < wide / 2, 0] += wide
        for shift in (0, -wide):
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

    def decal(self, im, angle, x, wide, turn):
        """`turn` is how far its top leans from the front."""
        im = im.rotate(turn, expand=True, resample=Image.BICUBIC)
        size = (
            max(1, round(wide / (2 * np.pi * self.girth(x)) * self.size[0])),
            max(1, round(wide * im.height / im.width / (self.x[0] - self.x[-1]) * self.size[1])),
        )
        im = im.resize(size, Image.LANCZOS)
        u, v = self.at(angle, x)
        self.im.paste(im, (round(u - im.width / 2), round(v - im.height / 2)), im)
