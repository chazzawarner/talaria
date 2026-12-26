# ruff: noqa: F821, B023, E501 (shapes.py runs first in the same session; shapes are used at once)
"""Builds Perseverance and its descent stage in Blender, with the legs down. See README.md.

Metres; x to the front, y to the left, z up. Moving parts have their joint at their origin:
  stage     about the descent stage's centre of mass, where the bridles meet;
  bridle    one metre of it along x, for the app to stretch between its ends;
  body      about the point the simulation records for the rover, 0.85 m over the ground;
  rocker_*  and on it front_* and rear_*, all on the same pivot, and on rear_* the bogie_*. Each
            turns about y. The model is made with them down, which is `stowed_deg` from stowed;
  wheel_*   six copies of one wheel.
"""

import math

FOIL = material("silver_foil", base="silver_base", normal="silver_normal", orm="silver_orm")
METAL = material("metal", base="metal_base", orm="metal_orm", metal=1)
FRAME = material("aluminium", (0.62, 0.62, 0.60), 0.42, 0.7)
WHITE = material("white_plate", base="panel_base", normal="panel_normal", rough=0.55)
PAINT = material("white_paint", (0.80, 0.79, 0.76), 0.55)
RIM = material("rim", base="rim_base", rough=0.42, metal=0.5)
SPOKE = material("titanium", (0.50, 0.49, 0.47), 0.32, 0.9)
TUBE = material("dark_tube", (0.045, 0.047, 0.052), 0.42, 0.3)
BLACK = material("black", (0.010, 0.010, 0.011), 0.6)
GLASS = material("lens", (0.01, 0.02, 0.03), 0.05)
GOLD = material("harness", (0.52, 0.33, 0.09), 0.38, 0.7)
CORD = material("cord", (0.62, 0.58, 0.48), 0.8)
RADOME = material("antenna", (0.075, 0.08, 0.09), 0.7)

# As in scenarios/perseverance.yaml.
ENGINES = [
    ((fore * x, side * 1.40, -0.60), (0, side * math.sin(cant), -math.cos(cant)))
    for fore in (1, -1)
    for side in (1, -1)
    for x, cant in ((1.06, math.radians(22.5)), (0.82, math.radians(5)))
]
HIGH, EYES = 0.85, [(0.6, 0.0, 1.1), (-0.3, 0.52, 1.1), (-0.3, -0.52, 1.1)]
PIVOT, BOGIE = (0.10, 0.85), (-0.55, 0.55)
AHEAD, OUT, R, WIDE = (1.165, 0.0, -1.095), 1.0625, 0.2625, 0.33
ARM_Y = 0.80  # the arms run inside the wheels


def ball(group, at, r, mat, squash=1.0, seg=28, rings=14, tile=(3, 1.5)):
    profile = [
        (r * math.sin(math.pi * i / rings), -r * squash * math.cos(math.pi * i / rings))
        for i in range(rings + 1)
    ]
    add(group, lathe(profile, seg, tile), mat, Matrix.Translation(at))


def beam(group, a, b, wide, high, mat, up=(0, 0, 1)):
    """A flat bar on edge from a to b."""
    a, b = Vector(a), Vector(b)
    x = (b - a).normalized()
    y = Vector(up).cross(x).normalized()
    turn = Matrix((x, y, x.cross(y))).transposed().to_4x4()
    box(group, (a + b) / 2, ((b - a).length, wide, high), mat, turn, 0.004)


def disc(group, at, way, r, mat, thick=0.02, rim=None):
    at, way = Vector(at), Vector(way).normalized()
    tube(group, at - way * thick, at, r, mat, 32)
    if rim:
        tube(group, at - way * thick * 1.2, at - way * 0.004, r * 1.07, rim, 32)


# ---- The descent stage

TOP, LOW = 0.62, -0.48


def corner(k, r, z):
    a = math.radians(60 * k + 30)
    return Vector((r * math.cos(a), r * math.sin(a), z))


for k in range(6):  # the open hexagon on top, the one below, and what stands between them
    beam("stage", corner(k, 0.80, TOP), corner(k + 1, 0.80, TOP), 0.075, 0.10, FRAME)
    beam("stage", corner(k, 0.80, LOW), corner(k + 1, 0.80, LOW), 0.05, 0.07, FRAME)
    tube("stage", corner(k, 0.80, TOP), corner(k, 0.80, LOW), 0.026, FRAME, 12)
    tube("stage", corner(k, 0.80, TOP), corner(k + 1, 0.80, LOW), 0.020, FRAME, 10)
    box("stage", corner(k, 0.80, TOP), (0.13, 0.13, 0.12), FRAME, None, 0.01)
    for t in (0.25, 0.5, 0.75):  # holes that lighten the beam, as dark plates
        at = corner(k, 0.80, TOP + 0.051).lerp(corner(k + 1, 0.80, TOP + 0.051), t)
        disc("stage", at, (0, 0, 1), 0.018, BLACK, 0.003)

for k in range(3):  # fuel in three round tanks, wrapped
    a = math.radians(120 * k + 60)
    at = Vector((0.52 * math.cos(a), 0.52 * math.sin(a), 0.10))
    ball("stage", at, 0.36, FOIL, 1.05)
    turned_at = Matrix.Translation(at)
    add(
        "stage",
        lathe([(0.365, -0.03), (0.38, -0.02), (0.38, 0.02), (0.365, 0.03)], 32),
        METAL,
        turned_at,
    )
for a in (0, 180):  # and the gas that drives it out in two smaller ones
    r = math.radians(a)
    ball("stage", (0.70 * math.cos(r), 0.70 * math.sin(r), 0.30), 0.21, GOLD, 1.0, 24, 12)
for k in range(6):  # blankets over what is inside
    a, b = corner(k, 0.76, 0.18), corner(k + 1, 0.76, 0.18)
    c, d = corner(k + 1, 0.62, -0.50), corner(k, 0.62, -0.50)
    sheet("stage", (d, c, b, a), FOIL, n=(16, 14), bump=0.03, tile=0.9)
# The drum that pays the bridles out, and the plate the rover hung from
tube("stage", (0, 0, -0.42), (0, 0, -0.02), 0.17, METAL, 32, 0.10)
for x, y, _ in EYES:
    tube("stage", (x * 0.8, y * 0.8, LOW), (x, y, -0.76), 0.030, FRAME, 12)
    tube("stage", (x, y, -0.80), (x, y, -0.73), 0.050, METAL, 20)

for fore in (1, -1):
    for side in (1, -1):
        # A corner: two flat beams from the hexagon and struts from below hold a bracket
        hub = Vector((fore * 0.94, side * 1.22, 0.16))
        near, far = Vector((fore * 0.693, side * 0.40, TOP)), Vector((0.0, side * 0.80, TOP))
        for root, end in (
            (near, hub + Vector((fore * 0.13, 0, 0))),
            (far, hub - Vector((fore * 0.13, 0, 0))),
        ):
            beam("stage", root, end, 0.03, 0.17, FRAME)
            beam(
                "stage",
                root + Vector((0, 0, 0.075)),
                end + Vector((0, 0, 0.075)),
                0.07,
                0.012,
                FRAME,
            )
        for root in ((fore * 0.693, side * 0.40, LOW), (0.0, side * 0.80, LOW)):
            tube("stage", root, hub - Vector((0, 0, 0.06)), 0.024, FRAME, 12)
        box("stage", hub, (0.40, 0.10, 0.20), FRAME, None, 0.012)
        # Small thrusters on their stand, behind a dark shield
        stand = hub + Vector((-fore * 0.04, side * 0.02, 0.10))
        way = Vector((fore * 0.35, side * 0.5, 1)).normalized()
        for s in (-1, 1):
            tube(
                "stage",
                stand + Vector((s * 0.07, 0, 0)),
                stand + way * 0.20 + Vector((s * 0.03, 0, 0)),
                0.014,
                GOLD,
                8,
            )
        disc("stage", stand + way * 0.225, way, 0.125, BLACK, 0.022, METAL)
        for s in (-1, 1):
            m = [(0.012 + 0.018 * (t / 5) ** 0.6, 0.05 * t / 5) for t in range(6)]
            at = stand + way * 0.225 + Vector((s * 0.045, 0, 0))
            add("stage", lathe(m, 16), METAL, along(at, at + way))
        pipe(
            "stage",
            arc(hub + Vector((0.12, 0, 0.08)), (fore * 0.60, side * 0.50, 0.24), (0, 0, 0.05)),
            0.014,
            GOLD,
            6,
        )
        pipe(
            "stage",
            arc(
                hub + Vector((-0.10, 0, -0.10)),
                (fore * 0.50, side * 0.62, -0.30),
                (0, side * 0.05, -0.12),
            ),
            0.022,
            FOIL,
            8,
        )

for at, way in ENGINES:  # their mouths are where the simulation pushes
    at, way = Vector(at), Vector(way).normalized()
    m = [(0.040 + 0.115 * (t / 14) ** 0.62, 0.36 * t / 14 - 0.36) for t in range(15)]
    add("stage", lathe(m, 32, (4, 1)), METAL, along(at, at + way))
    inner = [(r * 0.95, z - 0.002) for r, z in m][::-1]
    add("stage", lathe(inner, 32), BLACK, along(at, at + way))
    tube("stage", at - way * 0.60, at - way * 0.35, 0.095, METAL, 32, 0.105)
    tube("stage", at - way * 0.36, at - way * 0.33, 0.112, FRAME, 32)
    tube("stage", at - way * 0.70, at - way * 0.59, 0.055, GOLD, 16)
    box(
        "stage",
        at - way * 0.70 + Vector((0, math.copysign(0.05, at.y), 0.02)),
        (0.09, 0.09, 0.08),
        GOLD,
        None,
        0.01,
    )
    tube(
        "stage", at - way * 0.58, Vector((at.x, math.copysign(1.22, at.y), 0.10)), 0.034, FRAME, 12
    )

# The landing radar on its arms ahead: a blanket and six flat antennas
nose = Vector((1.62, 0.0, -0.36))
for side in (1, -1):
    tube(
        "stage",
        (0.693, side * 0.40, TOP - 0.08),
        nose + Vector((-0.10, side * 0.22, 0.12)),
        0.026,
        TUBE,
        12,
    )
    tube(
        "stage",
        (0.693, side * 0.40, LOW),
        nose + Vector((-0.12, side * 0.22, 0.0)),
        0.026,
        TUBE,
        12,
    )
bag = [
    (0.10, -0.52),
    (0.22, -0.50),
    (0.27, -0.30),
    (0.25, 0.0),
    (0.27, 0.30),
    (0.22, 0.50),
    (0.10, 0.52),
]
bag = [(0.0, -0.53), *bag, (0.0, 0.53)]
m = lathe(bag, 28, (3, 3))
for v in m.vertices:
    a, h = math.atan2(v.co.y, v.co.x), v.co.z
    v.co *= 1 + 0.035 * math.sin(7 * a + 9 * h) + 0.03 * math.sin(4 * a - 17 * h)
add("stage", m, FOIL, Matrix.Translation(nose) @ Matrix.Rotation(math.pi / 2, 4, "X"))
for y, z, way, r in (
    (0.0, -0.27, (0.12, 0, -1), 0.13),
    (0.30, -0.24, (0.10, 0.45, -1), 0.13),
    (-0.30, -0.24, (0.10, -0.45, -1), 0.13),
    (0.19, -0.13, (1, 0.35, -0.75), 0.12),
    (-0.19, -0.13, (1, -0.35, -0.75), 0.12),
    (0.0, 0.05, (1, 0, -0.25), 0.10),
):
    way = Vector(way).normalized()
    disc(
        "stage",
        nose + Vector((0.27 * max(0, way.x), y, z)) + way * 0.03,
        way,
        r,
        RADOME,
        0.05,
        METAL,
    )

# Boxes at the back and sides
box("stage", (-0.86, 0.26, 0.24), (0.20, 0.40, 0.34), GOLD, None, 0.01)
for i in range(9):
    box("stage", (-0.97, 0.10 + 0.04 * i, 0.24), (0.03, 0.008, 0.30), GOLD, None, 0)
box("stage", (-0.86, -0.24, 0.22), (0.24, 0.44, 0.38), WHITE, None, 0.02)
sheet(
    "stage",
    [(-1.03, -0.01, 0.02), (-1.03, -0.47, 0.02), (-1.03, -0.47, 0.42), (-1.03, -0.01, 0.42)][::-1],
    FOIL,
    n=(12, 10),
    bump=0.015,
    tile=1.2,
)
box("stage", (0.20, 0.86, 0.26), (0.36, 0.16, 0.24), FRAME, None, 0.01)
box("stage", (0.16, -0.88, 0.28), (0.30, 0.18, 0.26), PAINT, None, 0.01)
for k in range(6):
    pipe(
        "stage",
        [
            corner(k, 0.84, LOW + 0.10).lerp(corner(k + 1, 0.84, LOW + 0.10), t / 6)
            + Vector((0, 0, 0.03 * math.sin(9 * t + k)))
            for t in range(7)
        ],
        0.018,
        GOLD,
        6,
    )

tube("bridle", (0, 0, 0), (1, 0, 0), 0.012, CORD, 8, tile=1)

# ---- The rover's body, from here on about its own point


def over(x, y, z):
    """From heights over the ground to the body's own."""
    return Vector((x, y, z - HIGH))


box("body", over(0.02, 0, 0.90), (1.72, 1.02, 0.36), WHITE, None, 0.015, 1.1)
box("body", over(0.02, 0, 1.085), (1.80, 1.10, 0.03), PAINT, None, 0.008)
box("body", over(0.05, 0, 0.70), (1.55, 0.92, 0.06), GOLD, None, 0.006)
box("body", over(0.42, 0, 0.655), (0.62, 0.70, 0.05), BLACK, None, 0.006)  # where samples are kept
box("body", over(0.93, 0, 0.86), (0.12, 0.80, 0.26), PAINT, None, 0.01)
for y in (-0.36, -0.25, 0.25, 0.36):  # cameras that look for hazards
    tube("body", over(0.97, y, 0.78), over(1.04, y, 0.765), 0.028, BLACK, 16)
    tube("body", over(1.035, y, 0.766), over(1.044, y, 0.764), 0.020, GLASS, 16)
for side in (1, -1):
    box("body", over(-0.20, side * 0.55, 0.94), (0.86, 0.10, 0.24), WHITE, None, 0.012, 1.3)
    for i in range(7):
        pipe(
            "body",
            arc(
                over(-0.45 + 0.05 * i, side * 0.61, 1.02),
                over(-0.35 + 0.07 * i, side * 0.60, 0.80),
                (0, side * 0.02, 0),
                5,
            ),
            0.008,
            GOLD,
            5,
        )
    tube(
        "body",
        over(PIVOT[0], side * 0.50, PIVOT[1]),
        over(PIVOT[0], side * (ARM_Y - 0.06), PIVOT[1]),
        0.075,
        TUBE,
        24,
    )
for x, y, _ in EYES:  # where the bridles hold it
    tube("body", over(x, y, 1.08), over(x, y, 1.105), 0.055, METAL, 20)
beam(
    "body", over(PIVOT[0], -0.52, 1.13), over(PIVOT[0], 0.52, 1.13), 0.05, 0.05, TUBE
)  # differential
for side in (1, -1):
    tube(
        "body",
        over(PIVOT[0], side * 0.52, 1.13),
        over(PIVOT[0], side * 0.72, PIVOT[1] + 0.05),
        0.018,
        TUBE,
        10,
    )

# Its generator at the back, with fins, on a slope
rear, tail = over(-0.98, 0, 1.00), over(-1.42, 0, 1.22)
way = (tail - rear).normalized()
tube("body", rear, tail, 0.15, TUBE, 32)
for k in range(8):
    a = math.radians(45 * k + 22.5)
    side = Vector((0, 1, 0))
    out = math.cos(a) * side + math.sin(a) * way.cross(side)
    beam(
        "body",
        rear + way * 0.03 + out * 0.225,
        tail - way * 0.03 + out * 0.225,
        0.15,
        0.012,
        PAINT,
        tuple(way.cross(out)),
    )
for side in (1, -1):  # plates that catch its heat
    sheet(
        "body",
        [
            over(-0.88, side * 0.42, 0.75),
            over(-1.46, side * 0.36, 0.92),
            over(-1.46, side * 0.36, 1.36),
            over(-0.88, side * 0.42, 1.20),
        ][::side],
        WHITE,
    )
    sheet(
        "body",
        [
            over(-0.88, side * 0.415, 0.75),
            over(-1.46, side * 0.355, 0.92),
            over(-1.46, side * 0.355, 1.36),
            over(-0.88, side * 0.415, 1.20),
        ][::-side],
        WHITE,
    )

# On deck: two antennas, and the mast lying down as it does until after landing
tube("body", over(-0.66, -0.34, 1.10), over(-0.66, -0.34, 1.36), 0.085, FRAME, 28)
six = [
    (0.17 * math.cos(math.radians(60 * k)), 0.17 * math.sin(math.radians(60 * k))) for k in range(6)
]
slab("plate", six, 0, 0.03, RADOME, FRAME)
for m in groups.pop("plate"):
    m.transform(Matrix.Translation(over(-0.50, 0.32, 1.20)))
    groups["body"].append(m)
tube("body", over(-0.50, 0.32, 1.10), over(-0.50, 0.32, 1.21), 0.04, METAL, 16)
tube("body", over(0.62, -0.42, 1.10), over(0.62, -0.42, 1.24), 0.075, PAINT, 24)
tube("body", over(0.62, -0.42, 1.21), over(-0.12, -0.42, 1.21), 0.050, PAINT, 24)
box("body", over(-0.26, -0.42, 1.24), (0.24, 0.42, 0.20), PAINT, None, 0.02)
tube("body", over(-0.39, -0.30, 1.25), over(-0.375, -0.30, 1.25), 0.062, BLACK, 28)
for y in (-0.44, -0.54):
    tube("body", over(-0.39, y, 1.25), over(-0.375, y, 1.25), 0.026, GLASS, 16)
box("body", over(0.30, 0.20, 1.13), (0.34, 0.26, 0.06), FRAME, None, 0.01)
box("body", over(-0.10, 0.12, 1.12), (0.22, 0.24, 0.05), GOLD, None, 0.01)

# The arm folded across the front, with its heavy tool head on the left
tube("body", over(1.02, -0.36, 0.86), over(1.02, -0.36, 1.06), 0.075, TUBE, 24)
tube("body", over(1.06, -0.36, 1.00), over(1.16, 0.34, 1.02), 0.048, PAINT, 20)
tube("body", over(1.16, 0.34, 0.94), over(1.16, 0.34, 1.10), 0.065, TUBE, 24)
tube("body", over(1.16, 0.34, 0.95), over(1.26, -0.12, 0.92), 0.042, PAINT, 20)
tube("body", over(1.27, -0.16, 0.76), over(1.27, -0.16, 1.02), 0.115, TUBE, 28)
box("body", over(1.31, -0.02, 0.88), (0.22, 0.18, 0.24), FRAME, None, 0.015)
tube("body", over(1.27, -0.30, 0.90), over(1.27, -0.42, 0.90), 0.075, BLACK, 24)
tube("body", over(1.30, -0.18, 0.78), over(1.30, -0.18, 0.64), 0.045, METAL, 20)

# ---- Its legs: each part about its own joint, in x and z from there


def leg(part, side, points, r, mat=TUBE):
    """A tube through (x, y, z) that are over the ground, from the joint the part turns about."""
    px, pz = BOGIE if part == "bogie" else PIVOT
    name = f"{part}_{'left' if side > 0 else 'right'}"
    at = [Vector((x - px, side * (y - ARM_Y), z - pz)) for x, y, z in points]
    for a, b in zip(at, at[1:], strict=False):
        tube(name, a, b, r, mat, 20)
    for p in at[1:-1]:
        ball(name, p, r * 1.02, mat, 1, 16, 8)
    return name, at


def holder(part, side, x):
    """From an actuator over a wheel, round it and down to its hub."""
    name, at = leg(part, side, [(x, OUT, R + 0.33), (x, OUT, R + 0.52)], 0.070)
    tube(name, at[0] - Vector((0, 0, 0.012)), at[0] + Vector((0, 0, 0.012)), 0.095, METAL, 24)
    y = side * (0.865 - OUT)
    bow = [
        at[0] + Vector((0, 0, 0.01)),
        at[0] + Vector((0, y * 0.6, -0.01)),
        at[0] + Vector((0, y, -0.09)),
        at[0] + Vector((0, y, -0.33)),
    ]
    pipe(name, bow, 0.034, TUBE, 10)
    hub = at[0] + Vector((0, y, -0.33))
    tube(name, hub, hub - Vector((0, y * 0.9, 0)), 0.060, TUBE, 20)


for side in (1, -1):
    word = "left" if side > 0 else "right"
    leg(
        "rocker",
        side,
        [(PIVOT[0], ARM_Y - 0.075, PIVOT[1]), (PIVOT[0], ARM_Y + 0.075, PIVOT[1])],
        0.095,
    )
    tube(f"rocker_{word}", (0, side * 0.075, 0), (0, side * 0.085, 0), 0.060, METAL, 24)
    front, top = AHEAD[0], R + 0.48
    leg(
        "front",
        side,
        [
            (PIVOT[0], ARM_Y, PIVOT[1]),
            (front - 0.30, ARM_Y, top + 0.02),
            (front - 0.10, ARM_Y + 0.04, top),
            (front, OUT, top),
        ],
        0.052,
    )
    holder("front", side, front)
    leg("rear", side, [(PIVOT[0], ARM_Y, PIVOT[1]), (BOGIE[0], ARM_Y, BOGIE[1])], 0.050)
    leg(
        "bogie",
        side,
        [(BOGIE[0], ARM_Y - 0.07, BOGIE[1]), (BOGIE[0], ARM_Y + 0.07, BOGIE[1])],
        0.078,
    )
    leg(
        "bogie",
        side,
        [(BOGIE[0], ARM_Y, BOGIE[1]), (-0.16, ARM_Y, R + 0.20), (0.0, 0.865, R)],
        0.044,
    )
    leg("bogie", side, [(0.0, 0.84, R), (0.0, OUT, R)], 0.060)
    back = AHEAD[2]
    leg(
        "bogie",
        side,
        [(BOGIE[0], ARM_Y, BOGIE[1]), (back + 0.22, ARM_Y, R + 0.46), (back, OUT, R + 0.48)],
        0.044,
    )
    holder("bogie", side, back)

# A wheel about its hub, which turns about y: 48 treads, each bent a little, and curved spokes
TREADS, STEPS, ROWS = 48, 6, 8
bumps = (0.0, 0.0, 0.0, 0.55, 1.0, 0.55)


def rim(i, j):
    t = i / ROWS * 2 - 1
    lead = 0.045 * math.cos(math.pi / 2 * t * 1.6)
    a = 2 * math.pi * j / (TREADS * STEPS) + lead
    crown = R - 0.007 - 0.010 * abs(t) ** 3
    r = crown + 0.007 * bumps[j % STEPS]
    return (r * math.sin(a), WIDE / 2 * t, r * math.cos(a))


add("wheel", grid(ROWS, TREADS * STEPS, rim, lambda i, j: (j / 48, i / ROWS), close=True), RIM)
inside = [
    (R - 0.022, -WIDE / 2),
    (R - 0.030, -WIDE / 2 + 0.02),
    (R - 0.030, WIDE / 2 - 0.02),
    (R - 0.022, WIDE / 2),
]
LYING = Matrix.Rotation(math.pi / 2, 4, "X")
add("wheel", lathe(inside[::-1], 72), RIM, LYING)
for s in (-1, 1):
    edge = [(R - 0.022, 0), (R - 0.012, 0.004), (R - 0.016, 0)]
    add("wheel", lathe(edge, 72), RIM, Matrix.Translation((0, s * WIDE / 2, 0)) @ LYING)
tube("wheel", (0, -0.05, 0), (0, 0.09, 0), 0.062, SPOKE, 28)
tube("wheel", (0, 0.088, 0), (0, 0.10, 0), 0.040, BLACK, 24)
for k in range(8):
    a0 = 2 * math.pi * k / 8
    path = []
    for i in range(9):
        t = i / 8
        r, a = 0.055 + (R - 0.085) * t, a0 + 0.42 * math.sin(math.pi / 2 * t)
        path.append(Vector((r * math.sin(a), 0.07 - 0.07 * t**2, r * math.cos(a))))
    for a, b in zip(path, path[1:], strict=False):
        beam(
            "wheel",
            a,
            b,
            0.045,
            0.008,
            SPOKE,
            tuple(
                ((a + b) / 2 * Vector((1, 0, 1))).normalized().cross(Vector((0, 1, 0))).cross(b - a)
            ),
        )

# ---- Put together

made = {name: joined(name) for name in list(groups)}
root = empty("perseverance", (0, 0, 0))
made["stage"].location = (0, 0, 1.9 - HIGH)
made["bridle"].location = (0, 0, 1.9 - HIGH)
for name in ("stage", "bridle", "body"):
    made[name].parent = root
for side, word in ((1, "left"), (-1, "right")):
    hang = {
        "rocker": ("body", (PIVOT[0], side * ARM_Y, PIVOT[1] - HIGH)),
        "front": (f"rocker_{word}", (0, 0, 0)),
        "rear": (f"rocker_{word}", (0, 0, 0)),
        "bogie": (f"rear_{word}", (BOGIE[0] - PIVOT[0], 0, BOGIE[1] - PIVOT[1])),
    }
    for part, (onto, at) in hang.items():
        made[f"{part}_{word}"].parent, made[f"{part}_{word}"].location = made[onto], at
    y = side * (OUT - ARM_Y)
    for at, x, onto, (px, pz) in (
        ("front", AHEAD[0], "front", PIVOT),
        ("middle", AHEAD[1], "bogie", BOGIE),
        ("rear", AHEAD[2], "bogie", BOGIE),
    ):
        o = bpy.data.objects.new(f"wheel_{at}_{word}", made["wheel"].data)
        scene.collection.objects.link(o)
        o.parent, o.location = made[f"{onto}_{word}"], (x - px, y, R - pz)
        o.rotation_euler = (0, 0, 0 if side > 0 else math.pi)
bpy.data.objects.remove(made.pop("wheel"))
result = {
    "triangles": {k: sum(len(p.vertices) - 2 for p in o.data.polygons) for k, o in made.items()}
}
