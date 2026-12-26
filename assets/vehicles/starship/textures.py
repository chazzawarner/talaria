"""Paints Starship's textures from nothing. See README.md."""

import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

sys.path.insert(0, str(Path(__file__).parent.parent))
from paint import brushed, noise, normal, save


def tiles(size=1024, across=8, rows=8):
    """Eight by eight hexagonal tiles, a corner towards the nose. 2.0 m wide and 1.73 m high."""
    y, x = (np.mgrid[:size, :size] + 0.5) / size
    x, y = x * across, y * rows * np.sqrt(3) / 2
    far, which = np.full((size, size), 9.0), np.zeros((size, size), int)
    for row in range(-1, rows + 2):
        for col in range(-1, across + 2):
            dx = np.abs(x - col - 0.5 * (row % 2))
            dy = np.abs(y - row * np.sqrt(3) / 2)
            edge = np.maximum(dx, dx / 2 + dy * np.sqrt(3) / 2)  # half a tile from flat to flat
            nearer = edge < far
            far[nearer] = edge[nearer]
            which[nearer] = (row % rows) * across + col % across
    gap = np.clip((far - 0.475) / 0.012, 0, 1)
    rand = np.random.default_rng(7)
    tone = 0.060 + 0.022 * rand.random(across * rows)[which]
    grain = noise((size, size), 1.0, 1) - 0.5
    ash = np.clip(noise((size, size), (60, 14), 2) - 0.45, 0, 1)
    base = tone + 0.03 * grain + 0.035 * ash
    base = base * (1 - 0.8 * gap)
    save("tile_base", np.sqrt(base[..., None] * np.array([1.0, 0.985, 0.97])))
    lean = rand.normal(0, 1, (across * rows, 2))
    tilt = lean[which][..., 0] * (x % 1) + lean[which][..., 1] * (y % 0.87)
    height = 9 * np.clip((0.5 - far) / 0.05, 0, 1) ** 0.5 + 0.5 * tilt * (gap < 0.5) + 0.8 * grain
    save("tile_normal", normal(gaussian_filter(height, 0.8, mode="wrap"), 0.35))
    rough = 0.62 + 0.2 * rand.random(across * rows)[which] + 0.1 * grain
    save("tile_orm", np.dstack([1 - 0.7 * gap, np.clip(rough, 0, 1), np.zeros_like(rough)]))


def steel(w=2048, h=1024):
    """A quarter of the way round and two rings high: 7.07 by 3.66 m."""
    y, x = np.mgrid[:h, :w]
    across, up = x / w * 7.07, (1 - y / h) * 3.66
    ring = up % 1.83
    weld = np.exp(-((np.minimum(ring, 1.83 - ring) / 0.012) ** 2))
    seam = np.where(up < 1.83, 2.1, 5.4)
    weld = np.maximum(weld, np.exp(-((np.abs(across - seam) / 0.012) ** 2)))
    burnt = np.exp(-((np.minimum(ring, 1.83 - ring) / 0.07) ** 2))
    # Stiffeners inside show as rows of spot welds.
    pitch = 7.07 / 24
    rib = np.abs(across % pitch - pitch / 2)
    row = (ring % 0.09) - 0.045
    spot = np.exp(-((rib / 0.010) ** 2) - (row / 0.010) ** 2) * (np.abs(ring - 0.915) < 0.795)
    grain = noise((h, w), (0.6, 30), 3) - 0.5
    cloud, drip = noise((h, w), 70, 4), noise((h, w), (120, 5), 5)
    sheet = np.where(up < 1.83, 0.0, 0.025)
    tone = 0.60 + sheet + 0.07 * cloud + 0.05 * grain + 0.05 * (drip - 0.5)
    tone = tone - 0.10 * weld - 0.05 * spot
    tint = 1 - 0.13 * burnt[..., None] * np.array([0.3, 0.75, 1.0])
    save("steel_base", tone[..., None] * tint * np.array([1.0, 0.995, 0.98]))
    wave = noise((h, w), (45, 30), 6) * 34 + 10 * np.cos(2 * np.pi * across / pitch)
    pillow = 26 * np.sin(np.pi * ring / 1.83) ** 0.5
    n = normal(wave * 0.35 + pillow + 5 * weld - 2.5 * spot, 0.16)
    save("steel_normal", n)
    rough = 0.17 + 0.12 * cloud + 0.10 * grain + 0.16 * weld + 0.06 * drip
    save("steel_orm", np.dstack([np.ones_like(rough), rough, np.full_like(rough, 0.95)]))


tiles(), steel(), brushed(256)
