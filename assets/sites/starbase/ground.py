"""Cuts aerial and satellite images into the ground the app draws round the tower. See README.md.

    uv run --no-project --with rasterio,numpy,pillow python ground.py OUT_DIR
"""

import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT

TOWER = (25.99705, -97.15807)
HERE = f"+proj=aeqd +lat_0={TOWER[0]} +lon_0={TOWER[1]} +datum=WGS84 +units=m"
STORE = "https://planetarycomputer.microsoft.com/api"
AERIAL = [f"tx_m_{q}_14_060_20241014" for q in ("2509707_ne", "2609763_se", "2509707_nw", "2609763_sw")]  # fmt: skip
SATELLITE = "LC09_L2SP_026042_20231218_02_T1"
# Name, half its width in metres, pixels across.
PATCHES = (("near", 512, 1707), ("mid", 3500, 2000), ("wide", 60000, 2048))


def read(url):
    with urllib.request.urlopen(url) as r:
        return json.load(r)


def signed(collection, item, assets):
    found = read(f"{STORE}/stac/v1/collections/{collection}/items/{item}")["assets"]
    token = read(f"{STORE}/sas/v1/token/{collection}")["token"]
    return [f"/vsicurl/{found[a]['href']}?{token}" for a in assets]


def cut(url, half, n, bands):
    """A square round the tower, north up. Nothing where the source has nothing."""
    with (
        rasterio.open(url) as src,
        WarpedVRT(
            src, crs=HERE, transform=from_bounds(-half, -half, half, half, n, n),
            width=n, height=n, resampling=Resampling.average if half > 600 else Resampling.cubic,
        ) as v,
    ):  # fmt: skip
        return v.read(bands).astype(float)


out = Path(sys.argv[1])
aerial = [signed("naip", name, ["image"])[0] for name in AERIAL]
satellite = signed("landsat-c2-l2", SATELLITE, ["red", "green", "blue"])
for name, half, n in PATCHES:
    if name == "wide":
        raw = np.stack([cut(url, half, n, [1])[0] for url in satellite])
        light = np.clip((raw * 2.75e-5 - 0.2) * (raw > 0), 0, 1)
        a = 255 * np.clip(light * 2.9, 0, 1) ** (1 / 2.2) * (raw > 0)
    else:
        a = np.zeros((3, n, n))
        for url in aerial:
            a = np.maximum(a, cut(url, half, n, [1, 2, 3]))
    Image.fromarray(np.clip(np.moveaxis(a, 0, 2), 0, 255).astype(np.uint8)).save(
        out / f"{name}.webp", quality=82
    )
    print(name, (a.sum(0) == 0).mean())
