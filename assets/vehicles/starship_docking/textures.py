"""Paints the docking gear's textures from nothing. See README.md."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from paint import brushed, noise, normal, save


def painted(size=256):
    """White paint over metal, scuffed."""
    grain, cloud = noise((size, size), 1.0, 1) - 0.5, noise((size, size), 30, 2)
    scuff = np.clip(noise((size, size), (2, 18), 3) - 0.72, 0, 1) * 3
    tone = 0.80 + 0.05 * grain + 0.06 * cloud - 0.25 * scuff
    save("paint_base", tone[..., None] * np.array([1.0, 0.995, 0.98]))
    save("paint_normal", normal(3 * cloud + 0.4 * grain - 2 * scuff, 0.3))
    save(
        "paint_orm", np.dstack([np.ones_like(tone), 0.55 + 0.1 * grain - 0.1 * scuff, 0.3 * scuff])
    )


def bellows(size=256):
    """A corrugated hose, sixteen folds to the tile."""
    y, _ = np.mgrid[:size, :size]
    fold = 0.5 + 0.5 * np.cos(2 * np.pi * 16 * y / size)
    save("bellows_normal", normal(5 * fold, 0.5))
    tone = 0.34 + 0.26 * fold + 0.04 * (noise((size, size), 8, 4) - 0.5)
    save("bellows_base", np.repeat(tone[..., None], 3, 2))
    save("bellows_orm", np.dstack([0.5 + 0.5 * fold, 0.42 - 0.1 * fold, np.ones_like(fold)]))


painted(), bellows(), brushed(256)
