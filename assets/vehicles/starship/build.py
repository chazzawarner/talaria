# ruff: noqa: F821, B023, E501 (shapes.py runs first in the same session; shapes are used at once)
"""Builds a Starship upper stage of the third version in Blender. See README.md.

Metres, in the axes of `scenarios/starship_flight15.yaml`: z up the ship from the bottom of its
skirt, x out of its belly, y to one catch pin. Parts are their own objects, each with its origin at
its joint and no turn of its own, so a scenario moves or leaves out what it wants:
  hull is the bare steel ship, with everything fixed to it but the tiles;
  tiles is the heat shield, a shell round the hull;
  flap_0..3 are forward +y, forward -y, aft +y, aft -y, each about a point on its hinge line;
  raptor_0..2 swivel about the top of each nozzle, in the order of the scenario's engines;
  vacuum_0..2 are fixed.
"""

import math

import numpy as np

TILE = material("tiles", base="tile_base", normal="tile_normal", orm="tile_orm", tint=True)
STEEL = material(
    "steel", base="steel_base", normal="steel_normal", orm="steel_orm", bump=0.6, tint=True
)
METAL = material("metal", base="metal_base", orm="metal_orm", metal=1)
EDGE = material("tile_edge", (0.03, 0.03, 0.03), 0.8)
DARK = material("dark_metal", (0.05, 0.05, 0.055), 0.45, 0.6, both=True)
BLACK = material("black", (0.008, 0.008, 0.009), 0.7, both=True)
BAY = material("engine_bay", (0.10, 0.10, 0.11), 0.6, 0.4, both=True)
BELL = material("nozzle", (0.42, 0.36, 0.31), 0.32, 0.95, both=True)
COPPER = material("nozzle_inside", (0.24, 0.13, 0.08), 0.45, 0.8, both=True)

R, RING, TOP = 4.5, 1.83, 52.1
NOSE = 21 * RING  # where the barrel ends
SHIELD = 0.055  # how far the tiles stand off the steel
STEP = 39.5  # the line of tiles steps out here
WRAP = (math.radians(105), math.radians(128))
CAP = 50.7  # tiles all round above this
HEX, ROW = 0.25, 0.25 * math.sqrt(3) / 2  # a tile across its flats, and between rows


# The hull's outline: a barrel, then an ogive that leaves it smoothly, with a round tip.
TIP = 0.75


def ogive(long):
    return (R * R + long * long) / (2 * R)


lo, hi = TOP - NOSE, TOP - NOSE + 5
for _ in range(60):
    mid = (lo + hi) / 2
    rho = ogive(mid)
    if math.sqrt((rho - TIP) ** 2 - (rho - R) ** 2) + TIP > TOP - NOSE:
        hi = mid
    else:
        lo = mid
RHO = ogive(lo)
BALL = NOSE + math.sqrt((RHO - TIP) ** 2 - (RHO - R) ** 2)  # the middle of the round tip
JOIN = NOSE + (BALL - NOSE) * RHO / (RHO - TIP)


def girth(z):
    if z <= NOSE:
        return R
    if z < JOIN:
        return math.sqrt(RHO**2 - (z - NOSE) ** 2) + R - RHO
    return math.sqrt(max(0.0, TIP**2 - (z - BALL) ** 2))


def out(a, r, z):
    """`a` is measured from the belly towards +y."""
    return (r * math.cos(a), r * math.sin(a), z)


def smooth(a, b, v):
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3 - 2 * t)


def wave(*p):
    """Something uneven, from 0 to 1, that is the same every time."""
    s = sum(math.sin(k * 1.7 + sum(q * f for q, f in zip(p, fs, strict=False))) for k, fs in enumerate(((0.9, 1.3, 0.21), (2.1, -0.8, 0.37), (-1.2, 2.9, 0.55), (3.7, 1.9, -0.9))))  # fmt: skip
    return 0.5 + s / 8


def burnt(x, y, z):
    """Steel coloured by the heat that came round the shield: straw, then bronze, then blue."""
    a = abs(math.atan2(y, x))
    edge = WRAP[1] if z > STEP else WRAP[0]
    near = 1 - smooth(edge, edge + 0.62, a + 0.16 * wave(x, y, z * 2.2))
    streak = 0.86 + 0.14 * wave(8 * a, 0.35 * z, 2.0)
    c = np.array([1.28, 1.27, 1.25]) * streak
    c = c * (1 - near * np.array([0.22, 0.40, 0.56]))
    blue = near**3 * wave(3 * a, z * 0.6, 1.0)
    c = c * (1 - blue * np.array([0.35, 0.18, -0.12]))
    # The webcast shows the last rings under the nose's tiles blued almost black.
    dark = smooth(46.6, 47.4, z + 0.5 * wave(4 * a, 1.0, z)) * 0.85
    return tuple(c * (1 - dark * np.array([0.93, 0.88, 0.80])))


def ash(x, y, z):
    """Tiles paled where the flow was hottest, and streaked towards the lee side."""
    a = abs(math.atan2(y, x))
    front = (1 - smooth(0.2, 1.9, a)) * (0.4 + 0.6 * wave(x, y, z * 0.8))
    streak = smooth(0.62, 0.85, wave(1.5 * a, 1.9 * z, 4.0))
    v = 0.38 + 0.22 * front + 0.22 * streak + 0.2 * smooth(47, 52, z)
    return (v, v * (0.985 - 0.02 * streak), v * (0.965 - 0.05 * streak))


def shell(rows_z, cols, a0, a1, off, mat, colour, group, uv):
    """A band of skin between two angles. `rows_z` runs upwards."""
    m = grid(
        len(rows_z) - 1, cols,
        lambda i, j: out(a0 + (a1 - a0) * j / cols, girth(rows_z[i]) + off, rows_z[i]),
        lambda i, j: uv(a0 + (a1 - a0) * j / cols, rows_z[i]),
        close=False,
    )  # fmt: skip
    add(group, tinted(m, colour), mat)


# The steel, all the way round. The texture is a quarter round and two rings high.
barrel = [k * RING / 2 for k in range(43)]
nose = list(np.linspace(NOSE, JOIN, 34)) + [BALL + TIP * math.sin(t) for t in np.linspace(math.asin((JOIN - BALL) / TIP), math.pi / 2, 9)[1:]]  # fmt: skip
shell(
    barrel, 144, 0, 2 * math.pi, 0, STEEL, burnt, "hull", lambda a, z: (a * 2 / math.pi, z / 3.66)
)
shell(nose, 144, 0, 2 * math.pi, 0, STEEL, burnt, "hull", lambda a, z: (a * 2 / math.pi, z / 3.66))

# The tiles. On the nose their number across changes from band to band, as the hull narrows.


def rim(points):
    """The edge of the shield, seen where it stops."""
    n = len(points) - 1

    def at(i, j):
        a, z = points[j]
        return out(a, girth(z) + (SHIELD if i else -0.01), z)

    m = grid(1, n, at, lambda i, j: (j, i))
    m2 = grid(1, n, lambda i, j: at(i, n - j), lambda i, j: (j, i))
    add("tiles", m, EDGE, smooth=False)
    add("tiles", m2, EDGE, smooth=False)


def band(z0, z1, wrap, rows, cols):
    zs = list(np.linspace(z0, z1, rows + 1))
    n = max(6, round(girth((z0 + z1) / 2) * 2 * wrap / HEX))
    length = np.concatenate([[0], np.cumsum([math.hypot(b - a, girth(b) - girth(a)) for a, b in zip(zs, zs[1:], strict=False)])])  # fmt: skip
    tall = max(1, round(length[-1] / ROW)) / length[-1]
    up = {z: s * tall for z, s in zip(zs, length, strict=True)}
    shell(
        zs,
        cols,
        -wrap,
        wrap,
        SHIELD,
        TILE,
        ash,
        "tiles",
        lambda a, z: (a / (2 * wrap) * n / 8, up[z] / 8),
    )


band(0.12, STEP, WRAP[0], 60, 112)
edges = np.linspace(STEP, CAP, 9)
for a, b in zip(edges, edges[1:], strict=False):
    band(a, b, WRAP[1], 8, 136)
top = [z for z in np.linspace(CAP, BALL + TIP, 14)]
shell(
    top,
    144,
    -math.pi,
    math.pi,
    SHIELD,
    TILE,
    ash,
    "tiles",
    lambda a, z: (a / (2 * math.pi) * 5, (z - CAP) / ROW / 8),
)
add(
    "tiles",
    tinted(lathe([(0.20, 0), (0.0, 0.02)], 24, tile=(0.4, 0.05)), ash),
    TILE,
    Matrix.Translation((0, 0, TOP + SHIELD - 0.03)),
)
for s in (-1, 1):
    rim([(s * WRAP[0], z) for z in np.linspace(0.12, STEP, 40)])
    rim([(s * WRAP[1], z) for z in np.linspace(STEP, CAP, 30)])
    rim([(s * a, STEP) for a in np.linspace(WRAP[0], WRAP[1], 8)])
rim([(a, 0.12) for a in np.linspace(-WRAP[0], WRAP[0], 90)])
rim([(a, CAP) for a in np.linspace(WRAP[1], 2 * math.pi - WRAP[1], 40)])


def frame(a, z, r=None):
    """Axes on the hull: x out, y round, z up."""
    return Matrix.Translation(out(a, girth(z) if r is None else r, z)) @ Matrix.Rotation(a, 4, "Z")


def fitting(a, z, size, mat, off=0.0, bevel=0.02):
    m = frame(a, z)
    box("hull", m @ Vector((off, 0, 0)), size, mat, Matrix.Rotation(a, 4, "Z"), bevel)


# The catch pins, each a flat pad under a tiled wedge.
for s in (1, -1):
    turn = Matrix.Rotation(s * math.pi / 2, 4, "Z")
    under, end = 39.1, 4.95
    wide = [
        (4.30, 0.75, under),
        (4.30, 0.75, under + 0.8),
        (end, 0.275, under),
        (end, 0.275, under + 0.15),
    ]
    p = [Vector((x, k * y, z)) for x, y, z in wide for k in (-1, 1)]
    bm = bmesh.new()
    v = [bm.verts.new(q) for q in p]
    for f in ((0, 1, 5, 4), (2, 6, 7, 3), (4, 5, 7, 6), (0, 4, 6, 2), (1, 3, 7, 5)):
        bm.faces.new([v[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.03, segments=2, affect="EDGES")
    layer = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for c in f.loops:
            c[layer].uv = (c.vert.co.y / 2 + 0.31, (c.vert.co.z + c.vert.co.x) / 1.732)
    m = bpy.data.meshes.new("pin")
    bm.to_mesh(m)
    bm.free()
    m.transform(turn)
    add("tiles", tinted(m, lambda *_: (0.55, 0.54, 0.52)), TILE, smooth=False)
    box("hull", turn @ Vector((4.77, 0, 39.05)), (0.34, 0.33, 0.10), METAL, turn, 0.01)
    box("hull", turn @ Vector((4.55, 0, 39.14)), (0.4, 0.7, 0.10), DARK, turn, 0.01)

# The lee side: the satellite door, vents, drogues, raceways, dishes and the plate for propellant.
back = math.pi


def curved(group, a0, a1, z0, z1, off, mat, n=24, rows=1):
    """A panel that follows the hull."""
    zs = np.linspace(z0, z1, rows + 1)
    add(group, grid(rows, n, lambda i, j: out(a0 + (a1 - a0) * j / n, girth(zs[i]) + off, zs[i]), lambda i, j: (j / n, i / rows)), mat)  # fmt: skip


def cover(a, z, wide, tall, off, mat):
    """A flat thing on the hull, square to it."""
    half = wide / 2 / girth(z)
    curved("hull", a - half, a + half, z - tall / 2, z + tall / 2, off, mat, 6, 2)


def outline(points, r, mat=DARK):
    pipe("hull", [out(a, girth(z) + 0.004, z) for a, z in points], r, mat, 6, close=True)


D0, D1 = math.radians(124), math.radians(236)
round_end = 0.425 / R
slot = [
    (D0 + round_end - round_end * math.cos(t), 35.75 + 0.425 * math.sin(t))
    for t in np.linspace(-math.pi / 2, math.pi / 2, 9)
]
slot += [(a, 36.175) for a in np.linspace(D0 + round_end, D1 - round_end, 40)[1:-1]]
slot += [
    (D1 - round_end + round_end * math.cos(t), 35.75 + 0.425 * math.sin(t))
    for t in np.linspace(math.pi / 2, -math.pi / 2, 9)
]
slot += [(a, 35.325) for a in np.linspace(D1 - round_end, D0 + round_end, 40)[1:-1]]
outline(slot, 0.022)
for k in range(40):  # upright slots under the door
    a = math.radians(122 + 116 * (k + 0.5) / 40)
    if min(abs(math.degrees(a) - q) for q in (140, 220, 165, 195)) > 2.5:
        fitting(a, 32.8, (0.03, 0.07, 0.95), BLACK, 0.0)
for a, z in (
    (156, 2.55),
    (204, 2.55),
    (140, 34.5),
    (220, 34.5),
):  # drogues, all facing straight back
    a = math.radians(a)
    x, y, _ = out(a, R, z)
    face = min(x - 0.10, -R * math.cos(math.asin(min(1, (abs(y) + 0.4) / R))) - 0.42)
    tube("hull", (x + 0.35, y, z), (face, y, z), 0.40, METAL, 40, tile=1)
    cone = lathe([(0.0, -0.36), (0.10, -0.35), (0.34, -0.005), (0.36, 0.006)], 40)
    add("hull", cone, DARK, along((face, y, z), (face - 1, y, z)))
for s in (-1, 1):  # raceways, ending in the vents' hoods
    a = back + s * math.radians(15)
    zs = np.linspace(3.4, 34.6, 40)
    shell(
        zs,
        4,
        a - 0.045,
        a + 0.045,
        0.16,
        STEEL,
        burnt,
        "hull",
        lambda b, z: (b * 2 / math.pi, z / 3.66),
    )
    for e in (-0.045, 0.045):
        k = 1 if e > 0 else -1
        add("hull", grid(1, 30, lambda i, j: out(a + e, R + (0.16 if (i > 0) == (k > 0) else 0), 3.4 + 31.2 * j / 30), lambda i, j: (i, j)), METAL)  # fmt: skip
    ball = lathe(
        [(0.20 * math.cos(t), 0.9 * math.sin(t)) for t in np.linspace(0, math.pi / 2, 8)], 20
    )
    add("hull", ball, METAL, Matrix.Translation(out(a, R, 34.6)))
    fitting(back + s * math.radians(13), 3.0, (0.42, 0.75, 1.3), METAL, 0.05, 0.12)
    fitting(back + s * math.radians(13), 2.36, (0.34, 0.62, 0.04), BLACK, 0.05, 0.0)
    cover(back + s * math.radians(32), 41.0, 0.75, 0.75, 0.03, DARK)
    fitting(back + s * 0.045, 3.05, (0.08, 0.27, 0.87), METAL, 0.05)
    tube(
        "hull",
        out(back + s * 0.045, R + 0.05, 3.0),
        out(back + s * 0.045, R + 0.17, 3.0),
        0.11,
        DARK,
        24,
    )
    fitting(back + s * 0.093, 3.05, (0.12, 0.05, 1.15), DARK, 0.05)
tube(
    "hull", out(math.radians(224), R - 0.1, 9), out(math.radians(224), R + 0.02, 9), 0.30, DARK, 32
)
for k in range(30):  # a band of slats
    a = math.radians(130 + 100 * (k + 0.5) / 30)
    if abs(abs(math.degrees(a) - 180) - 15) > 4:
        fitting(a, 6.0, (0.03, 0.12, 0.5), DARK, 0.0)
for a in (128, 150, 172, 188, 210, 232):  # cameras and small covers
    fitting(math.radians(a), 37.6, (0.10, 0.22, 0.16), METAL, 0.02)

# Under the skirt: a dark bay with a shield the nozzles come through.
wall = lathe([(4.44, 0.0), (4.40, 3.3)], 96, tile=(24, 3))
wall.flip_normals()
add("hull", wall, BAY)
add("hull", lathe([(4.40, 0.0), (4.50, 0.0)], 96), METAL)
floor = lathe([(0.0, 3.25), (4.42, 3.05)], 96, tile=(12, 6))
floor.flip_normals()
add("hull", floor, BAY)
for k in range(24):  # stiffeners round the skirt
    a = 2 * math.pi * k / 24
    box("hull", out(a, 4.36, 1.6), (0.12, 0.05, 3.0), BAY, Matrix.Rotation(a, 4, "Z"), 0.01)
for z in (0.35, 1.7):
    ring = lathe([(4.42, z - 0.05), (4.28, z - 0.05), (4.28, z + 0.05), (4.42, z + 0.05)], 96)
    add("hull", ring, BAY)


def nozzle(group, contour, height, mat, hoops=(), seg=64):
    """(height above the exit, radius) pairs as a wall with an inside."""
    rows = [(r, h - height) for h, r in contour]
    add(group, lathe(rows, seg, tile=(8, 1)), mat)
    inner = lathe([(r - 0.018, h) for r, h in rows], seg, tile=(8, 1))
    inner.flip_normals()
    add(group, inner, COPPER)
    add(group, lathe([(rows[0][0] - 0.018, -height), (rows[0][0], -height)], seg), mat)
    for h in hoops:
        r = float(np.interp(h, [c[0] for c in contour], [c[1] for c in contour]))
        pipe(group, [(r * math.cos(t), r * math.sin(t), h - height) for t in np.linspace(0, 2 * math.pi, 49)[:-1]], 0.022, METAL, 6, close=True)  # fmt: skip


# The three that swivel, their exits level with the skirt.
PIVOT = 2.9
ENGINES = [(0.55, 0.953), (0.55, -0.953), (-1.1, 0.0)]
SEA = [
    (0, 0.65),
    (0.2, 0.62),
    (0.5, 0.55),
    (0.8, 0.45),
    (1.0, 0.37),
    (1.25, 0.25),
    (1.5, 0.16),
    (1.62, 0.20),
    (1.85, 0.21),
]
for k, (x, y) in enumerate(ENGINES):
    g = f"raptor_{k}"
    nozzle(g, SEA, PIVOT, BELL, (0.06, 1.09, 1.14))
    tube(g, (0, 0, 1.85 - PIVOT), (0, 0, 1.98 - PIVOT), 0.29, METAL, 32)
    tube(g, (0, 0, 1.98 - PIVOT), (0, 0, 2.56 - PIVOT), 0.20, METAL, 32)
    tube(g, (0, 0, 2.56 - PIVOT), (0, 0, 2.62 - PIVOT), 0.25, METAL, 32)
    tube(g, (0, 0, 2.62 - PIVOT), (0, 0, 0.35), 0.13, DARK, 24)
    turn = math.atan2(y, x)
    for off, r, h in (
        (0.5, 0.13, 0.9),
        (-0.7, 0.11, 0.75),
    ):  # its two pumps, folded into the casting
        c, s = math.cos(turn + off), math.sin(turn + off)
        tube(
            g,
            (0.30 * c, 0.30 * s, 1.75 - PIVOT),
            (0.27 * c, 0.27 * s, 1.75 + h - PIVOT),
            r,
            METAL,
            24,
        )
        pipe(
            g,
            arc(
                (0.30 * c, 0.30 * s, 1.78 - PIVOT),
                (0.40 * c, 0.40 * s, 1.08 - PIVOT),
                (0.12 * c, 0.12 * s, 0),
                10,
            ),
            0.05,
            METAL,
            12,
        )
    for off in (1.9, 2.9):  # the struts that swivel it
        c, s = math.cos(turn + off), math.sin(turn + off)
        tube(g, (0.26 * c, 0.26 * s, 1.95 - PIVOT), (0.55 * c, 0.55 * s, 0.15), 0.045, DARK, 12)

# The three for a vacuum. The bay hides everything above their nozzles.
VAC = [
    (0, 1.17),
    (0.4, 1.11),
    (0.9, 1.01),
    (1.5, 0.87),
    (2.1, 0.69),
    (2.6, 0.51),
    (3.0, 0.34),
    (3.3, 0.19),
]
for k in range(3):
    nozzle(f"vacuum_{k}", VAC, 0.0, BELL, (0.05, 0.5, 1.0, 1.5, 2.0, 2.5), 72)
    for t in range(3):  # braces to the skirt
        a = 2 * math.pi * t / 3 + math.pi / 3
        tube(f"vacuum_{k}", (0.98 * math.cos(a), 0.98 * math.sin(a), 1.0), (1.35 * math.cos(a), 1.35 * math.sin(a), 1.3), 0.03, METAL, 8)  # fmt: skip


# The flaps. Each is drawn from its outline: how far along the hinge its edge begins and ends at
# each share of its reach, and how thick it is there.
def flap(group, start, axis, reach, long, span, thick, faces, hidden=0.0):
    """`axis` runs up the hinge from `start`, `reach` away from it. Its belly side comes first in `faces`."""
    axis, reach = Vector(axis).normalized(), Vector(reach).normalized()
    belly = (reach.cross(axis)).normalized()
    if belly.x < 0:
        belly = -belly
    n, half = 30, 10
    tip = thick(1.0) / 2
    shares = [hidden + (1 - tip / span - hidden) * i / 14 for i in range(15)] + [1 - tip / span * (1 - math.sin(t)) for t in np.linspace(0, math.pi / 2, 7)[1:]]  # fmt: skip
    rows = []
    for t in shares:
        fat = thick(t) / 2
        past = max(0.0, (t - (1 - tip / span)) / (tip / span))
        shrink = math.sqrt(max(1e-4, 1 - past**2))
        fat *= shrink
        z0, z1 = long(t)
        cut = tip * (1 - shrink)
        z0, z1 = z0 + cut, z1 - cut
        loop = []
        for j in range(n):  # up the belly side
            loop.append((z0 + fat + (z1 - z0 - 2 * fat) * j / (n - 1), fat))
        for j in range(1, half):
            a = math.pi * j / half
            loop.append((z1 - fat + fat * math.sin(a), fat * math.cos(a)))
        for j in range(n):
            loop.append((z1 - fat - (z1 - z0 - 2 * fat) * j / (n - 1), -fat))
        for j in range(1, half):
            a = math.pi * j / half
            loop.append((z0 + fat - fat * math.sin(a), -fat * math.cos(a)))
        rows.append([reach * (t * span) + axis * u + belly * w for u, w in loop])
    count = len(rows[0])
    whole = grid(len(rows) - 1, count, lambda i, j: rows[i][j], lambda i, j: (0, 0), close=True)
    whole.calc_loop_triangles()
    flip = whole.polygons[5 * count + n // 2].normal.dot(belly) < 0
    if flip:
        whole.flip_normals()
    for loop in whole.loops:
        p = whole.vertices[loop.vertex_index].co
        whole.uv_layers[0].data[loop.index].uv = (p.dot(reach) / (8 * HEX), p.dot(axis) / (8 * ROW))
    sides = {}
    for f in whole.polygons:
        front = f.normal.dot(belly) > -0.35
        sides.setdefault(front, []).append(f.index)
    for front, mat in ((True, faces[0]), (False, faces[1])):
        bm = bmesh.new()
        bm.from_mesh(whole)
        keep = set(sides[front])
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context="FACES")
        m = bpy.data.meshes.new("flap")
        bm.to_mesh(m)
        bm.free()
        paint = (lambda x, y, z: (0.45 + 0.15 * wave(x, y, z),) * 3) if mat is TILE else (lambda x, y, z: tuple(np.array([1.0, 0.92, 0.80]) * (0.8 + 0.25 * wave(x, 2 * y, z))))  # fmt: skip
        add(group, tinted(m, paint), mat)


# Forward: a flat plate from a hinge that leans in with the nose. `H` is the point it turns about.
low, high = Vector(out(math.radians(98), 4.0, 43.3)), Vector(out(math.radians(98), 2.2, 48.6))
AXIS_F = (high - low).normalized()
FORE = (-0.375, 0.927, 0.0)
H_F = Vector((-0.44, 3.11, 45.0))
base = (low - H_F).dot(AXIS_F)
long_f = (high - low).length
# Its outer edge runs up the ship from z = 42.4 to 44.4, 3.7 m out.
SPAN_F = 3.7
edge = [
    (Vector((0, 0, z)) - Vector((0, 0, H_F.z))).dot(Vector((0, 0, 1))) / AXIS_F.z
    for z in (42.4, 44.4)
]


def fore(t):
    return base + (edge[0] - base) * t, base + long_f + (edge[1] - base - long_f) * t


SPAN_A, AFT = 4.0, (0.0, 1.0, 0.0)
H_A = Vector((0, 4.5, 6.0))


def aft(t):
    return 1.4 - 6, (15 - 6) + (8.6 - 15) * t


for k, s in enumerate((1, -1)):
    mirror = Matrix.Diagonal((1, s, 1))
    flap(
        f"flap_{k}",
        H_F,
        mirror @ AXIS_F,
        mirror @ Vector(FORE),
        fore,
        SPAN_F,
        lambda t: 0.34,
        (TILE, STEEL),
        0.02,
    )
    flap(
        f"flap_{2 + k}",
        H_A,
        (0, 0, 1),
        mirror @ Vector(AFT),
        aft,
        SPAN_A,
        lambda t: 0.70 - 0.35 * t,
        (TILE, TILE),
        0.02,
    )
    # The fixed fairings the hinges hide in.
    hub = [
        (0.38, 1.25),
        (0.41, 1.4),
        (0.41, 15.0),
        (0.36, 15.6),
        (0.24, 16.2),
        (0.08, 16.65),
        (0.0, 16.7),
    ]
    fair = lathe([(0.0, 1.25), *hub], 28, tile=(1.3, 1))
    for loop in fair.loops:
        fair.uv_layers[0].data[loop.index].uv[1] = fair.vertices[loop.vertex_index].co.z / (8 * ROW)
    fair.transform(Matrix.Translation((0, s * 4.44, 0)))
    for v in fair.vertices:  # none of it inside the skirt
        away = math.hypot(v.co.x, v.co.y)
        if away < R - 0.02:
            v.co.x, v.co.y = v.co.x * (R - 0.02) / away, v.co.y * (R - 0.02) / away
    add("tiles", tinted(fair, ash), TILE)
    a, b = mirror @ (low - AXIS_F * 0.15), mirror @ (high + AXIS_F * 0.15)
    slim = lathe(
        [
            (0.0, 0.0),
            (0.14, 0.05),
            (0.21, 0.3),
            (0.21, long_f),
            (0.10, long_f + 0.25),
            (0.0, long_f + 0.3),
        ],
        24,
    )
    for loop in slim.loops:
        slim.uv_layers[0].data[loop.index].uv[1] = slim.vertices[loop.vertex_index].co.z / (8 * ROW)
    slim.transform(along(a, b))
    add("tiles", tinted(slim, ash), TILE)
    for z in np.linspace(-0.9, 2.6, 3):  # hinge blocks
        at = mirror @ (H_F + AXIS_F * float(z))
        tube("hull", at - (mirror @ AXIS_F) * 0.16, at + (mirror @ AXIS_F) * 0.16, 0.24, DARK, 20)

# Put it together

root = empty("starship", (0, 0, 0))
made = {name: joined(name) for name in groups}
for part in made.values():
    part.parent = root
for k, (x, y) in enumerate(ENGINES):
    made[f"raptor_{k}"].location = (x, y, PIVOT)
for k in range(3):
    made[f"vacuum_{k}"].location = out(2 * math.pi * k / 3, 2.95, 0.0)
for k, at in enumerate(
    (H_F, Matrix.Diagonal((1, -1, 1)) @ H_F, H_A, Matrix.Diagonal((1, -1, 1)) @ H_A)
):
    made[f"flap_{k}"].location = at
result = {
    "triangles": {k: sum(len(p.vertices) - 2 for p in o.data.polygons) for k, o in made.items()},
    "outline": [round(girth(z), 3) for z in (43.3, 48.6, 51, 52)],
}
