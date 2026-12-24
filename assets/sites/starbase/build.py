# ruff: noqa: F821, E501 (shapes.py runs first in the same session; shapes are used at once)
"""Builds the launch tower that caught Starship, and what stands round it, in Blender. See README.md.

Metres: the origin is on the ground under the middle of the tower, x the way its arms point, z up.
  tower is everything that does not move, but for the arms;
  arms are the two arms, their truck and what lifts them, closed as for a catch;
  rail_0 (+y) and rail_1 (-y) are the pads the pins come down on. Their tops are at z = 129.
  mount is the launch mount below the arms.
"""

import math

FRAME = material("tower_steel", (0.055, 0.058, 0.065), 0.55, 0.3)
CLAD = material("cladding", (0.30, 0.31, 0.32), 0.7)
DARK = material("dark_panels", (0.07, 0.075, 0.085), 0.6, 0.2)
CONCRETE = material("concrete", (0.38, 0.37, 0.35), 0.9)
PAD = material("rail_pads", (0.62, 0.55, 0.42), 0.8)
ARM = material("arm_steel", (0.04, 0.043, 0.05), 0.45, 0.4)
PALE = material("pale_steel", (0.55, 0.56, 0.57), 0.5, 0.3)

HALF, TOP, LEVELS = 5.2, 143.0, 12
RAIL_TOP, INNER, WIDE, LONG, CATCH = 129.0, 4.65, 1.0, 16.0, 24.0

# The tower: four legs, a deck and a cross of braces on each side at every level.
step = TOP / LEVELS
corners = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
for sx, sy in corners:
    box("tower", (sx * HALF, sy * HALF, TOP / 2), (1.1, 1.1, TOP), FRAME, bevel=0.05)
for k in range(1, LEVELS + 1):
    z = k * step
    for i, (sx, sy) in enumerate(corners):
        tx, ty = corners[(i + 1) % 4]
        a, b = (sx * HALF, sy * HALF), (tx * HALF, ty * HALF)
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        long = abs(a[0] - b[0]) + abs(a[1] - b[1])
        size = (long, 0.6, 0.7) if a[1] == b[1] else (0.6, long, 0.7)
        box("tower", (*middle, z - 0.35), size, FRAME, bevel=0.03)
        if z > 45 and k < LEVELS:  # it is clad below, and has a machine house on top
            tube("tower", (*a, z), (*middle, z + step - 0.7), 0.24, FRAME, 10)
            tube("tower", (*b, z), (*middle, z + step - 0.7), 0.24, FRAME, 10)
    box("tower", (0, 0, z - 0.75), (2 * HALF, 2 * HALF, 0.12), DARK)
clad = 4 * step
for side in range(4):
    turn = Matrix.Rotation(side * math.pi / 2, 4, "Z")
    for k in range(4):
        box(
            "tower",
            turn @ Vector((HALF + 0.1, 0, (k + 0.5) * step - 0.35)),
            (0.5, 2 * HALF - 1.0, step - 0.8),
            CLAD,
            turn,
            0.05,
        )
    box(
        "tower",
        turn @ Vector((HALF + 0.15, 0, TOP - step / 2 - 0.3)),
        (0.4, 2 * HALF + 0.6, step * 0.62),
        DARK,
        turn,
        0.05,
    )
box("tower", (0, 0, TOP + 0.1), (13, 13, 0.4), FRAME)
for sx, sy in corners:  # a handrail and the pulleys over the arms
    box("tower", (sx * 6.3, 0, TOP + 1.2), (0.1, 12.6, 0.1), PALE, bevel=0)
    box("tower", (0, sy * 6.3, TOP + 1.2), (12.6, 0.1, 0.1), PALE, bevel=0)
    box("tower", (sx * 6.3, sy * 6.3, TOP + 0.7), (0.12, 0.12, 1.1), PALE, bevel=0)
lean = Matrix.Rotation(-math.pi / 4, 4, "Z")  # a boom out over the arms
box("tower", lean @ Vector((7.0, 0, TOP - 2.6)), (11.5, 4.0, 5.2), DARK, lean, 0.05)
tube("tower", (-3, -3, TOP), (-3, -3, TOP + 9), 0.09, PALE, 8)
for k in range(10):  # stairs up one side
    z = clad + k * step * 0.8
    if z + step * 0.8 < TOP:
        y = 3.6 if k % 2 else -3.6
        tube("tower", (-HALF - 0.9, -y, z), (-HALF - 0.9, y, z + step * 0.8), 0.3, PALE, 4)
# The arm that fills a ship, swung away behind the tower.
for z in (84.0, 88.0):
    tube("tower", (-HALF, 3.0, z), (-HALF - 15, 6.0, z), 0.35, FRAME, 10)
    tube("tower", (-HALF, -3.0, z), (-HALF - 15, 6.0, z), 0.35, FRAME, 10)
for k in range(6):
    f = k / 5
    tube(
        "tower",
        (-HALF - 15 * f, 3 + 3 * f, 84),
        (-HALF - 15 * min(1, f + 0.2), 3 + 3 * min(1, f + 0.2), 88),
        0.18,
        FRAME,
        8,
    )

# The truck that rides the tower, and an arm each side of the ship.
low = RAIL_TOP - 3.6
for z in (RAIL_TOP - 1.0, low - 3.0):
    for y in (-1, 1):
        box("truck", (0, y * (HALF + 1.5), z), (2 * HALF + 4, 0.9, 1.2), ARM)
    for x in (-1, 1):
        box("truck", (x * (HALF + 1.5), 0, z), (0.9, 2 * HALF + 3.9, 1.2), ARM)
for sx, sy in corners:
    tube(
        "truck",
        (sx * (HALF + 1.5), sy * (HALF + 1.5), low - 3),
        (sx * (HALF + 1.5), sy * (HALF + 1.5), RAIL_TOP - 1),
        0.4,
        ARM,
        10,
    )
# The arms leave from a corner of the tower, as its outline on the map shows.
TURN = math.radians(30.3)
for part in groups["tower"] + groups["truck"]:
    part.transform(Matrix.Rotation(TURN, 4, "Z"))
groups["arms"] = groups.pop("truck")
END = CATCH + LONG / 2 + 2.5
for s in (-1, 1):
    hinge = Vector((6.4 + 0.5 * s, s * (HALF + 1.7), 0))
    for z in (RAIL_TOP - 1.0, low - 3.0):
        tube("arms", hinge + Vector((0, 0, z)), (3.2 + 1.5 * s, s * 5.2, z), 0.7, ARM, 12)
    tube(
        "arms",
        hinge + Vector((0, 0, low - 3.6)),
        hinge + Vector((0, 0, RAIL_TOP - 0.4)),
        0.65,
        ARM,
        20,
    )
    # A truss of three long tubes: one just under the rail, one outboard, one below.
    near, far, deep = INNER + WIDE / 2, INNER + 4.4, INNER + 2.6
    ends = [
        ((near, RAIL_TOP - 1.35), 0.45),
        ((far, RAIL_TOP - 1.6), 0.4),
        ((deep, low - 1.6), 0.42),
    ]
    nodes = []
    for (y, z), r in ends:
        a, b = Vector((hinge.x, s * max(y, HALF + 0.6), z)), Vector((END, s * y, z))
        if y == deep:
            b = Vector((END - 4, s * y, RAIL_TOP - 3.2))
        tube("arms", a, b, r, ARM, 14)
        nodes.append((a, b))
    n = 7
    for k in range(n + 1):
        p = [a.lerp(b, k / n) for a, b in nodes]
        for i in range(3):
            tube("arms", p[i], p[(i + 1) % 3], 0.2, ARM, 8)
        if k < n:
            q = [a.lerp(b, (k + 1) / n) for a, b in nodes]
            for i in range(3):
                tube("arms", p[i], q[(i + 1) % 3], 0.17, ARM, 8)
    box(
        "arms",
        ((hinge.x + END) / 2 + 1, s * (far - 1.2), RAIL_TOP - 1.05),
        (END - hinge.x - 2, 1.4, 0.08),
        DARK,
    )
    box("arms", (CATCH, s * (INNER + WIDE / 2), RAIL_TOP - 1.25), (LONG + 2, 1.3, 0.3), ARM)
    # The rail, on its springs: a bed with ribbed pads on top.
    g = "rail_0" if s > 0 else "rail_1"
    box(g, (CATCH, s * (INNER + WIDE / 2), RAIL_TOP - 0.32), (LONG, WIDE, 0.36), ARM, bevel=0.02)
    for k in range(32):
        box(
            g,
            (CATCH - LONG / 2 + LONG * (k + 0.5) / 32, s * (INNER + WIDE / 2), RAIL_TOP - 0.07),
            (LONG / 32 - 0.04, WIDE - 0.02, 0.14),
            PAD,
            bevel=0.02,
        )
    for k in range(6):  # what it slides down on
        x = CATCH + LONG * (k / 5 - 0.5) * 0.92
        box(g, (x, s * (INNER + WIDE / 2), RAIL_TOP - 0.95), (0.5, 0.7, 0.95), FRAME, bevel=0.02)
for y in (-2.2, 2.2):  # the ropes it hangs from
    tube("arms", (10.2, y * 0.6 - 2.4, RAIL_TOP - 1), (10.2, y * 0.6 - 2.4, TOP - 5), 0.06, DARK, 6)

# The launch mount under the arms. Only its place and rough size are judged from pictures.
ring = [(6.2, 6.5), (6.2, 9.0), (4.9, 9.0), (4.9, 6.5)]
add("mount", lathe(ring, 48), PALE, Matrix.Translation((CATCH, 0, 0)))
slab(
    "mount",
    [(CATCH - 14, -14), (CATCH + 14, -14), (CATCH + 14, 14), (CATCH - 14, 14)],
    0.0,
    6.5,
    CONCRETE,
    CONCRETE,
    [circle(CATCH, 0, 5.2)],
)
box("mount", (0, 0, 0.6), (19, 19, 1.2), CONCRETE)

root = empty("starbase", (0, 0, 0))
made = {name: joined(name) for name in groups}
for part in made.values():
    part.parent = root
result = {
    "triangles": {k: sum(len(p.vertices) - 2 for p in o.data.polygons) for k, o in made.items()}
}
