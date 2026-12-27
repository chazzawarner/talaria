# ruff: noqa: F821, B023, E501 (shapes.py runs first in the same session; shapes are used at once)
"""Builds the International Space Station as Crew Dragon met it in May 2020. See README.md.

Metres; x forward along the orbit, z to the zenith, y to port. The origin is in the middle of the
forward docking port, IDA-2. Run shapes.py first. Moving parts are their own objects, each with its
origin at its joint: arrays_port and arrays_starboard turn about y, and radiators_port and
radiators_starboard about x.
"""

import math

import numpy as np

SHIELD = material("shield", base="shield_base", normal="shield_normal", orm="shield_orm", metal=1)
CLOTH = material(
    "white_cloth", base="white_cloth_base", normal="white_cloth_normal", rough=0.8, bump=0.45
)
GREY = material(
    "grey_cloth", base="grey_cloth_base", normal="grey_cloth_normal", rough=0.75, bump=0.6
)
PITCH = material(
    "black_cloth", base="black_cloth_base", normal="black_cloth_normal", rough=0.7, bump=0.5
)
FOIL = material("foil", base="foil_base", normal="foil_normal", orm="foil_orm", metal=1, both=True)
METAL = material("metal", base="metal_base", orm="metal_orm", metal=1)
ARRAY = material("array", base="array", rough=0.28, metal=0.2, both=True)
CELLS = material("cells", base="cells", rough=0.25, metal=0.1, both=True)
PANEL = material("radiator", base="panel", rough=0.35, both=True)
MARK = material("docking_target", base="mark", rough=0.6)
WHITE = material("white_paint", (0.78, 0.78, 0.76), 0.5)
TRUSS = material("truss", (0.55, 0.55, 0.56), 0.4, 0.6)
DARK = material("dark_metal", (0.05, 0.05, 0.055), 0.45, 0.6)
BLACK = material("black", (0.008, 0.008, 0.009), 0.7, both=True)
GOLD = material("handrail", (0.72, 0.42, 0.08), 0.4, 0.5)
PETAL = material("anodised", (0.50, 0.45, 0.36), 0.42, 0.8)
COPPER = material("copper", (0.62, 0.24, 0.12), 0.35, 0.7)
GLASS = material("lens", (0.01, 0.02, 0.03), 0.05)


def ring_of(r, x, a):
    return (x, r * math.cos(a), r * math.sin(a))


def turned(group, a, b, profile, mat, seg=40, tile=0.5):
    """(distance, radius) pairs turned about the line from a towards b, textures at one size."""
    m = lathe([(r, s) for s, r in profile], seg)
    widest = max(r for _, r in profile)
    round_ = max(1, round(2 * math.pi * widest * tile))
    path = [0.0]
    for p, q in zip(profile, profile[1:], strict=False):
        path.append(path[-1] + math.hypot(q[0] - p[0], q[1] - p[1]) * tile)
    for poly in m.polygons:
        i = poly.index // seg
        for n, k in enumerate(poly.loop_indices):
            u = m.uv_layers[0].data[k].uv[0]
            m.uv_layers[0].data[k].uv = (u * round_, path[i + (n > 1)])
    add(group, m, mat, along(a, b))


def module(a, b, r, mat=None, end=0.55, neck=1.0, seg=48, group="modules", rails=6, caps=METAL):
    """A pressurised cylinder with coned ends, its joints, and handrails."""
    mat = mat or SHIELD
    long = (Vector(b) - Vector(a)).length
    turned(group, a, b, [(0.0, 0.0005), (0.0, neck), (end, r - 0.06), (end, r)], caps, seg)
    turned(group, a, b, [(end, r), (long - end, r)], mat, seg)
    turned(
        group,
        a,
        b,
        [(long - end, r), (long - end, r - 0.06), (long, neck), (long, 0.0005)],
        caps,
        seg,
    )
    for s in (end + 0.02, long / 2, long - end - 0.02):
        turned(group, a, b, [(s - 0.03, r), (s - 0.03, r + 0.025), (s + 0.03, r + 0.025), (s + 0.03, r)], METAL, seg)  # fmt: skip
    turn = along(a, b)
    for k in range(rails):
        t = 2 * math.pi * (k + 0.5) / rails
        out = Vector((math.cos(t), math.sin(t), 0))
        for i in range(max(1, int((long - 2 * end) / 1.6))):
            s = end + 0.35 + 1.6 * i
            p, q = (
                turn @ (out * (r + 0.09) + Vector((0, 0, s))),
                turn @ (out * (r + 0.09) + Vector((0, 0, s + 0.8))),
            )
            tube(group, p, q, 0.017, GOLD, 6)
            for e in (s + 0.02, s + 0.78):
                tube(
                    group,
                    turn @ (out * r + Vector((0, 0, e))),
                    turn @ (out * (r + 0.09) + Vector((0, 0, e))),
                    0.014,
                    GOLD,
                    5,
                )


def lie(at, corners, group, mat, uv):
    sheet(group, [Vector(at) + Vector(c) for c in corners], mat, uv=uv)


# The docking port, IDA-2: a white collar, a flange with hooks, three petals leaning in.

HERE = (0, 0, 0)
FWD, AFT = (1, 0, 0), (-1, 0, 0)
turned("port", (-0.68, 0, 0), HERE, [(0, 1.16), (0.05, 1.20), (0.38, 1.18), (0.46, 1.10), (0.50, 0.98)], CLOTH, 72, 1.0)  # fmt: skip
turned(
    "port",
    (-0.18, 0, 0),
    HERE,
    [(0, 0.98), (0.02, 0.86), (0.15, 0.80), (0.168, 0.765), (0.18, 0.752)],
    WHITE,
    96,
)
turned("port", HERE, AFT, [(0, 0.70), (0, 0.752)], METAL, 96)
turned(
    "port",
    (-0.001, 0, 0),
    FWD,
    [(0.0, 0.70), (0.004, 0.695), (0.004, 0.683), (0.0, 0.678)][::-1],
    COPPER,
    96,
)
turned("port", HERE, AFT, [(0.0, 0.678), (0.01, 0.63), (0.0, 0.63)][::-1], METAL, 96)
turned("port", (0.004, 0, 0), AFT, [(0.0, 0.63), (0.012, 0.575), (0.02, 0.575)][::-1], METAL, 96)
turned("port", (0, 0, 0), AFT, [(1.1, 0.0005), (1.1, 0.50), (0.60, 0.575), (0.0, 0.575)], BLACK, 72)
for k in range(24):
    turn = Matrix.Rotation(2 * math.pi * k / 24, 4, "X")
    if k % 2 == 0:
        box("port", turn @ Vector((0.002, 0.725, 0)), (0.016, 0.035, 0.06), DARK, turn, 0.002)
    box("port", turn @ Vector((-0.10, 0.85, 0)), (0.10, 0.05, 0.09), PETAL if k % 3 else DARK, turn)
for k in range(3):
    mid = math.radians(30 + 120 * k)
    n, half = 14, math.radians(27)

    def petal(i, j, mid=mid, lift=0.0):
        t = i / 8
        a = mid + (2 * j / n - 1) * half * (1 - 0.62 * t)
        return ring_of(0.590 - 0.155 * t - lift, 0.005 + 0.205 * t, a)

    uv = lambda i, j: (j / n, i / 8)  # noqa: E731
    add("port", grid(8, n, petal, uv), PETAL)
    add("port", grid(8, n, lambda i, j: petal(i, n - j, lift=0.014), uv), PETAL)
    edge = (
        [petal(i, 0) for i in range(9)]
        + [petal(8, j) for j in range(1, n)]
        + [petal(i, n) for i in range(8, -1, -1)]
    )
    pipe("port", edge, 0.008, METAL, 6)
    turn = Matrix.Rotation(mid + math.pi / 3, 4, "X")
    box("port", turn @ Vector((-0.02, 0.600, 0)), (0.05, 0.05, 0.16), METAL, turn)
# The target, on a stand, for the cameras to line up on.
turned("port", (-1.09, 0, 0), FWD, [(0.0, 0.50), (0.01, 0.0005)], PITCH, 48)
sheet(
    "port",
    [(-1.07, 0.30, -0.30), (-1.07, -0.30, -0.30), (-1.07, -0.30, 0.30), (-1.07, 0.30, 0.30)][::-1],
    MARK,
    uv=((0, 0), (1, 0), (1, 1), (0, 1)),
)
tube("port", (-1.07, 0, 0), (-0.80, 0, 0), 0.02, DARK, 12)
for turn in (0, math.pi / 2):
    box("port", (-0.80, 0, 0), (0.012, 0.16, 0.022), WHITE, Matrix.Rotation(turn, 4, "X"), 0.002)
for a, far in (
    (60, 1.22),
    (120, 1.22),
    (240, 1.22),
    (300, 1.22),
    (0, 1.25),
    (180, 1.25),
):  # reflectors and boxes
    turn = Matrix.Rotation(math.radians(a), 4, "X")
    box("port", turn @ Vector((-0.36, far, 0)), (0.20, 0.16, 0.24), WHITE, turn, 0.01)
    tube("port", turn @ Vector((-0.26, far, 0)), turn @ Vector((-0.20, far, 0)), 0.055, GLASS, 20)
    tube("port", turn @ Vector((-0.26, far, 0)), turn @ Vector((-0.215, far, 0)), 0.066, DARK, 20)
for k in range(8):  # cables tied down round the collar
    a = 2 * math.pi * k / 8 + 0.2
    pts = [
        ring_of(1.20 + 0.035 * math.sin(5 * t), -0.62 + 0.42 * t, a + 0.30 * t * (-1) ** k)
        for t in np.linspace(0, 1, 14)
    ]
    pipe("port", pts, 0.013, WHITE, 6)

# PMA-2, a cone that leans, from the docking port to Harmony.
B0, B1 = -2.95, -0.68
rows = 14


def pma(i, j, at0=B0, at1=B1):
    t, a = i / rows, 2 * math.pi * j / 64
    fat = 0.99 + (0.90 - 0.99) * t + 0.28 * math.sin(math.pi * min(1.0, t * 1.25)) * (t < 0.8)
    fat = max(fat, 1.0 - 0.02 * t)
    return (at0 + (at1 - at0) * t, fat * math.cos(a), fat * math.sin(a))


add("port", grid(rows, 64, pma, lambda i, j: (j / 64 * 6, i / rows * 2)), PITCH)
for x, r in ((-1.02, 1.11), (-1.75, 1.32), (-2.45, 1.30)):
    turned("port", (x, 0, 0), FWD, [(0, r - 0.03), (0, r), (0.07, r), (0.07, r - 0.03)], WHITE, 64)
for k in range(16):  # white spots on the shields, and their straps
    a = 2 * math.pi * k / 16
    for x in (-1.4, -2.1):
        spot = Vector(ring_of(1.305, x, a))
        tube("port", spot, spot + Vector(ring_of(0.02, 0, a)), 0.085, WHITE, 18)
for k in range(10):
    a = 2 * math.pi * k / 10 + 0.1
    pts = [
        ring_of(1.35 + 0.05 * math.sin(7 * t + k), -2.8 + 2.0 * t, a + 0.35 * math.sin(3 * t + k))
        for t in np.linspace(0, 1, 22)
    ]
    pipe("port", pts, 0.016, rnd.choice([WHITE, WHITE, DARK]), 6)
for a in (25, 95, 155, 215, 265, 335):
    turn = Matrix.Rotation(math.radians(a), 4, "X")
    tube(
        "port",
        turn @ Vector((-1.9, 1.40, -0.25)),
        turn @ Vector((-1.9, 1.40, 0.25)),
        0.017,
        GOLD,
        8,
    )
    box(
        "port",
        turn @ Vector((-1.6, 1.36, 0.1)),
        (0.28, 0.10, 0.22),
        rnd.choice([WHITE, FOIL]),
        turn,
        0.01,
    )

# The pressurised modules, from the front.

N2, LAB, N1 = (-10.15, -2.95), (-18.65, -10.15), (-24.15, -18.65)


def on_axis(span):
    return (span[0], 0, 0), (span[1], 0, 0)


module(*on_axis(N2), 2.22, seg=72, end=0.75, rails=10)
module(*on_axis(LAB), 2.15, seg=56)
module(*on_axis(N1), 2.28, seg=56)
for z in (-1, 1):  # Harmony's upper and lower ports
    turned(
        "modules",
        (-5.0, 0, z * 2.1),
        (-5.0, 0, z * 3),
        [(0, 1.05), (0.28, 1.05), (0.28, 0.9), (0.24, 0.0005)],
        METAL,
    )
for k in range(10):  # the outside of Harmony, near where one looks
    turn = Matrix.Rotation(2 * math.pi * k / 10, 4, "X")
    box(
        "modules",
        turn @ Vector((rnd.uniform(-9, -4.2), 2.27, 0.35)),
        (0.35, 0.10, 0.25),
        rnd.choice([WHITE, FOIL, DARK]),
        turn,
        0.01,
    )
for sy in (-1, 1):  # a grapple fixture either side
    turned(
        "modules",
        (-3.55, sy * 1.7, 1.3),
        (-3.0, sy * 1.9, 1.5),
        [(0, 0.28), (0.05, 0.28), (0.06, 0.05), (0.3, 0.03), (0.31, 0.0005)],
        WHITE,
        24,
    )
# PMA-3 and its adapter on top of Harmony.
turned(
    "modules", (-5.0, 0, 2.35), (-5.0, 0, 4), [(0, 1.0), (0.5, 1.3), (1.4, 1.2), (2.2, 0.95)], PITCH
)
turned(
    "modules",
    (-5.0, 0, 4.55),
    (-5.0, 0, 6),
    [(0, 1.18), (0.4, 1.18), (0.5, 0.98), (0.66, 0.75), (0.66, 0.60), (0.3, 0.58), (0.3, 0.0005)],
    CLOTH,
)
# HTV-9 below, a week after it arrived.
turned(
    "modules",
    (-5.0, 0, -2.4),
    (-5.0, 0, -9),
    [(0, 1.1), (0.35, 1.2), (0.9, 2.18), (3.2, 2.2)],
    CLOTH,
)
turned("modules", (-5.0, 0, -5.6), (-5.0, 0, -9), [(0, 2.2), (1.9, 2.2)], FOIL)
turned(
    "modules",
    (-5.0, 0, -7.5),
    (-5.0, 0, -9),
    [(0, 2.2), (4.2, 2.2), (4.2, 1.2), (4.1, 0.0005)],
    CELLS,
)
for z in (-5.6, -7.45, -9.6):
    turned(
        "modules",
        (-5.0, 0, z),
        (-5.0, 0, z - 1),
        [(0, 2.2), (0, 2.24), (0.09, 2.24), (0.09, 2.2)],
        WHITE,
    )
for k in range(4):
    a = math.pi / 4 + math.pi / 2 * k
    at = Vector((-5.0 + 0.8 * math.cos(a), 0.8 * math.sin(a), -11.7))
    turned("modules", at, at - Vector((0, 0, 1)), [(0, 0.08), (0.3, 0.2)], DARK, 20)
# Columbus to starboard, Kibo to port.
module((-6.55, -2.3, 0), (-6.55, -9.3, 0), 2.24)
module((-6.55, 2.3, 0), (-6.55, 13.5, 0), 2.2)
module((-6.55, 5.0, 2.2), (-6.55, 5.0, 6.4), 2.2, end=0.4, neck=1.2)
box("modules", (-6.55, 16.6, -0.6), (4.6, 5.2, 2.6), CLOTH, bevel=0.1, tile=0.5)
tube("modules", (-6.55, 13.4, -0.4), (-6.55, 14.2, -0.4), 0.9, METAL, 24)
for k in range(5):
    for sx in (-1, 1):
        size = (1.6, 0.85, rnd.uniform(0.9, 1.5))
        box(
            "modules",
            (-6.55 + sx * 3.1, 14.6 + 1.05 * k, -0.6 + rnd.uniform(-0.3, 0.3)),
            size,
            rnd.choice([CLOTH, WHITE, FOIL]),
            bevel=0.05,
        )
pipe(
    "modules",
    [(-4.2, 13.4, 1.2), (-4.0, 14.5, 3.0), (-4.3, 17.5, 3.4), (-4.8, 20.5, 2.0)],
    0.17,
    WHITE,
    12,
)
for x in (-9.0, -4.4):  # Columbus's outside shelves
    box("modules", (x, -10.2, 0.2), (1.3, 1.1, 1.3), rnd.choice([CLOTH, WHITE]), bevel=0.04)
# Around Unity: the airlock to starboard, Tranquility to port with the cupola below it.
module((-22.0, -2.3, 0), (-22.0, -4.3, 0), 1.9, CLOTH, end=0.2)
module((-22.0, -4.3, 0), (-22.0, -7.9, 0), 1.35, CLOTH, end=0.3, neck=0.8)
for x, z in ((-23.7, 1.2), (-20.3, 1.2), (-23.7, -1.2), (-20.3, -1.2)):
    ball = lathe(
        [(0.48 * math.sin(t), -0.48 * math.cos(t)) for t in np.linspace(0, math.pi, 14)], 24
    )
    add("modules", ball, CLOTH, Matrix.Translation((x, -3.3, z)))
module((-22.0, 2.3, 0), (-22.0, 9.0, 0), 2.25)
turned(
    "modules",
    (-22.0, 7.4, -2.2),
    (-22.0, 7.4, -4),
    [(0, 1.3), (0.5, 1.45), (1.0, 1.05), (1.0, 0.0005)],
    CLOTH,
)
turned(
    "modules",
    (-22.0, 7.4, -3.19),
    (-22.0, 7.4, -4),
    [(0, 0.45), (0.03, 0.42), (0.03, 0.0005)],
    GLASS,
)
for k in range(6):
    a = math.pi / 3 * k
    turn = Matrix.Rotation(a, 4, "Z")
    c = Matrix.Translation((-22.0, 7.4, 0)) @ turn
    box(
        "modules",
        c @ Vector((1.31, 0, -2.95)),
        (0.05, 0.75, 0.34),
        GLASS,
        c.to_3x3().to_4x4() @ Matrix.Rotation(0.67, 4, "Y"),
    )
module((-19.4, 7.4, 0), (-12.9, 7.4, 0), 2.28, CLOTH)
turned(
    "modules",
    (-24.6, 7.4, 0),
    (-30, 7.4, 0),
    [(0, 1.0), (0.5, 1.5), (1.4, 1.62), (3.2, 1.6), (4.0, 1.0), (4.1, 0.0005)],
    CLOTH,
)
# The Russian segment.
turned("russian", (-24.15, 0, 0), AFT, [(0, 1.0), (0.4, 1.25), (1.9, 0.75)], PITCH)
turned(
    "russian",
    (-38.6, 0, 0),
    FWD,
    [(0, 1.1), (0.7, 2.0), (5.2, 2.05), (5.8, 1.45), (10.4, 1.45), (11.2, 1.1), (12.6, 0.8)],
    GREY,
)
turned(
    "russian",
    (-51.7, 0, 0),
    FWD,
    [(0, 1.0), (0.05, 2.07), (4.9, 2.07), (6.9, 1.45), (10.3, 1.45), (11.0, 1.05), (13.1, 1.1)],
    GREY,
)
ball = lathe([(1.35 * math.sin(t), -1.35 * math.cos(t)) for t in np.linspace(0, math.pi, 20)], 36)
add("russian", ball, GREY, Matrix.Translation((-39.7, 0, 0)))
for sy in (-1, 1):  # Zvezda's wings, swept along the module's sides
    lie(
        (-48.0, 0, 0),
        [(-1.7, sy * 2.6, 0), (1.7, sy * 2.6, 0), (1.7, sy * 14.8, 0), (-1.7, sy * 14.8, 0)],
        "russian",
        CELLS,
        ((0, 0), (1.5, 0), (1.5, 5), (0, 5)),
    )
    tube("russian", (-48.0, sy * 2.0, -0.05), (-48.0, sy * 14.8, -0.05), 0.07, METAL, 10)
    lie(
        (-34.0, 0, 0),
        [(-0.6, sy * 2.0, 0), (0.6, sy * 2.0, 0), (0.6, sy * 3.2, 0), (-0.6, sy * 3.2, 0)],
        "russian",
        CELLS,
        ((0, 0), (1, 0), (1, 1), (0, 1)),
    )
turned(
    "russian",
    (-39.7, 0, 1.2),
    (-39.7, 0, 9),
    [(0, 0.8), (0.5, 1.27), (3.4, 1.27), (4.0, 0.8)],
    GREY,
)
turned(
    "russian",
    (-39.7, 0, -1.2),
    (-39.7, 0, -9),
    [(0, 0.8), (0.5, 1.27), (3.4, 1.27), (4.0, 0.8)],
    GREY,
)
turned(
    "russian",
    (-29.5, 0, -1.4),
    (-29.5, 0, -9),
    [(0, 0.8), (0.6, 1.17), (5.2, 1.17), (6.0, 0.8)],
    GREY,
)


def soyuz(at, way, wings, round_=True):
    """A ship at a Russian port: `way` is the direction it sticks out, `wings` where its cells reach."""
    at, way, wings = Vector(at), Vector(way), Vector(wings)
    p = [
        (0, 0.4),
        (0.3, 0.8),
        (0.9, 1.12),
        (1.8, 1.10),
        (2.5, 0.65),
        (2.6, 0.85),
        (3.3, 1.02),
        (4.5, 1.09),
        (4.7, 1.15),
        (6.5, 1.15),
        (7.1, 1.35),
        (7.2, 1.2),
        (7.15, 0.0005),
    ]
    if not round_:
        p = [
            (0, 0.5),
            (0.3, 0.85),
            (0.8, 1.1),
            (2.6, 1.1),
            (2.8, 1.0),
            (4.4, 1.1),
            (6.6, 1.1),
            (7.1, 1.35),
            (7.2, 1.2),
            (7.15, 0.0005),
        ]
    turned("russian", at, at + way, p, GREY, 36, 1.0)
    side = way.cross(wings)
    for s in (-1, 1):
        a, b = at + way * 5.5 + wings * s * 1.4, at + way * 5.5 + wings * s * 5.2
        quad = [a - way * 0.7, a + way * 0.7, b + way * 0.7, b - way * 0.7]
        sheet("russian", quad, CELLS, uv=((0, 0), (0.6, 0), (0.6, 1.8), (0, 1.8)))
        tube("russian", at + way * 5.5 + wings * s, a, 0.05, METAL, 8)
    box("russian", at + way * 1.4 + side * 1.2, (0.3, 0.3, 0.3), WHITE)


soyuz((-39.7, 0, 5.2), (0, 0, 1), (0, 1, 0))  # Soyuz MS-16
soyuz((-39.7, 0, -5.2), (0, 0, -1), (0, 1, 0), False)  # Progress MS-13
soyuz((-51.7, 0, 0), (-1, 0, 0), (0, 1, 0), False)  # Progress MS-14

# The truss, over Destiny, from tip to tip.

TX, TZ, BAY = -13.9, 4.75, 1.9
KEEL = [(-1.55, -1.75), (1.55, -1.75), (2.15, 0.35), (1.1, 1.75), (-1.1, 1.75), (-2.15, 0.35)]


def bay(y0, y1, k, scale=1.0):
    at = [Vector((TX + x * scale, 0, TZ + z * scale)) for x, z in KEEL]
    for i, p in enumerate(at):
        q = at[(i + 1) % 6]
        a, b = Vector((p.x, y0, p.z)), Vector((p.x, y1, p.z))
        tube("truss", a, b, 0.085, TRUSS, 6)
        tube("truss", a, (q.x, y0, q.z), 0.07, TRUSS, 6)
        tube(
            "truss",
            a if (i + k) % 2 else (q.x, y0, q.z),
            (q.x, y1, q.z) if (i + k) % 2 else b,
            0.05,
            TRUSS,
            5,
        )


stations = np.arange(-45.6, 45.61, BAY)
for k, y in enumerate(stations[:-1]):
    joint = 22.0 < abs(y + BAY / 2) < 24.5
    if not joint:
        bay(y, y + BAY, k, 1.0 if abs(y) < 22 else 0.86)
    for _ in range(4 if abs(y) < 25 else 2):  # boxes, tanks and batteries inside and out
        i = rnd.randrange(6)
        (x0, z0), (x1, z1) = KEEL[i], KEEL[(i + 1) % 6]
        t = rnd.uniform(0.25, 0.75)
        c = Vector((x0 + (x1 - x0) * t, 0, z0 + (z1 - z0) * t)) * rnd.uniform(0.55, 1.0)
        size = (rnd.uniform(0.6, 1.5), rnd.uniform(0.7, 1.5), rnd.uniform(0.5, 1.1))
        box(
            "truss",
            (TX + c.x, y + BAY / 2, TZ + c.z),
            size,
            rnd.choice([CLOTH, CLOTH, WHITE, FOIL, DARK, SHIELD]),
            bevel=0.03,
            tile=0.6,
        )
for s in (-1, 1):
    turned(
        "truss",
        (TX, s * 22.0, TZ),
        (TX, s * 30, TZ),
        [
            (0, 0.9),
            (0.2, 1.65),
            (0.9, 1.65),
            (1.0, 1.2),
            (1.6, 1.2),
            (1.7, 1.65),
            (2.4, 1.65),
            (2.5, 0.9),
        ],
        METAL,
        48,
    )
    tube("truss", (TX + 1.7, s * 2, TZ - 1.9), (TX + 1.7, s * 21, TZ - 1.9), 0.06, METAL, 8)
    tube("truss", (TX + 2.1, s * 0.0, TZ + 0.3), (TX + 2.1, s * 21, TZ + 0.3), 0.07, WHITE, 8)
box("truss", (TX, 0, TZ - 2.05), (3.6, 4.0, 0.7), CLOTH, bevel=0.05, tile=0.5)
for sx in (-1, 1):  # legs down to Destiny
    for sy in (-1, 1):
        tube(
            "truss",
            (TX + sx * 1.4, sy * 1.8, TZ - 1.8),
            (TX + sx * 1.2, sy * 1.2, 1.7),
            0.09,
            TRUSS,
            10,
        )
for y, z in ((6.0, 3.6), (-6.5, 3.2), (1.5, 4.2)):  # antennas on top
    tube("truss", (TX, y, TZ + 1.7), (TX, y, TZ + z), 0.05, WHITE, 8)
    dish = lathe([(0.0005, 0), (0.3, 0.04), (0.6, 0.17), (0.75, 0.3)], 32)
    add("truss", dish, WHITE, along((TX, y, TZ + z), (TX + 0.6, y + 0.2, TZ + z + 1)))
# The arm, at rest along the front of the truss.
elbow = [
    Vector(p)
    for p in ((TX + 2.9, -3.0, TZ - 0.2), (TX + 3.6, 3.6, TZ + 1.7), (TX + 3.2, 10.3, TZ - 0.3))
]
for a, b in zip(elbow, elbow[1:], strict=False):
    tube("truss", a, b, 0.19, CLOTH, 18)
for p in elbow:
    box("truss", p, (0.55, 0.75, 0.55), CLOTH, bevel=0.06)
tube("truss", (TX + 2.0, -3.0, TZ - 0.2), elbow[0], 0.28, METAL, 18)

# Radiators, three panels a side, folding out behind the truss.
for s, side in ((1, "port"), (-1, "starboard")):
    g = f"radiators_{side}"
    tube(g, (0, -6.0, 0), (0, 6.0, 0), 0.22, METAL, 16)
    for k in (-1, 0, 1):
        for i in range(8):
            x0, x1 = -0.8 - 2.75 * i, -0.8 - 2.75 * (i + 1) + 0.06
            y = k * 3.75
            quad = [(x1, y - 1.7, 0), (x0, y - 1.7, 0), (x0, y + 1.7, 0), (x1, y + 1.7, 0)]
            sheet(g, quad, PANEL)
        tube(g, (0, y, -0.12), (-22.7, y, -0.12), 0.05, METAL, 6)
    for y in (31.5, 46.5):  # and a small one by each pair of wings
        for i in range(6):
            x0, x1 = TX - 2.2 - 2.0 * i, TX - 2.2 - 2.0 * (i + 1) + 0.05
            quad = [
                (x1, s * y - 1.6, TZ - 1.6),
                (x0, s * y - 1.6, TZ - 1.6),
                (x0, s * y + 1.6, TZ - 1.6),
                (x1, s * y + 1.6, TZ - 1.6),
            ]
            sheet("truss", quad, PANEL)

# Solar wings: four a side, each two blankets either side of a mast, all turning together.
for s, side in ((1, "port"), (-1, "starboard")):
    g = f"arrays_{side}"
    tube(g, (0, s * 20.5, 0), (0, s * 29.6, 0), 0.5, METAL, 18)
    for y in (13.4, 28.6):
        c = s * y
        tube(g, (0, c, -2.2), (0, c, 2.2), 0.42, METAL, 18)
        for up in (-1, 1):
            z0, z1 = up * 2.6, up * 35.0
            for x in (-1, 1):
                a, b = x * 0.75, x * 5.35
                quad = [(0, c + a, z0), (0, c + b, z0), (0, c + b, z1), (0, c + a, z1)]
                sheet(g, quad, ARRAY, uv=((0, 0), (4, 0), (4, 28), (0, 28)))
                for z in (z0, z1):
                    box(
                        g,
                        (0, c + (a + b) / 2, z),
                        (0.28, abs(b - a) + 0.2, 0.35),
                        PETAL,
                        bevel=0.02,
                    )
            for q in range(3):  # the mast: three long members and their lacing
                t = 2 * math.pi * q / 3
                p = Vector((0.45 * math.cos(t), c + 0.45 * math.sin(t), 0))
                tube(g, p + Vector((0, 0, z0)), p + Vector((0, 0, z1)), 0.035, METAL, 5)
                t2 = 2 * math.pi * (q + 1) / 3
                p2 = Vector((0.45 * math.cos(t2), c + 0.45 * math.sin(t2), 0))
                for i in range(16):
                    z = z0 + (z1 - z0) * i / 16
                    tube(
                        g,
                        p + Vector((0, 0, z)),
                        p2 + Vector((0, 0, z + (z1 - z0) / 16)),
                        0.02,
                        METAL,
                        4,
                    )
    for k in range(3):  # what the outer wings stand on
        t = 2 * math.pi * k / 3
        tube(
            "truss",
            (TX + 0.8 * math.cos(t), s * 45.6, TZ + 0.8 * math.sin(t)),
            (TX + 0.6 * math.cos(t), s * 53.4, TZ + 0.6 * math.sin(t)),
            0.08,
            TRUSS,
            8,
        )

# Put it together

root = empty("iss", (0, 0, 0))
made = {name: joined(name) for name in groups}
for part in made.values():
    part.parent = root
for s, side in ((1, "port"), (-1, "starboard")):
    made[f"arrays_{side}"].location = (TX, s * 24.4, TZ)
    made[f"arrays_{side}"].rotation_euler = (0, math.radians(12), 0)
    made[f"radiators_{side}"].location = (TX - 2.0, s * 14.0, TZ - 1.0)
result = {
    "triangles": {n: sum(len(p.vertices) - 2 for p in o.data.polygons) for n, o in made.items()}
}
