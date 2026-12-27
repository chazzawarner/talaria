# ruff: noqa: F821, B023, E501 (shapes.py runs first in the same session; shapes are used at once)
"""Builds ClearSpace-1 in Blender, its arms in parts. See README.md.

Metres, from the centre of mass; x out of the deck that faces the craft it catches, and the first
capture arm stands on +y. Parts are their own objects:
  body is everything that does not move;
  capture_0..2 are the links of a capture arm and blocker_0 that of a blocker, one of each, for the
  app to place four times. Each lies along its own x from its joint at the origin, turns about its
  own z, and opens towards +y.
"""

import math

GOLD = material("foil", base="foil_base", normal="foil_normal", orm="foil_orm")
CLOTH = material("cloth", base="cloth_base", normal="cloth_normal", rough=0.55)
METAL = material("metal", base="metal_base", orm="metal_orm", metal=1)
DARK = material("dark_metal", (0.05, 0.05, 0.055), 0.45, 0.6)
BLACK = material("black", (0.008, 0.008, 0.009), 0.6)
GLASS = material("lens", (0.01, 0.02, 0.03), 0.05)
ORANGE = material("harness", (0.75, 0.22, 0.03), 0.5)
CELLS = material("body_cells", base="body_cells", rough=0.3)
WING = material("wing_cells", base="wing_cells", rough=0.25)
BACK = material("wing_back", base="panel_back", rough=0.45)
PAD = material("pad", (0.10, 0.10, 0.11), 0.8)

# As in scenarios/clearspace_1_proba_1.yaml: what touches is drawn where it touches.
DECK, PADS, PAD_R = 0.46, 0.20, 0.04
ROOT_X, ROOT_Y = 0.56, 0.68
CAPTURE = [(0.65, 0.20), (0.58, 0.20), (0.25, 0.16)]
BLOCKER = [(0.60, 0.16)]
THICK = 0.08
JETS = [  # places, and the way each exhaust leaves
    ((0.300, 0.850, 0.000), (0.760, 0.228, -0.608)), ((-0.450, 0.850, 0.000), (-0.760, 0.228, 0.608)),
    ((0.300, 0.425, 0.736), (0.760, -0.413, 0.502)), ((-0.450, 0.425, 0.736), (-0.760, 0.641, -0.107)),
    ((0.300, -0.425, 0.736), (0.760, 0.413, 0.502)), ((-0.450, -0.425, 0.736), (-0.760, -0.641, -0.107)),
    ((0.300, -0.850, 0.000), (0.760, -0.228, -0.608)), ((-0.450, -0.850, 0.000), (-0.760, -0.228, 0.608)),
    ((0.300, -0.425, -0.736), (0.760, -0.641, 0.107)), ((-0.450, -0.425, -0.736), (-0.760, 0.413, -0.502)),
    ((0.300, 0.425, -0.736), (0.760, 0.641, 0.107)), ((-0.450, 0.425, -0.736), (-0.760, -0.413, -0.502)),
]  # fmt: skip

BACK_X, FRONT_X = -0.50, 0.36
CORNER = 0.80  # from the middle to a corner of the hexagon
FLAT = CORNER * math.cos(math.pi / 6)


def spun(degrees):
    return Matrix.Rotation(math.radians(degrees), 4, "X")


def plate(x, outline, thick, mat):
    """A flat plate across x, its outline in y and z."""
    slab("flat", outline, 0, thick, mat, mat)
    for m in groups.pop("flat"):
        m.transform(
            Matrix.Translation((x, 0, 0))
            @ Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
        )
        groups["body"].append(m)


# The body: six sides of gold foil, each with a panel of cells on it
for k in range(6):
    turn, half = spun(30 + 60 * k), CORNER / 2 - 0.012
    corners = [
        (BACK_X, half, FLAT),
        (BACK_X, -half, FLAT),
        (FRONT_X, -half, FLAT),
        (FRONT_X, half, FLAT),
    ]
    # `spun` carries +y to the middle of a side, so lay the sheet out there first.
    corners = [turn @ Vector((x, r, -y)) for x, y, r in corners]
    sheet("body", corners, GOLD, n=(18, 18), bump=0.016, tile=1.3)
    box("body", turn @ Vector((-0.03, FLAT + 0.026, 0)), (0.57, 0.012, 0.54), DARK, turn, 0.003)
    f = FLAT + 0.0325
    sheet(
        "body",
        [
            turn @ Vector(p)
            for p in ((-0.305, f, 0.26), (0.245, f, 0.26), (0.245, f, -0.26), (-0.305, f, -0.26))
        ],
        CELLS,
    )
    for s in (-0.31, 0.31):  # small things in the foil round it
        box("body", turn @ Vector((-0.40, FLAT + 0.015, s * 0.8)), (0.05, 0.03, 0.05), DARK, turn)
    edge = spun(60 * k)
    tube(
        "body",
        edge @ Vector((BACK_X, CORNER - 0.012, 0)),
        edge @ Vector((FRONT_X, CORNER - 0.012, 0)),
        0.018,
        GOLD,
        10,
    )
    if k in (1, 4):
        tube(
            "body",
            edge @ Vector((BACK_X + 0.02, CORNER + 0.012, 0)),
            edge @ Vector((FRONT_X, CORNER + 0.012, 0)),
            0.008,
            ORANGE,
            8,
        )

# The plate at its back, which carries the panels, and the ring that held it to its rocket
hexagon = [
    (CORNER * 1.03 * math.cos(math.radians(60 * k)), CORNER * 1.03 * math.sin(math.radians(60 * k)))
    for k in range(6)
]
plate(BACK_X - 0.03, hexagon, 0.03, METAL)
turned("body", [(-0.60, 0.44), (-0.60, 0.47), (-0.53, 0.47)], METAL, seg=72)
turned("body", [(-0.53, 0.44), (-0.60, 0.44)], METAL, seg=72)

# Six panels in a crown, a square metre each
START, LONG, WIDE = FLAT + 0.09, 1.17, 0.85
for k in range(6):
    turn = spun(30 + 60 * k)
    x, a, b = BACK_X - 0.015, START, START + LONG
    box("body", turn @ Vector((x, (a + b) / 2, 0)), (0.018, LONG, WIDE), BLACK, turn, 0.003)
    h = WIDE / 2 - 0.004
    front, rear = x + 0.0095, x - 0.0095
    sheet(
        "body",
        [turn @ Vector(p) for p in ((front, b, -h), (front, b, h), (front, a, h), (front, a, -h))],
        BACK,
        uv=((0, 1), (1, 1), (1, 0), (0, 0)),
    )
    sheet(
        "body",
        [turn @ Vector(p) for p in ((rear, a, -h), (rear, a, h), (rear, b, h), (rear, b, -h))],
        WING,
    )
    for s in (-0.2, 0.2):  # hinges
        box("body", turn @ Vector((x + 0.01, FLAT + 0.05, s)), (0.045, 0.10, 0.07), METAL, turn)
        tube(
            "body",
            turn @ Vector((x + 0.02, FLAT + 0.07, s - 0.055)),
            turn @ Vector((x + 0.02, FLAT + 0.07, s + 0.055)),
            0.018,
            DARK,
            12,
        )

# The deck, wrapped in white, with cut corners
deck = [
    (0.70, 0.30),
    (0.42, 0.62),
    (-0.42, 0.62),
    (-0.70, 0.30),
    (-0.70, -0.30),
    (-0.42, -0.62),
    (0.42, -0.62),
    (0.70, -0.30),
]
for i, (y, z) in enumerate(deck):
    y1, z1 = deck[(i + 1) % 8]
    sheet(
        "body",
        [
            (FRONT_X - 0.05, y1 * 1.02, z1 * 1.02),
            (FRONT_X - 0.05, y * 1.02, z * 1.02),
            (DECK - 0.004, y, z),
            (DECK - 0.004, y1, z1),
        ],
        CLOTH,
        n=(10, 4),
        bump=0.006,
        tile=1.5,
    )
plate(FRONT_X - 0.05, [(y * 1.02, z * 1.02) for y, z in deck], 0.01, CLOTH)


def crumpled(i, j, n=26):
    """The face, squeezed to its outline, and nowhere proud of the plate that contact knows."""
    y, z = -0.70 + 1.40 * j / n, -0.62 + 1.24 * i / n
    reach = 0.70 if abs(z) <= 0.30 else 0.70 - 0.28 * (abs(z) - 0.30) / 0.32
    y *= reach / 0.70
    fold = sum(abs(math.sin(w * (a * y + b * z) + c)) for a, b, c, w in CREASES) / len(CREASES)
    return (DECK - 0.012 * min(1.0, fold), y, z)


CREASES = [
    (rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0, 9), rnd.uniform(5, 16))
    for _ in range(9)
]
surface("body", 26, 26, crumpled, CLOTH, lambda i, j: (j / 13, i / 13))
for y in (-1, 1):  # what the target comes to rest on
    for z in (-1, 1):
        n = 10
        dome = [
            (PAD_R * math.cos(math.pi / 2 * t / n), PAD_R * math.sin(math.pi / 2 * t / n))
            for t in range(n + 1)
        ]
        add(
            "body",
            lathe([(PAD_R * 1.35, -0.02), (PAD_R * 1.35, 0.0), *dome], 24),
            PAD,
            along((DECK, y * PADS, z * PADS), (1, y * PADS, z * PADS)),
        )
for y, z, c, d in (
    (0.02, 0.40, 0.30, 0.15),
    (-0.30, -0.03, 0.14, 0.22),
    (0.05, -0.42, 0.26, 0.13),
):  # plates let into it
    box("body", (DECK - 0.002, y, z), (0.004, c, d), DARK, None, 0.001)
for y, z in ((0.44, 0.36), (-0.44, 0.34), (0.42, -0.36), (-0.46, -0.32)):  # what sees the target
    tube("body", (DECK - 0.01, y, z), (DECK + 0.022, y, z), 0.030, METAL, 24)
    tube("body", (DECK + 0.018, y, z), (DECK + 0.0235, y, z), 0.021, GLASS, 24)

# A camera on a boom looks back at it all
boom = spun(135)
tube("body", boom @ Vector((0.28, 0.66, 0)), boom @ Vector((0.40, 1.02, 0)), 0.028, CLOTH, 16)
box("body", boom @ Vector((0.41, 1.06, 0)), (0.09, 0.08, 0.09), CLOTH, boom)
tube("body", boom @ Vector((0.44, 1.04, 0)), boom @ Vector((0.475, 1.02, 0)), 0.024, GLASS, 16)

# Brackets that carry the arms' first joints
for angle, (_, wide) in ((0, CAPTURE[0]), (180, CAPTURE[0]), (90, BLOCKER[0]), (270, BLOCKER[0])):
    turn = spun(angle)
    box(
        "body",
        turn @ Vector((ROOT_X - 0.14, ROOT_Y, 0)),
        (0.16, 0.13, wide + 0.10),
        CLOTH,
        turn,
        0.02,
        1.5,
    )
    for s in (-1, 1):
        box(
            "body",
            turn @ Vector((ROOT_X - 0.05, ROOT_Y, s * (wide / 2 + 0.028))),
            (0.17, 0.09, 0.026),
            CLOTH,
            turn,
            0.01,
            1.5,
        )
        tube(
            "body",
            turn @ Vector((ROOT_X, ROOT_Y, s * (wide / 2 + 0.012))),
            turn @ Vector((ROOT_X, ROOT_Y, s * (wide / 2 + 0.050))),
            0.052,
            CLOTH,
            24,
        )

# Thrusters, with their mouths where the scenario puts them
for at, way in JETS:
    at, way = Vector(at), Vector(way).normalized()
    m = [(0.007 + 0.019 * (t / 8) ** 0.62, 0.055 * t / 8 - 0.055) for t in range(9)]
    add("body", lathe(m, 20), METAL, along(at, at + way))
    add(
        "body",
        lathe([(0.030, -0.001), (0.026, 0.0), (0.0, -0.045)][::-1], 20),
        BLACK,
        along(at, at + way),
    )
    tube("body", at - way * 0.10, at - way * 0.05, 0.016, METAL, 12)
    home = Vector((at.x * 0.96, at.y * 0.93, at.z * 0.93))
    box("body", home, (0.10, 0.09, 0.09), GOLD, along((0, 0, 0), (0, at.y, at.z)), 0.012, 3)


def link(name, length, wide, last):
    """A bar wrapped in white, as thick as the one that contact knows, and the drum at its far end."""
    r = THICK / 2
    rows, seg = 14, 36

    def at(i, j):
        t, a = i / rows, 2 * math.pi * j / seg
        # Across: a flat bar with round edges. Along: gathered a little between its ends.
        c, s = math.cos(a), math.sin(a)
        flat = wide / 2 - r
        crease = 0.0035 * (math.sin(23 * t + 5 * a) + math.sin(41 * t - 3 * a + 1)) - 0.004
        k = r + crease
        return (r * 0.6 + (length - r * 0.6) * t, k * s, (flat if c > 0 else -flat) + k * c)

    surface(name, rows, seg, at, CLOTH, lambda i, j: (j / seg * 0.8, i / rows * length * 1.6))
    ends = lathe([(0, 0), (r, 0), (r, 1), (0, 1)], 24)
    for x, w in ((0.0, wide * 0.92), (length, wide * (0.96 if last else 0.70))):
        m = ends.copy()
        add(name, m, CLOTH, along((x, 0, -w / 2), (x, 0, w / 2)) @ Matrix.Diagonal((1, 1, w, 1)))
    if not last:  # the next one turns between two cheeks
        for s in (-1, 1):
            box(
                name,
                (length - 0.03, 0, s * (wide / 2 + 0.004)),
                (0.14, 0.07, 0.022),
                CLOTH,
                None,
                0.008,
                1.5,
            )
            tube(
                name,
                (length, 0, s * (wide / 2 - 0.006)),
                (length, 0, s * (wide / 2 + 0.032)),
                0.044,
                CLOTH,
                24,
            )
    else:  # what grips
        box(name, (length - 0.09, -r + 0.004, 0), (0.15, 0.004, wide * 0.7), PAD, None, 0.001)
    pipe(
        name,
        arc((0.06, r - 0.002, wide * 0.25), (length - 0.05, r - 0.002, wide * 0.25), (0, 0.006, 0)),
        0.005,
        DARK,
        6,
    )


for i, (length, wide) in enumerate(CAPTURE):
    link(f"capture_{i}", length, wide, i == 2)
link("blocker_0", *BLOCKER[0], True)

root = empty("clearspace_1", (0, 0, 0))
made = {name: joined(name) for name in groups}
for part in made.values():
    part.parent = root
result = {
    "triangles": {k: sum(len(p.vertices) - 2 for p in o.data.polygons) for k, o in made.items()}
}
