# ruff: noqa: F821, B023, E501 (shapes.py runs first in the same session; shapes are used at once)
"""Builds SpaceX's Crew Dragon in Blender, nose cone open, rigged and textured. See README.md.

Metres; x out through the docking port, z towards the zenith once docked, y to the left. The docking
plane is x = 0. Run shapes.py first. Moving parts are their own objects, each with its origin at its
joint:
  ring is the soft-capture ring, its face at its own x = 0, and drawn back it sits at x = 0;
  strut_0..5 run from the docking tunnel to the ring, their ends in STRUTS;
  nose_cone turns about its hinge, and is modelled shut.
"""

import math

import numpy as np

HULL = material("hull", base="skin_base", normal="skin_normal", orm="skin_orm")
WHITE = material("white_paint", (0.80, 0.80, 0.78), 0.5)
NOSE = material("nose_paint", (0.82, 0.82, 0.80), 0.45)
LINER = material("nose_liner", (0.30, 0.34, 0.32), 0.6, both=True)
SCUFFED = material("bare_metal", base="scuffed_base", orm="scuffed_orm", metal=1)
SOLAR = material("solar", base="solar", rough=0.16)
RADIATOR = material("radiator", base="radiator_base", normal="radiator_normal", rough=0.45)
FOIL = material("foil", base="foil_base", normal="foil_normal", orm="foil_orm", metal=1, both=True)
SILVER = material("foil_silver", (0.62, 0.62, 0.64), 0.3, 1, normal="foil_normal", both=True)
METAL = material("metal", base="metal_base", orm="metal_orm", metal=1)
GOLD = material("anodised", (0.62, 0.52, 0.34), 0.4, 0.8)
DARK = material("dark_metal", (0.05, 0.05, 0.055), 0.45, 0.6, both=True)
BLACK = material("black", (0.008, 0.008, 0.009), 0.6, both=True)
SEAL = material("seal", (0.55, 0.055, 0.02), 0.5)
COPPER = material("copper", (0.62, 0.24, 0.12), 0.35, 0.7)
GLASS = material("lens", (0.01, 0.02, 0.03), 0.05)
YELLOW = material("kapton", (0.72, 0.60, 0.04), 0.3, 0.5)
BELL = material("engine", (0.16, 0.14, 0.13), 0.45, 0.9, both=True)

FRONT, BACK = -0.45, -3.45  # as in textures.py
X = [-0.45, -0.9, -1.5, -2.2, -2.9, -3.45]
R = [1.10, 1.30, 1.53, 1.75, 1.90, 1.97]
TRUNK_R, TRUNK_BACK = 1.83, -7.15
PODS = [math.radians(a) for a in (36, 144, 216, 324)]


def smooth(a, b, v):
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3 - 2 * t)


def apart(a, b):
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def girth(x):
    """A smooth curve through X and R."""
    k = min(max(np.searchsorted([-v for v in X], -x) - 1, 0), len(X) - 2)
    slope = np.gradient(R, X)
    h, t = X[k + 1] - X[k], (x - X[k]) / (X[k + 1] - X[k])
    return float(
        (2 * t**3 - 3 * t**2 + 1) * R[k] + (t**3 - 2 * t**2 + t) * h * slope[k]
        + (3 * t**2 - 2 * t**3) * R[k + 1] + (t**3 - t**2) * h * slope[k + 1]
    )  # fmt: skip


def lip(a):
    """Where the hollow behind an engine pod begins. It runs back towards the pod's sides."""
    return -2.52 - 0.30 * smooth(4, 17, math.degrees(min(apart(a, p) for p in PODS)))


def scoop(a, x):
    """How far into that hollow: 0 outside, 1 on its floor."""
    off = math.degrees(min(apart(a, p) for p in PODS))
    return smooth(lip(a), lip(a) - 0.10, x) * (1 - smooth(16.5, 19, off))


def skin(a, x):
    """Radius of the hull. Four pods swell from it, with a shallow valley between the pairs."""
    r = girth(x)
    off = math.degrees(min(apart(a, p) for p in PODS))
    swell = (
        (1 - smooth(9, 25, off)) * smooth(-0.85, -2.3, x) * (0.26 - 0.10 * smooth(-2.3, -3.4, x))
    )
    flat = min(apart(a, 0), apart(a, math.pi))
    valley = 0.035 * (1 - smooth(0.0, 0.32, flat)) * smooth(-1.0, -2.2, x) * smooth(-3.4, -2.9, x)
    floor = girth(x) - 0.16 * smooth(-3.42, -2.7, x)
    s = scoop(a, x)
    return (r + swell - valley) * (1 - s) + floor * s


def ring_of(r, x, a):
    return (x, r * math.cos(a), r * math.sin(a))


def surface(group, rows, cols, at, mat, tex, smooth_=True):
    add(group, grid(rows, cols, at, tex, close=False), mat, smooth=smooth_)


def turned(group, profile, mat, seg=96, tile=(8, 1), a0=0.0, a1=2 * math.pi):
    """(x, radius) pairs turned about x. Listed from the back forwards, the outside faces out."""
    n = len(profile) - 1
    surface(
        group, n, seg,
        lambda i, j: ring_of(profile[i][1], profile[i][0], a0 + (a1 - a0) * j / seg), mat,
        lambda i, j: (j / seg * tile[0], i / n * tile[1]),
    )  # fmt: skip


TO_X = Matrix(((0, 0, 1, 0), (0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, 0, 1)))  # a lathe's z to x


# The capsule

ROWS, STEP, COLS = 84, 64, 360  # the rows bend so that one runs along the lips


def row(i, a):
    if i <= STEP:
        return FRONT + (lip(a) - FRONT) * i / STEP
    if i <= STEP + 4:
        return lip(a) - 0.10 * (i - STEP) / 4
    return lip(a) - 0.10 + (BACK - lip(a) + 0.10) * (i - STEP - 4) / (ROWS - STEP - 4)


def hull_at(i, j):
    a = -2 * math.pi * j / COLS
    x = row(i, a)
    return ring_of(skin(a, x), x, a)


hull = grid(
    ROWS, COLS, hull_at,
    lambda i, j: (1 - j / COLS, (row(i, -2 * math.pi * j / COLS) - BACK) / (FRONT - BACK)),
)  # fmt: skip
for f in hull.polygons:
    i, a = f.index // COLS, math.atan2(f.center.z, f.center.y)
    hollow = i >= STEP and math.degrees(min(apart(a, p) for p in PODS)) < 18
    f.material_index = 1 if hollow or f.center.x < -3.36 else 0
hull.materials.append(HULL)
hull.materials.append(SCUFFED)
hull.shade_smooth()
hull.set_sharp_from_angle(angle=math.radians(50))
groups["body"] = [hull]
turned("body", [(-3.62, 1.84), (-3.60, 1.93), (-3.50, 1.985), (BACK, 1.97)], SCUFFED, tile=(6, 0.2))
for p in PODS:  # two SuperDracos look out of each hollow
    for side in (-1, 1):
        a = p + side * math.radians(6.5)
        at, out = Vector(ring_of(1.80, -2.62, a)), Vector(ring_of(0.55, -1.0, a)).normalized()
        bell = lathe([(0.05, 0), (0.075, 0.07), (0.115, 0.2), (0.128, 0.30)], 28)
        add("body", bell, BELL, along(at, at + out))
        add("body", lathe([(0.0, 0.05), (0.07, 0.06)], 20), BLACK, along(at, at + out))
    edge = [(p + t, lip(p + t) + 0.01) for t in np.linspace(-0.29, 0.29, 48)]
    pipe("body", [ring_of(skin(a, x) + 0.002, x, a) for a, x in edge], 0.018, SCUFFED, 8)

# The seam where the nose cone shuts, and the bulkhead inside it.
turned("body", [(-0.47, 1.105), (-0.455, 1.125), (-0.425, 1.125), (-0.41, 1.10)], SEAL)
turned("body", [(-0.41, 1.10), (-0.36, 1.06), (-0.28, 0.97), (-0.21, 0.86), (-0.18, 0.78)], WHITE)
for a in (41, 139, 221, 319):  # the four Dracos that push hardest aft, unused here
    a = math.radians(a)
    at, out = (
        Vector(ring_of(0.945, -0.262, a)),
        Vector((0.75, 0.55 * math.cos(a), 0.55 * math.sin(a))),
    )
    out.normalize()
    add(
        "body",
        lathe([(0.135, -0.06), (0.13, 0.034), (0.112, 0.036), (0.112, 0.030)], 36),
        WHITE,
        along(at, at + out),
    )
    add("body", lathe([(0.112, 0.030), (0.0, 0.031)], 36), BLACK, along(at, at + out))
for a in (0, 180):  # cameras and lidar, left and right
    a = math.radians(a)
    turn = Matrix.Rotation(a, 4, "X")
    box("body", turn @ Vector((-0.17, 0.93, 0)), (0.12, 0.13, 0.15), GOLD, turn)
    box("body", turn @ Vector((-0.105, 0.93, 0)), (0.01, 0.075, 0.085), GLASS, turn)
    for z in (-0.28, 0.28):
        tube(
            "body", turn @ Vector((-0.27, 0.98, z)), turn @ Vector((-0.17, 0.95, z)), 0.03, DARK, 16
        )
for a, d in ((112, 0.9), (122, 0.93), (131, 0.95), (68, 0.9), (250, 0.9), (290, 0.92)):
    a = math.radians(a)
    tube("body", ring_of(d, -0.26, a), ring_of(d - 0.01, -0.18, a), 0.028, DARK, 14)
for k in range(48):  # fasteners round the bulkhead
    a = 2 * math.pi * (k + 0.5) / 48
    tube("body", ring_of(1.045, -0.355, a), ring_of(1.052, -0.343, a), 0.008, METAL, 6)

# The docking adapter: a tunnel, its flange with hooks, and the hatch at the bottom.
turned("body", [(-0.24, 0.80), (-0.05, 0.775), (-0.012, 0.765), (0.0, 0.752)], METAL, tile=(10, 1))
turned("body", [(0.0, 0.752), (0.0, 0.70)], METAL, tile=(10, 1))
turned("body", [(0.0, 0.70), (0.004, 0.695), (0.004, 0.683), (0.0, 0.678)], COPPER)
turned("body", [(0.0, 0.678), (-0.01, 0.655), (-0.52, 0.63)], SILVER, tile=(8, 1))
turned("body", [(-0.52, 0.63), (-0.53, 0.42), (-0.60, 0.40)], DARK)
for k in range(24):
    a = 2 * math.pi * k / 24
    turn = Matrix.Rotation(a, 4, "X")
    box(
        "body",
        turn @ Vector((-0.03, 0.795, 0)),
        (0.075, 0.055, 0.075),
        GOLD if k % 2 else DARK,
        turn,
    )
    if k % 2:
        box("body", turn @ Vector((0.006, 0.725, 0)), (0.016, 0.035, 0.055), DARK, turn, 0.002)
for k in range(36):
    turn = Matrix.Rotation(2 * math.pi * (k + 0.5) / 36, 4, "X")
    m = lathe([(0.0, 0), (0.017, 0.0), (0.0, 0.05)], 4)
    add(
        "body",
        m,
        METAL,
        turn @ Matrix.Translation((-0.09, 0.79, 0)) @ Matrix.Rotation(-math.pi / 2, 4, "X"),
        smooth=False,
    )
for k in range(12):  # harness and boxes in the tunnel
    turn = Matrix.Rotation(2 * math.pi * (k + 0.3) / 12, 4, "X")
    box(
        "body",
        turn @ Vector((-0.30, 0.58, 0)),
        (0.20, 0.06, rnd.uniform(0.08, 0.2)),
        rnd.choice([DARK, METAL, GOLD, SILVER]),
        turn,
    )
    pipe(
        "body",
        [
            turn @ Vector(p)
            for p in arc((-0.12, 0.62, -0.1), (-0.45, 0.60, 0.12), (0, -0.05, 0), 10)
        ],
        0.008,
        WHITE,
        6,
    )
turned("body", [(-0.60, 0.42), (-0.585, 0.40), (-0.575, 0.2), (-0.57, 0.0005)], WHITE, tile=(1, 1))
box("body", (-0.55, 0, 0.24), (0.03, 0.34, 0.03), METAL)
box("body", (-0.55, -0.22, -0.05), (0.03, 0.03, 0.3), DARK)
tube("body", (-0.57, 0, 0), (-0.51, 0, 0), 0.075, DARK, 28)
ball = lathe([(0.06 * math.sin(t), -0.06 * math.cos(t)) for t in np.linspace(0, math.pi, 14)], 28)
add("body", ball, METAL, Matrix.Translation((-0.50, 0, 0)))

# The hinge, at the top.
HINGE = Vector((-0.34, 0, 1.09))
box("body", (-0.30, 0, 0.99), (0.10, 0.26, 0.20), DARK)
for y in (-0.10, 0.10):
    box("body", (-0.27, y, 1.05), (0.12, 0.03, 0.18), METAL)
tube("body", HINGE - Vector((0, 0.15, 0)), HINGE + Vector((0, 0.15, 0)), 0.028, METAL, 16)

# The soft-capture ring, its face at x = 0. Three petals lean inwards.
RING_R = 0.60
turned("ring", [(-0.06, 0.575), (-0.06, 0.625), (-0.045, 0.632), (-0.004, 0.628), (0.0, 0.618), (0.0, 0.585), (-0.006, 0.575), (-0.06, 0.575)], METAL, tile=(10, 1))  # fmt: skip
turned("ring", [(-0.052, 0.633), (-0.045, 0.637), (-0.03, 0.637), (-0.024, 0.632)], COPPER)
for k in range(3):
    mid = math.radians(90 + 120 * k)
    n = 14
    half = math.radians(27)

    def petal(i, j, mid=mid, lift=0.0):
        t = i / 8
        a = mid + (2 * j / n - 1) * half * (1 - 0.62 * t)
        r = 0.590 - 0.155 * t - lift
        return ring_of(r, -0.005 + 0.215 * t, a)

    uv = lambda i, j: (j / n, i / 8)  # noqa: E731
    surface("ring", 8, n, petal, GOLD, uv)
    surface("ring", 8, n, lambda i, j: petal(i, n - j, lift=0.014), GOLD, uv)
    edge = (
        [petal(i, 0) for i in range(9)]
        + [petal(8, j) for j in range(1, n)]
        + [petal(i, n) for i in range(8, -1, -1)]
    )
    pipe("ring", edge, 0.008, METAL, 6)
    turn = Matrix.Rotation(mid, 4, "X")
    box(
        "ring",
        turn @ Vector((0.09, 0.535, 0)),
        (0.07, 0.02, 0.09),
        DARK,
        turn @ Matrix.Rotation(-0.62, 4, "Z"),
    )
    turn = Matrix.Rotation(mid + math.pi / 3, 4, "X")
    box("ring", turn @ Vector((-0.03, 0.56, 0)), (0.05, 0.05, 0.13), DARK, turn)  # latch
    box("ring", turn @ Vector((0.0, 0.585, 0)), (0.02, 0.03, 0.05), METAL, turn, 0.003)
# Struts are one metre long along +x from their joint, and the app stretches them to the ring.
STRUTS = [
    (
        ring_of(0.60, -0.42, math.radians(30 + 120 * (k // 2) + (26 if k % 2 else -26) + 60)),
        ring_of(0.585, -0.05, math.radians(30 + 120 * (k // 2) + (7 if k % 2 else -7) + 60)),
    )
    for k in range(6)
]
for k in range(6):
    m = lathe([(0.0, 0.0), (0.017, 0.0), (0.017, 1.0), (0.0, 1.0)], 14)
    add(f"strut_{k}", m, METAL, TO_X.copy())

# The nose cone, shut, about its hinge.
cone = [
    (-0.42, 1.115),
    (-0.1, 1.045),
    (0.25, 0.90),
    (0.55, 0.70),
    (0.78, 0.47),
    (0.90, 0.28),
    (0.95, 0.13),
    (0.963, 0.0005),
]
t = np.linspace(0, len(cone) - 1, 60)
fine = [
    (
        float(np.interp(v, range(len(cone)), [c[0] for c in cone])),
        float(np.interp(v, range(len(cone)), [c[1] for c in cone])),
    )
    for v in t
]
for _ in range(14):  # round off the corners
    fine = (
        [fine[0]]
        + [
            ((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4)
            for a, b, c in zip(fine, fine[1:], fine[2:], strict=False)
        ]
        + [fine[-1]]
    )
turned("nose_cone", fine, NOSE)
turned("nose_cone", [(x - 0.045, max(r - 0.045, 0.0004)) for x, r in reversed(fine)], LINER)
turned("nose_cone", [(-0.42, 1.115), (-0.445, 1.10), (-0.465, 1.07)][::-1], NOSE)
turned("nose_cone", [(-0.20, 0.98), (-0.20, 0.80), (-0.16, 0.78)], WHITE)
turned("nose_cone", [(-0.16, 0.78), (0.02, 0.76), (0.02, 0.0005)], BLACK)
for k in range(30):
    a = 2 * math.pi * k / 30
    tube(
        "nose_cone",
        ring_of(0.90, -0.20, a),
        ring_of(0.90, -0.225, a),
        rnd.uniform(0.012, 0.028),
        rnd.choice([METAL, DARK, GOLD]),
        8,
    )
for s in (-1, 1):
    at = Vector((-0.24, s * 0.80, 0.33))
    tube("nose_cone", at, at - Vector((0.05, 0, 0)), 0.17, FOIL, 6)
    tube(
        "nose_cone",
        at - Vector((0.05, 0, 0)),
        at - Vector((0.13, 0, 0)),
        0.10,
        YELLOW,
        28,
        r2=0.085,
    )
box("nose_cone", (-0.36, 0, 0.98), (0.10, 0.20, 0.26), DARK)
box("nose_cone", (-0.27, 0, 0.80), (0.06, 0.16, 0.34), METAL)
box("nose_cone", (0.62, 0, -0.66), (0.012, 0.15, 0.05), DARK, Matrix.Rotation(0.75, 4, "Y"))
for part in groups["nose_cone"]:
    part.transform(Matrix.Translation(-HINGE))

# The trunk: solar cells to the zenith, radiators below, four fins, open at the back.
F = -3.62
n = 96
for a0, mat in ((0.0, SOLAR), (math.pi, RADIATOR)):
    surface(
        "trunk", 24, n,
        lambda i, j, a0=a0: ring_of(TRUNK_R, F + (TRUNK_BACK - F) * (1 - i / 24), a0 + math.pi * j / n), mat,
        lambda i, j: (j / n, i / 24),
    )  # fmt: skip
turned("trunk", [(TRUNK_BACK, TRUNK_R - 0.05), (TRUNK_BACK - 0.03, TRUNK_R - 0.02), (TRUNK_BACK - 0.02, TRUNK_R + 0.012), (TRUNK_BACK + 0.03, TRUNK_R + 0.006)], SCUFFED, tile=(6, 0.2))  # fmt: skip
turned("trunk", [(F, TRUNK_R - 0.05), (TRUNK_BACK, TRUNK_R - 0.05)], SILVER, tile=(8, 3))
turned("trunk", [(-3.70, TRUNK_R - 0.05), (-3.66, 0.0005)], SILVER, tile=(6, 3))
for x in (-4.5, -5.4, -6.3):
    turned("trunk", [(x, 1.70), (x - 0.03, 1.70), (x - 0.03, 1.78)], METAL)
    turned("trunk", [(x, 1.78), (x, 1.70)], METAL)
for a in (0.0, math.pi):  # the join between the two halves
    turn = Matrix.Rotation(a, 4, "X")
    box(
        "trunk",
        turn @ Vector(((F + TRUNK_BACK) / 2, TRUNK_R, 0)),
        (F - TRUNK_BACK, 0.03, 0.05),
        SCUFFED,
        turn,
    )


def fin(angle, faces, root=2.25, tip=0.92, high=0.76, thick=0.085):
    turn = Matrix.Rotation(angle, 4, "X")
    aft = TRUNK_BACK + 0.12
    r0, r1 = TRUNK_R - 0.03, TRUNK_R + high
    n = 10

    def section(i, j, side):
        t = i / n
        lead = aft + root + (tip - root) * t
        x = lead + (aft + 0.06 * t - lead) * j / 12
        u = j / 12
        fat = thick * (1 - 0.55 * t) * min(1.0, 5 * u, 6 * (1 - u) + 0.12)
        flare = 0.07 * (1 - smooth(0, 0.16, t))  # it spreads where it meets the trunk
        return turn @ Vector((x, r0 + (r1 - r0) * t, side * (fat / 2 + flare)))

    for side, mat in zip((1, -1), faces, strict=True):
        order = (lambda j: j) if side < 0 else (lambda j: 12 - j)
        surface("trunk", n, 12, lambda i, j, s=side, o=order: section(i, o(j), s), mat, lambda i, j, o=order: (0.5 + o(j) / 28, i / 26))  # fmt: skip
    pipe(
        "trunk",
        [section(i, 0, 0) for i in range(n + 1)] + [section(n, j, 0) for j in range(1, 13)],
        0.014,
        SCUFFED,
        8,
    )


for angle, faces in ((90, (SOLAR, SOLAR)), (0, (SOLAR, WHITE)), (180, (WHITE, SOLAR)), (270, (WHITE, WHITE))):  # fmt: skip
    fin(math.radians(angle), faces)
claw = Matrix.Rotation(math.radians(300), 4, "X")  # where the trunk's wires and pipes cross over
box("body", claw @ Vector((-3.42, 2.03, 0)), (0.62, 0.17, 0.42), WHITE, claw, 0.04)

# Put it together

root = empty("crew_dragon", (0, 0, 0))
made = {name: joined(name) for name in groups}
for part in made.values():
    part.parent = root
made["nose_cone"].location = HINGE
made["nose_cone"].rotation_euler = (0, math.radians(-115), 0)
for k, (at, to) in enumerate(STRUTS):
    way = Vector(to) - Vector(at)
    s = made[f"strut_{k}"]
    s.location, s.rotation_mode = at, "QUATERNION"
    s.rotation_quaternion = Vector((1, 0, 0)).rotation_difference(way.normalized())
    s.scale = (way.length, 1, 1)
result = {
    "triangles": sum(len(p.vertices) - 2 for o in made.values() for p in o.data.polygons),
    "struts": [[[round(v, 4) for v in p] for p in s] for s in STRUTS],
}
