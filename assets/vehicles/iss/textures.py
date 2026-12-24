"""Paints the station's textures from nothing. See README.md."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).parent.parent))
from paint import brushed, facets, foil, gaussian_filter, noise, normal, out, save


def both(im, height, name, strength=0.5, rough=0.5, stain=0.25):
    size = im.size[::-1]
    base = np.asarray(im, float) / 255
    h = np.asarray(height.filter(ImageFilter.GaussianBlur(1.1)), float) / 255
    low = np.asarray(height.filter(ImageFilter.GaussianBlur(10)), float) / 255 - 0.5
    dirt = np.clip(0.10 * noise(size, 50, 1) + 0.6 * np.clip(-low, 0, 1), 0, 0.4) * stain / 0.25
    save(f"{name}_base", base * (1 - dirt[..., None] * [0.7, 0.9, 1.2]))
    save(f"{name}_normal", normal(h * 8 + noise(size, 20, 2) * 1.5, strength))
    a = noise(size, 30, 3)
    save(f"{name}_orm", np.dstack([np.ones(size), rough + 0.2 * (a - 0.5), np.full(size, 0.45)]))


def shield(size=1024):
    """Two metres of an American module's outer shield: ribbed aluminium plates, bolted on."""
    im, height = Image.new("RGB", (size, size), (196, 200, 204)), Image.new("L", (size, size), 128)
    d, e = ImageDraw.Draw(im), ImageDraw.Draw(height)
    rand = np.random.default_rng(3)
    half = size // 2
    for i in range(2):
        for j in range(2):
            x, y, tone = i * half, j * half, int(rand.integers(-9, 9))
            fill = (196 + tone, 200 + tone, 204 + tone)
            d.rectangle([x, y, x + half, y + half], fill=fill)
            for q in (0.25, 0.5, 0.75):  # ribs pressed into the plate
                for box in (
                    [x + 60, y + half * q - 6, x + half - 60, y + half * q + 6],
                    [x + half * q - 6, y + 60, x + half * q + 6, y + half - 60],
                ):
                    e.rounded_rectangle(box, 6, fill=168)
            for k in range(16):
                for box in ((x + 14, y + k * 32 + 16), (x + k * 32 + 16, y + 14)):
                    e.ellipse([box[0] - 4, box[1] - 4, box[0] + 4, box[1] + 4], fill=158)
                    d.ellipse(
                        [box[0] - 3, box[1] - 3, box[0] + 3, box[1] + 3], fill=(150, 150, 152)
                    )
    for v in (0, half):
        for drawn, ink in ((d, (84, 84, 86)), (e, 40)):
            drawn.line([(v, 0), (v, size)], fill=ink, width=6)
            drawn.line([(0, v), (size, v)], fill=ink, width=6)
    for _ in range(7):  # labels and sockets
        x, y = rand.integers(40, size - 80, 2)
        d.rectangle([x, y, x + 20, y + 30], fill=(58, 40, 24))
        for r in range(4):
            d.line([(x + 3, y + 5 + 7 * r), (x + 17, y + 5 + 7 * r)], fill=(130, 100, 60), width=2)
    both(im, height, "shield", rough=0.42)


def cloth(name, tint, size=512, squares=4, seams=(0.55, 0.52, 0.46)):
    """Quilted blanket, sewn in squares and creased."""
    y, x = np.mgrid[:size, :size] / size * squares
    edge = np.minimum(np.minimum(x % 1, 1 - x % 1), np.minimum(y % 1, 1 - y % 1))
    h = np.minimum(edge * 7, 1) ** 0.5 * 3 + facets(size, 240, 0.16)
    save(f"{name}_normal", normal(gaussian_filter(h, 1.3, mode="wrap"), 0.6))
    a = noise((size, size), 26, 4)
    tone = np.array(tint) * (0.86 + 0.16 * a)[..., None]
    save(f"{name}_base", np.where((edge < 0.012)[..., None], tone * np.array(seams) * 1.5, tone))


def array(w=512, h=512):
    """A square metre and a half of blanket: cells in a golden net."""
    im = Image.new("RGB", (w, h), (92, 64, 34))
    d, k = ImageDraw.Draw(im), w / 8
    rand = np.random.default_rng(6)
    for i in range(8):
        for j in range(8):
            t = rand.random()
            fill = (int(15 + 6 * t), int(12 + 5 * t), int(22 + 12 * t))
            c, x, y = 9, i * k + 3, j * k + 3
            X, Y = x + k - 6, y + k - 6
            d.polygon([(x + c, y), (X - c, y), (X, y + c), (X, Y - c), (X - c, Y), (x + c, Y),
                       (x, Y - c), (x, y + c)], fill=fill)  # fmt: skip
            for m in range(1, 5):
                q = x + (X - x) * m / 5
                d.line([(q, y + 4), (q, Y - 4)], fill=tuple(v + 12 for v in fill), width=1)
    im.save(out / "array.png")


def cells(w=512, h=512):
    """The Russian segment's bluer panels."""
    im = Image.new("RGB", (w, h), (120, 124, 132))
    d = ImageDraw.Draw(im)
    rand = np.random.default_rng(7)
    for i in range(16):
        for j in range(8):
            t = rand.random()
            fill = (int(18 + 8 * t), int(34 + 10 * t), int(86 + 26 * t))
            d.rectangle([i * 32 + 1, j * 64 + 1, i * 32 + 30, j * 64 + 62], fill=fill)
    im.save(out / "cells.png")


def radiator(size=512):
    """One panel, silver-white, framed."""
    y, x = np.mgrid[:size, :size] / size
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    tone = 0.80 + 0.07 * noise((size, size), 60, 8) - 0.35 * (edge < 0.012)
    tone -= 0.02 * (np.abs((x * 12) % 1 - 0.5) > 0.47)
    save("panel", tone[..., None] * np.array([0.98, 1, 1.02]))


def mark(size=512):
    """The docking target at the bottom of the port."""
    im = Image.new("RGB", (size, size), (14, 14, 15))
    d, c = ImageDraw.Draw(im), size // 2
    white = (232, 232, 228)
    d.ellipse([c - 200, c - 200, c + 200, c + 200], outline=white, width=8)
    for t in range(0, 360, 30):
        a = np.radians(t)
        p = [(c + r * np.cos(a), c + r * np.sin(a)) for r in (176, 200)]
        d.line(p, fill=white, width=8)
    for box in ([c - 170, c - 7, c - 60, c + 7], [c + 60, c - 7, c + 170, c + 7],
                [c - 7, c - 170, c + 7, c - 60], [c - 7, c + 60, c + 7, c + 170]):  # fmt: skip
        d.rectangle(box, fill=white)
    im.save(out / "mark.png")


shield(), array(), cells(), radiator(), mark(), foil(512), brushed(256)
cloth("white_cloth", (0.86, 0.85, 0.82)), cloth("grey_cloth", (0.62, 0.62, 0.56), squares=6)
cloth("black_cloth", (0.06, 0.06, 0.065), seams=(1.2, 1.2, 1.2))
