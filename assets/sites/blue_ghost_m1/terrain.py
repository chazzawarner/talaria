"""Makes the ground the app draws under Blue Ghost, from orbiter images and measured heights.

    uv run --no-project --with numpy --with scipy --with pillow --with rasterio \
        python -I terrain.py SOURCES OUT_DIR

README.md lists what to put in SOURCES. Four squares, each finer than the one round it:
  wide   700 x 280 km  Wide Angle Camera mosaic and its heights
  mid    12.3 km       stereo heights at 3 m, drawn as relief; Narrow Angle image in the middle 4 km
  near   1040 m        Narrow Angle image after the landing, with the lander painted out
  close  64 m          the same, with ground finer than the image can show invented on top
"""

import math
import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
R, LAT, LON, HEIGHT = 1737400.0, 18.5623, 61.8103, -3649.89
RISES = (0.0135, 0.0249)  # the plane the simulation lands on, east and north
SUN_ELEVATION, SUN_AZIMUTH = math.radians(8), math.radians(93)  # as at touchdown
N = 2048
rng = np.random.default_rng(7)

dtm = rasterio.open(src / "dtm.tif")
heights = dtm.read(1)
missing = heights < -1e30
heights = np.where(missing, HEIGHT, heights)
reach = distance_transform_edt(~missing) * 3  # metres to the nearest hole in the heights


def axis(half, n):
    return np.linspace(-half, half, n)


def posts_at(a, e, n):
    """Values of the 3 m grid at metres east and north of the touchdown point."""
    lat = math.radians(LAT) + n / R
    lon = math.radians(LON - 180) + e / (R * math.cos(math.radians(LAT)))
    x, y = lon * R * math.cos(math.radians(18)), lat * R
    col, row = ~dtm.transform * (x, y)
    return map_coordinates(a, [row - 0.5, col - 0.5], order=1, mode="nearest")


def measured(e, n):
    """Heights above the touchdown point."""
    return posts_at(heights, e, n) - HEIGHT


def smooth(a, lo, hi):
    t = np.clip((a - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def ground(e, n):
    """Measured heights, eased into the simulation's plane round the lander."""
    plane = RISES[0] * e + RISES[1] * n
    w = smooth(np.hypot(e, n), 6, 22)
    return plane + w * (measured(e, n) - plane)


def lit(z, step, elevation=SUN_ELEVATION):
    """How bright a surface is against flat ground, with cast shadows. Row 0 is north."""
    zn, ze = np.gradient(z, step)
    zn = -zn
    s = np.array(
        [
            math.cos(elevation) * math.sin(SUN_AZIMUTH),
            math.cos(elevation) * math.cos(SUN_AZIMUTH),
            math.sin(elevation),
        ]
    )
    light = np.maximum(0, (-ze * s[0] - zn * s[1] + s[2]) / np.sqrt(1 + ze**2 + zn**2)) / s[2]
    # The sun is almost due east, so shadows run west along the rows.
    line, drop, shade = np.full(z.shape[0], -np.inf), math.tan(elevation) * step, np.empty(z.shape)
    for c in range(z.shape[1] - 1, -1, -1):
        line = np.maximum(line - drop, z[:, c])
        shade[:, c] = line - z[:, c]
    return light * (1 - smooth(shade, 0, 0.6 * step + 0.01))


def picture(name):
    return np.asarray(Image.open(src / f"{name}.png").convert("L"), float) / 255


def resample(a, half, e, n):
    """Values of a square image, `half` metres each way from the site, at metres east and north."""
    h, w = a.shape
    return map_coordinates(
        a,
        [(half - n) / (2 * half) * h - 0.5, (e + half) / (2 * half) * w - 0.5],
        order=3,
        mode="nearest",
    )


def even(a, scale):
    """Contrast about a level tone: removes slow changes in brightness."""
    return a / np.maximum(gaussian_filter(a, scale, mode="nearest"), 1e-3)


def inside(e, n, half, soft):
    return 1 - smooth(np.maximum(abs(e), abs(n)), half - soft, half)


def grid(half, n=N):
    s = (np.arange(n) + 0.5) / n * 2 * half - half
    return np.meshgrid(s, -s)


def save(name, tone):
    Image.fromarray((np.clip(tone, 0, 1) * 255).astype(np.uint8)).save(
        out / f"{name}.webp", quality=90, method=6
    )


def posts(name, z, unit):
    np.round(z / unit).astype("<i2").tofile(out / f"{name}.i16")


# Wide: the mosaic, with its own sun. Its tone sets everyone else's.
wac = picture("wac")
MARE = wac[
    wac.shape[0] // 2 - 60 : wac.shape[0] // 2 + 60,
    int(wac.shape[1] * 0.8) - 60 : int(wac.shape[1] * 0.8) + 60,
].mean()
wide = 1 - np.exp(-0.36 * wac / MARE)  # the mare at 0.3, and the bright highlands short of white
save("wide", wide)
km = rasterio.open(src / "wac_heights.tif").read(1) * 1000
posts("wide", km - HEIGHT, 1.0)


def far(e, n):
    h, w = wide.shape
    return map_coordinates(
        wide,
        [(140000 - n) / 280000 * h - 0.5, (e + 560000) / 700000 * w - 0.5],
        order=1,
        mode="nearest",
    )


# Mid: relief from heights, then the image.
HALF_MID, HALF_NAC = 6144.0, 2080.0
e, n = grid(HALF_MID)
relief = np.clip(lit(measured(e, n), 2 * HALF_MID / N, math.radians(19)), 0, 2.2) ** 0.8
tone = far(e, n)
base = gaussian_filter(tone, 60)
nac = even(picture("post320"), 90)
w = inside(e, n, HALF_NAC, 500)
known = smooth(posts_at(reach, e, n), 40, 900)
mid = base * (1 + (relief - 1) * 1.1) * (1 - w) + w * base * resample(nac, HALF_NAC, e, n)
edge = inside(e, n, HALF_MID, 1400) * known
mid = tone * (1 - edge) + mid * edge
save("mid", mid)
a = axis(HALF_MID, 513)
E, M = np.meshgrid(a, a[::-1])
z = measured(E, M)
# Meet the kilometre heights at the edge, instead of ending in a cliff.
col, row = (E + 560000) / 1000 - 0.5, (140000 - M) / 1000 - 0.5
coarse = map_coordinates(km - HEIGHT, [row, col], order=1, mode="nearest")
edge = inside(E, M, HALF_MID, 1400) * smooth(posts_at(reach, E, M), 40, 900)
posts("mid", coarse + edge * (z - coarse), 0.1)

# Near.
HALF_NEAR = 520.0
e, n = grid(HALF_NEAR)
nac = picture("post80")
c = np.arange(nac.shape[0])
x, y = np.meshgrid(c, c)
# The lander, its shadow and the ground its engines brightened: paint in ground from close by.
hole = 1 - smooth(np.hypot(x - 547, y - 548), 9, 16)
patch = np.roll(nac, (34, 6), (0, 1))
nac = nac * (1 - hole) + hole * (patch - gaussian_filter(patch, 12) + gaussian_filter(nac, 25))
nac = np.clip(even(nac, 200), 0, 2.4)
near = resample(nac, HALF_NEAR, e, n)
w = inside(e, n, HALF_NEAR, 120)
under = resample(mid, HALF_MID, e, n)
level = gaussian_filter(under, 200)
near = under * (1 - w) + w * level * near
save("near", near)
a = axis(HALF_NEAR, 347)
E, M = np.meshgrid(a, a[::-1])
posts("near", ground(E, M), 0.01)

# Close: 3 cm to a pixel, where the image has 95.
HALF_CLOSE = 32.0
e, n = grid(HALF_CLOSE)
step = 2 * HALF_CLOSE / N
fine = np.zeros((N, N))
for k in range(1, 9):
    size = 2**k
    fine += (
        gaussian_filter(rng.standard_normal((N, N)), size, mode="wrap") * size * 0.0125 * size**-0.1
    )
away = np.hypot(e, n)
for d in np.clip(0.16 * rng.random(3000) ** (-1 / 2.1), 0.16, 5.0):
    ce, cn = rng.uniform(-HALF_CLOSE, HALF_CLOSE, 2)
    if d > 0.45 and math.hypot(ce, cn) < 3.4 + d:
        continue  # nothing the pads would have to stand in
    fresh = rng.uniform(0.15, 1.0) ** 1.5
    reach = d * 1.1
    i0, i1 = (int(np.clip((HALF_CLOSE - cn + s * reach) / step, 0, N)) for s in (-1, 1))
    j0, j1 = (int(np.clip((HALF_CLOSE + ce + s * reach) / step, 0, N)) for s in (-1, 1))
    q = np.hypot(e[i0:i1, j0:j1] - ce, n[i0:i1, j0:j1] - cn) / (d / 2)
    bowl = 0.032 * np.exp(-(((q - 1.05) / 0.3) ** 2)) - 0.15 * np.exp(-((1.25 * q) ** 2.4))
    fine[i0:i1, j0:j1] += bowl * d * fresh * (1 - smooth(q, 1.7, 2.2))
near_lander = 0.6 + 0.4 * smooth(away, 2, 7)
fine *= near_lander
relief = np.clip(lit(gaussian_filter(fine, 0.7), step), 0, 2.4)
speck = 1 + 0.05 * gaussian_filter(rng.standard_normal((N, N)), 0.8) * 2
under = resample(near, HALF_NEAR, e, n)
w = inside(e, n, HALF_CLOSE, 9)
# Magnified thirty times, the image is a blur. Keep its tone and lean on the invented relief.
under += w * 0.55 * (gaussian_filter(under, 300) - under)
close = under * (1 + w * (relief**0.75 * speck - 1))
save("close", close)
a = axis(HALF_CLOSE, 257)
E, M = np.meshgrid(a, a[::-1])
bumps = resample(gaussian_filter(fine, 3), HALF_CLOSE, E, M) * inside(E, M, HALF_CLOSE, 6)
posts("close", ground(E, M) + bumps * smooth(np.hypot(E, M), 1.0, 5.0), 0.001)
