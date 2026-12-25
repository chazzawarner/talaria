"""Cuts orbiter images and heights into the ground the app draws under Perseverance. See README.md.

    uv run --no-project --with rasterio,numpy,scipy,pillow python -I ground.py OUT_DIR KEEP_DIR

Reads only the parts it needs, from the U.S. Geological Survey's store, which takes some
minutes; they are kept in KEEP_DIR for the next run. Three squares:
  mid    27.6 km Context Camera image and heights
  near   960 m   HiRISE image and heights, before the landing
  close  64 m    the same, with ground finer than the image can show invented on top
"""

import math
import os
import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.windows import Window
from scipy.ndimage import gaussian_filter, map_coordinates

out, keep = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
keep.mkdir(parents=True, exist_ok=True)
os.environ |= {"GDAL_HTTP_MAX_RETRY": "5", "GDAL_HTTP_RETRY_DELAY": "2"}
STORE = "/vsicurl/https://asc-pds-services.s3.us-west-2.amazonaws.com/mosaic/mars2020_trn/"
CTX, HIRISE = f"{STORE}CTX/JEZ_ctx_B_soc_008_", f"{STORE}HiRISE/JEZ_hirise_soc_006_"
LAT, LON = 18.444627, 77.450886  # where the descent stage let go: docs/perseverance.md
MAP_R, SHRINK = 3396190.0, math.cos(math.radians(LAT))  # the maps' metres are the equator's
SLOPE, DOWNHILL = math.radians(1.2), math.radians(40)  # the plane the simulation lands on
SUN_ELEVATION, SUN_AZIMUTH = math.radians(39.5), math.radians(257.4)  # at the landing: README.md
N = 2048
rng = np.random.default_rng(8)


def read(name, url, half):
    """A square `half` metres each way from the site, and how to look places up in it."""
    kept = keep / f"{name}.npz"
    if not kept.exists():
        with rasterio.open(url) as d:
            x, y = MAP_R * math.radians(LON), MAP_R * math.radians(LAT)
            col, row = ~d.transform * (x, y)
            left, top = int(col - half / SHRINK / d.res[0]) - 4, int(row - half / d.res[0]) - 4
            box = Window(left, top, 2 * (int(col) - left), 2 * (int(row) - top))
            a = d.read(1, window=box)
            np.savez(kept, a=a, col=col - left, row=row - top, res=d.res[0])
    with np.load(kept) as f:
        return f["a"].astype(float), float(f["col"]), float(f["row"]), float(f["res"])


def at(source, e, n, blur=0.0):
    a, col, row, res = source
    if blur:
        a = gaussian_filter(a, blur / res)
    places = [row - n / res - 0.5, col + e / SHRINK / res - 0.5]
    return map_coordinates(a, places, order=1, mode="nearest")


def smooth(a, lo, hi):
    t = np.clip((a - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def inside(e, n, half, soft):
    return 1 - smooth(np.maximum(abs(e), abs(n)), half - soft, half)


def pixels(half):
    s = (np.arange(N) + 0.5) / N * 2 * half - half
    return np.meshgrid(s, -s)


def corners(half, n):
    s = np.linspace(-half, half, n)
    return np.meshgrid(s, -s)


def even(a, scale):
    """Contrast about a level tone: removes slow changes in brightness."""
    return a / np.maximum(gaussian_filter(a, scale, mode="nearest"), 1e-3)


# Colours of the ground in the rover's first pictures, by eye: dark to light. The images are grey.
DARK, LIGHT = np.array([0.32, 0.205, 0.13]), np.array([0.95, 0.73, 0.52])


def save(name, tone):
    colour = DARK + np.clip(tone, 0, 1.15)[..., None] * (LIGHT - DARK)
    Image.fromarray((np.clip(colour, 0, 1) * 255).astype(np.uint8)).save(
        out / f"{name}.webp", quality=82, method=6
    )


def posts(name, z, unit):
    np.round(z / unit).astype("<i2").tofile(out / f"{name}.i16")


HALF = {"mid": 13800.0, "near": 480.0, "close": 32.0}
HEIGHTS = "DTM_MOLAtopography_DeltaGeoid"
ctx = read("mid_image", f"{CTX}orthoMosaic_6m_Eqc_latTs0_lon0.tif", HALF["mid"])
ctx_z = read("mid_heights", f"{CTX}{HEIGHTS}_20m_Eqc_latTs0_lon0.tif", HALF["mid"])
fine = read("near_image", f"{HIRISE}orthoMosaic_25cm_Eqc_latTs0_lon0_first.tif", HALF["near"])
fine_z = read("near_heights", f"{HIRISE}{HEIGHTS}_1m_Eqc_latTs0_lon0_blend40.tif", 700.0)
LEVEL = float(at(fine_z, np.zeros(1), np.zeros(1), 3)[0])
FAR_LEVEL = float(at(ctx_z, np.zeros(1), np.zeros(1), 40)[0])


def plane(e, n):
    along = math.sin(DOWNHILL) * e + math.cos(DOWNHILL) * n
    return -math.tan(SLOPE) * along


def ground(e, n):
    """Measured heights, eased into the simulation's plane round the rover."""
    p = plane(e, n)
    return p + smooth(np.hypot(e, n), 8, 60) * (at(fine_z, e, n, 1.0) - LEVEL - p)


# Mid
e, n = pixels(HALF["mid"])
tone = at(ctx, e, n)
tone[tone < 2] = np.median(tone)
lo, hi = np.percentile(tone, (1, 99))
mid = 0.12 + 0.76 * (tone - lo) / (hi - lo)
save("mid", mid)
E, M = corners(HALF["mid"], 401)
z = at(ctx_z, E, M) - FAR_LEVEL
low = np.hypot(E, M)
posts("mid", z, 0.1)


def resample(a, half, e, n):
    k = a.shape[0] / (2 * half)
    return map_coordinates(a, [(half - n) * k - 0.5, (e + half) * k - 0.5], order=3, mode="nearest")


# Near
e, n = pixels(HALF["near"])
under = resample(mid, HALF["mid"], e, n)
w = inside(e, n, HALF["near"], 70)
clear = np.clip(1 + 1.7 * (even(at(fine, e, n), 260) - 1), 0.2, 2.2)
near = under * (1 - w) + w * gaussian_filter(under, 130) * clear
save("near", near)
E, M = corners(HALF["near"], 321)
edge = inside(E, M, HALF["near"], 130)
posts("near", (1 - edge) * (at(ctx_z, E, M) - FAR_LEVEL) + edge * ground(E, M), 0.01)


# Close: 3 cm to a pixel, where the image has 25
def lit(z, step):
    zn, ze = np.gradient(z, step)
    way = [math.cos(SUN_ELEVATION) * math.sin(SUN_AZIMUTH),
           math.cos(SUN_ELEVATION) * math.cos(SUN_AZIMUTH), math.sin(SUN_ELEVATION)]  # fmt: skip
    across = np.maximum(0, -ze * way[0] + zn * way[1] + way[2])
    return across / np.sqrt(1 + ze**2 + zn**2) / way[2]


half = HALF["close"]
e, n = pixels(half)
step = 2 * half / N
rough = np.zeros((N, N))
for k in range(1, 8):  # ripples of sand and gravel, at every size
    size = 2**k
    rough += gaussian_filter(rng.standard_normal((N, N)), size, mode="wrap") * size**0.85 * 0.022
away = np.hypot(e, n)
rough *= 0.6 + 0.4 * smooth(away, 2, 7)
relief = np.clip(lit(gaussian_filter(rough, 0.7), step), 0, 2.2)
grit = 1 + 0.22 * gaussian_filter(rng.standard_normal((N, N)), 0.8)
w = inside(e, n, half, 9)
close = resample(near, HALF["near"], e, n) * (1 + w * (relief**0.8 * grit - 1))
save("close", close)
E, M = corners(half, 257)
bumps = resample(gaussian_filter(rough, 3), half, E, M) * inside(E, M, half, 6)
posts("close", ground(E, M) + bumps * smooth(np.hypot(E, M), 2.6, 6.0), 0.001)
for name, p in (("near", 480), ("mid", 13800)):
    e, n = corners(p, 9)
    print(name, np.round(ground(e, n) if name == "near" else at(ctx_z, e, n) - FAR_LEVEL)[4])
a = [float(at(fine_z, np.array([x]), np.array([y]), 2)[0] - LEVEL) for x, y in
     ((-6, 0), (6, 0), (0, -6), (0, 6))]  # fmt: skip
rises = [math.degrees((a[i + 1] - a[i]) / 12) for i in (0, 2)]
print("measured slope, degrees east and north", rises)
