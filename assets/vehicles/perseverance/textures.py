"""Paints the textures of Perseverance and its descent stage. See README.md."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from paint import brushed, facets, gaussian_filter, noise, normal, save  # noqa: E402


def silver(size=768):
    """Blanket that shines like foil, taped at its edges."""
    h = facets(size, 30, 0.55) + facets(size, 110, 0.42) * 0.8
    h = gaussian_filter(h, 3.5, mode="wrap")
    save("silver_normal", normal(h, 0.17))
    tone = noise((size, size), 24, 3)
    save("silver_base", (0.72 + 0.2 * tone)[..., None] * np.array([1.0, 0.985, 0.955]))
    rough = 0.2 + 0.16 * noise((size, size), 9, 4)
    save("silver_orm", np.dstack([np.ones_like(rough), rough, np.ones_like(rough)]))


def panels(size=512):
    """White paint on plates, with seams and rows of screws."""
    base = np.full((size, size), 0.86) + 0.05 * (noise((size, size), 30, 7) - 0.5)
    high = np.ones((size, size))
    for k in range(0, size, size // 2):
        for a in (base, high):
            a[k : k + 2] = a[:, k : k + 2] = 0.55
    y, x = np.mgrid[:size, :size]
    for edge in (14, size // 2 - 12):
        for across, down in ((x, y), (y, x)):
            near = np.hypot(across % (size // 2) - edge, down % 32 - 16)
            base[near < 3] = 0.42
            high[near < 3] = 0.7
    save("panel_base", base[..., None] * np.array([1.0, 0.99, 0.965]))
    save("panel_normal", normal(gaussian_filter(high, 1, mode="wrap"), 1.2))


def dust(size=256):
    """The rover's black anodised rims, a little worn."""
    n = noise((size, size), 5, 9)
    save("rim_base", (0.022 + 0.03 * n)[..., None] * np.array([1.0, 1.0, 1.03]))


silver()
panels()
brushed(384)
dust()
