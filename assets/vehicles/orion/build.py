# ruff: noqa: F821, B023, E501 (shapes.py and docking_port.py run first in the same session; shapes are used at once)
"""Builds NASA's Orion in Blender with its European service module, rigged and textured. See README.md.

Metres; x out through the docking port, z towards the zenith once docked, y to the left. The docking
plane is x = 0. Run shapes.py and docking_port.py first. Moving parts are their own objects, each with
its origin at its joint:
  ring and strut_0..5 are the docking port's, and docking_port.py describes them;
  wing_0..3 lie along their own y from the joint, their cells towards -x, and roll about that y.
"""

import math

CONE = material("cone", base="cone_base", normal="cone_normal", orm="cone_orm")
SHROUD = material("shroud", base="shroud_base", normal="shroud_normal", orm="shroud_orm")
SERVICE = material("service", base="service_base", normal="service_normal", orm="service_orm")
SOLAR = material("solar", base="solar", rough=0.22)
BACK = material("wing_back", base="wing_back", rough=0.7)
WHITE = material("white_paint", (0.80, 0.80, 0.78), 0.5)
QUILT = material("quilt", (0.78, 0.78, 0.76), 0.6, normal="foil_normal")
SILVER = material("foil_silver", (0.62, 0.62, 0.64), 0.3, 1, normal="foil_normal", both=True)
METAL = material("metal", base="metal_base", orm="metal_orm", metal=1)
GOLD = material("anodised", (0.62, 0.52, 0.34), 0.4, 0.8)
COPPER = material("copper", (0.62, 0.24, 0.12), 0.35, 0.7)
SEAM = material("seam", (0.10, 0.045, 0.022), 0.7)
DARK = material("dark_metal", (0.05, 0.05, 0.055), 0.45, 0.6, both=True)
BLACK = material("black", (0.008, 0.008, 0.009), 0.6, both=True)
GLASS = material("lens", (0.01, 0.02, 0.03), 0.05)
BELL = material("engine", (0.07, 0.07, 0.085), 0.35, 0.85, both=True)

# As in textures.py: the front and back of each hull, and its radius there.
CONE_X, CONE_R = (-0.38, -2.80), (0.98, 2.50)
SHROUD_X, SHROUD_R = (-2.90, -4.12), 2.55
SERVICE_X, SERVICE_R = (-4.30, -7.55), 2.05
CENTRE = -4.784  # where the scenario puts the centre of mass


def hull(x, r, mat, rows, seg=144):
    """A straight band whose texture is the whole hull unrolled."""
    surface(
        "body", rows, seg,
        lambda i, j: ring_of(r[1] + (r[0] - r[1]) * i / rows, x[1] + (x[0] - x[1]) * i / rows, 2 * math.pi * j / seg),
        mat, lambda i, j: (j / seg, i / rows),
    )  # fmt: skip


def spun(angle):
    return Matrix.Rotation(angle, 4, "X")


# The crew module
hull(CONE_X, CONE_R, CONE, 24)
turned("body", [(-0.38, 0.98), (-0.33, 0.95), (-0.30, 0.90), (-0.29, 0.86)], CONE, tile=(1, 0.04))
turned("body", [(-0.29, 0.86), (-0.27, 0.80), (-0.24, 0.79)], SILVER)
docking_port()
for k in range(4):  # blisters round the rim
    turn = spun(math.radians(20 + 90 * k))
    n = 18
    pod = [
        (0.10 * math.sin(math.pi * t / n), -0.30 * math.cos(math.pi * t / n)) for t in range(n + 1)
    ]
    lean = Matrix.Rotation(math.atan2(CONE_R[1] - CONE_R[0], CONE_X[1] - CONE_X[0]), 4, "Z")
    add("body", lathe(pod, 20), DARK, turn @ Matrix.Translation((-0.62, 1.12, 0)) @ lean @ TO_X)
for k in range(2):  # the finders that measure the way to the port, beside it
    turn = spun(math.radians(75 + 180 * k))
    box("body", turn @ Vector((-0.24, 0.90, 0)), (0.12, 0.10, 0.16), GOLD, turn)
    box("body", turn @ Vector((-0.175, 0.90, 0)), (0.012, 0.07, 0.11), GLASS, turn)

# The ring that joins it to the service module
turned("body", [(-2.90, 2.53), (-2.80, 2.50)], SEAM, seg=144)
turned("body", [(-2.92, 2.55), (-2.90, 2.53)], WHITE, seg=144)
hull(SHROUD_X, (SHROUD_R, SHROUD_R), SHROUD, 6)
turned("body", [(-4.19, 2.55), (-4.18, 2.58), (-4.13, 2.58), (-4.12, 2.55)], BLACK, seg=144)
turned("body", [(-4.34, 2.05), (-4.32, 2.10), (-4.19, 2.55)], WHITE, seg=144)
for k in range(72):
    turn = spun(2 * math.pi * (k + 0.5) / 72)
    box("body", turn @ Vector((-4.155, 2.583, 0)), (0.02, 0.01, 0.03), METAL, turn, 0.002)
claw = spun(math.radians(262))  # wires and pipes cross here, and are cut before the way home
box("body", claw @ Vector((-3.35, 2.68, 0)), (1.25, 0.30, 0.62), WHITE, claw, 0.05)
box("body", claw @ Vector((-2.62, 2.58, 0)), (0.34, 0.24, 0.60), COPPER, claw, 0.03)
box("body", claw @ Vector((-2.62, 2.61, 0)), (0.36, 0.25, 0.54), WHITE, claw, 0.03)

# The service module
hull(SERVICE_X, (SERVICE_R, SERVICE_R), SERVICE, 8)
turned("body", [(-7.60, 1.95), (-7.58, 2.04), (SERVICE_X[1], SERVICE_R)], METAL, seg=96)
turned("body", [(-7.52, 0.0005), (-7.52, 1.2), (-7.60, 1.95)], QUILT, tile=(5, 2))
for k in range(6):  # covers over the joints between its panels, and small things on them
    turn = spun(math.radians(30 + 60 * k))
    box("body", turn @ Vector((-5.9, 2.06, 0)), (3.1, 0.05, 0.12), WHITE, turn, 0.01)
    box("body", turn @ Vector((-4.42, 2.10, 0)), (0.24, 0.14, 0.24), WHITE, turn, 0.02)
for a, x in (
    (12, -4.9),
    (48, -5.3),
    (76, -4.9),
    (108, -5.4),
    (165, -5.1),
    (195, -5.4),
    (230, -4.9),
    (285, -5.2),
    (318, -4.95),
    (345, -5.5),
):
    turn = spun(math.radians(a))
    box("body", turn @ Vector((x, 2.09, 0)), (0.16, 0.10, 0.16), WHITE, turn, 0.01)
    tube("body", turn @ Vector((x, 2.12, 0)), turn @ Vector((x, 2.27, 0)), 0.018, GOLD, 10)
    tube("body", turn @ Vector((x, 2.24, -0.05)), turn @ Vector((x, 2.24, 0.05)), 0.012, METAL, 8)
for a in (0, 180):  # cameras on the lip
    turn = spun(math.radians(a + 8))
    box("body", turn @ Vector((-4.26, 2.45, 0)), (0.18, 0.16, 0.2), DARK, turn)
    box("body", turn @ Vector((-4.26, 2.535, 0)), (0.10, 0.012, 0.1), GLASS, turn)


def bell(at, way, throat, mouth, long, group="body", seg=28):
    at, way = Vector(at), Vector(way).normalized()
    m = [(throat + (mouth - throat) * (t / 8) ** 0.62, long * t / 8 - long) for t in range(9)]
    add(group, lathe(m, seg), BELL, along(at, at + way))
    add(
        group,
        lathe([(throat, -long + 0.01), (0.0, -long + 0.012)], seg),
        BLACK,
        along(at, at + way),
    )
    tube(group, at - way * (long + throat), at - way * long, throat * 1.6, METAL, 16, r2=throat)


# Six pods of four thrusters. Their mouths are where the scenario has them, two of each four at work.
CANT, OUTWARD = math.radians(35), math.radians(20)
for k in range(6):
    s = 1 if k % 2 else -1  # canted forward, or aft
    x = CENTRE + (0.2 if s > 0 else -2.6)
    turn = spun(math.radians(60 * k))
    box("body", turn @ Vector((x - 0.10 * s, 2.13, 0)), (0.52, 0.24, 0.46), SILVER, turn, 0.05)
    box("body", turn @ Vector((x - 0.10 * s, 2.24, 0)), (0.44, 0.03, 0.10), GOLD, turn, 0.01)
    for side in (-1, 1):
        way = Vector(
            (
                s * math.sin(CANT),
                math.cos(CANT) * math.sin(OUTWARD),
                side * math.cos(CANT) * math.cos(OUTWARD),
            )
        )
        for back in (0.0, 0.26):
            at = Vector((x - s * back, 2.35, side * 0.20)) + way * 0.10
            bell(turn @ at, turn @ way, 0.022, 0.085, 0.22)

# The main engine, and eight that stand in for it
bell((-8.25, 0, 0), (-1, 0, 0), 0.15, 0.58, 0.95, seg=56)
turned("body", [(-7.62, 0.30), (-7.50, 0.62)], DARK)
for k in range(4):
    for side in (-1, 1):
        turn = spun(math.radians(45 + 90 * k) + side * 0.26)
        bell(turn @ Vector((-7.98, 1.32, 0)), (-1, 0, 0), 0.04, 0.155, 0.40)
        tube(
            "body",
            turn @ Vector((-7.60, 1.32, 0)),
            turn @ Vector((-7.50, 1.32, 0)),
            0.17,
            METAL,
            20,
        )
for k in range(8):
    turn = spun(math.radians(45 * k))
    box(
        "body",
        turn @ Vector((-7.57, 0.88, 0)),
        (0.12, 0.26, 0.24),
        rnd.choice([SILVER, WHITE, DARK]),
        turn,
        0.02,
    )
    pipe(
        "body",
        [
            turn @ Vector(p)
            for p in arc((-7.55, 0.55, 0.05), (-7.58, 1.25, 0.12), (-0.08, 0, 0), 10)
        ],
        0.014,
        METAL,
        6,
    )

# The wings: three panels each, 7 m from the first hinge to a tip 9.45 m out
JOINT = (-6.60, 2.12)
WINGS = [math.radians(45 + 90 * k) for k in range(4)]
PANEL, GAP = 2.0, 0.05
START = 9.45 - 3 * PANEL - 2 * GAP - JOINT[1]
for k in range(4):
    g = f"wing_{k}"
    tube(g, (0, -0.10, 0), (0, 0.16, 0), 0.10, METAL, 20)
    box(g, (0, 0.22, 0), (0.16, 0.16, 0.22), WHITE)
    for side in (-1, 1):  # the yoke
        tube(g, (0, 0.24, side * 0.06), (0, START, side * 0.72), 0.028, WHITE, 12)
        box(g, (0, START, side * 0.72), (0.07, 0.07, 0.12), METAL)
    tube(g, (0, START - 0.02, -0.98), (0, START - 0.02, 0.98), 0.022, METAL, 10)
    for i in range(3):
        a, b = START + i * (PANEL + GAP), START + i * (PANEL + GAP) + PANEL
        box(g, (0, (a + b) / 2, 0), (0.030, PANEL, PANEL), BACK, None, 0.004)
        w = PANEL / 2 - 0.012
        c, d = a + 0.012, b - 0.012
        sheet(g, [(-0.0165, c, -w), (-0.0165, c, w), (-0.0165, d, w), (-0.0165, d, -w)], SOLAR)
        for side in (-1, 1):
            tube(g, (0.02, a, side * 0.6), (0.02, b, side * 0.6), 0.012, METAL, 8)
            if i:
                box(g, (0.0, a - GAP / 2, side * 0.6), (0.05, 0.09, 0.08), GOLD, None, 0.004)

soft_ring()

root = empty("orion", (0, 0, 0))
made = {name: joined(name) for name in groups}
for part in made.values():
    part.parent = root
for k, a in enumerate(WINGS):
    made[f"wing_{k}"].location = ring_of(JOINT[1], JOINT[0], a)
    made[f"wing_{k}"].rotation_euler = (a, 0, 0)
place_struts(made)
result = {"triangles": sum(len(p.vertices) - 2 for o in made.values() for p in o.data.polygons)}
