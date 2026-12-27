# ruff: noqa: F821, E501 (shapes.py runs first in the same session)
"""Builds ESA's PROBA-1 in Blender. See README.md.

Metres, from the middle of its box; x out of the end that is approached, where the ring it was
launched on is. One object.
"""

import math

LONG, WIDE, RIM = 0.805, 0.60, 0.022

GOLD = material("edge_foil", base="foil_base", normal="foil_normal", orm="foil_orm", bump=0.6)
METAL = material("metal", base="metal_base", orm="metal_orm", metal=1)
DARK = material("inside", (0.012, 0.012, 0.014), 0.6)
GLASS = material("lens", (0.01, 0.02, 0.03), 0.06)
BLACK = material("mli_black", (0.03, 0.03, 0.032), 0.45, normal="foil_normal", bump=0.7)
PATCH = material("radiator", (0.72, 0.73, 0.72), 0.3, 0.2)
PLAIN = material("cells_plain", base="side_plain", rough=0.25)
WINDOWS = material("cells_windows", base="side_windows", rough=0.25)
END = material("cells_end", base="end", rough=0.25)

a, b = LONG / 2, WIDE / 2
# The box itself stands a little inside its cells and its edges.
box("body", (0, 0, 0), (LONG - 0.008, WIDE - 0.008, WIDE - 0.008), DARK, None, 0.0)
for y in (-1, 1):  # twelve edges, wrapped in foil
    for z in (-1, 1):
        box(
            "body",
            (0, y * (b - RIM / 2), z * (b - RIM / 2)),
            (LONG, RIM, RIM),
            GOLD,
            None,
            0.004,
            6,
        )
    for x in (-1, 1):
        box(
            "body",
            (x * (a - RIM / 2), y * (b - RIM / 2), 0),
            (RIM, RIM, WIDE),
            GOLD,
            None,
            0.004,
            6,
        )
        box(
            "body",
            (x * (a - RIM / 2), 0, y * (b - RIM / 2)),
            (RIM, WIDE, RIM),
            GOLD,
            None,
            0.004,
            6,
        )

e, w = a - RIM, b - RIM
for k in range(4):  # the long sides, round x
    turn = Matrix.Rotation(k * math.pi / 2, 4, "X")
    out = b - 0.0015
    corners = [turn @ Vector(p) for p in ((-e, -w, out), (e, -w, out), (e, w, out), (-e, w, out))]
    sheet("body", corners, WINDOWS if k % 2 else PLAIN)
    if k % 2:
        for x in (-0.16, 0.14):  # openings with a bright plate set back in each
            box(
                "body", turn @ Vector((x, 0.10, out + 0.0005)), (0.125, 0.125, 0.002), GOLD, turn, 0
            )
            box(
                "body",
                turn @ Vector((x, 0.10, out + 0.0010)),
                (0.105, 0.105, 0.002),
                PATCH,
                turn,
                0,
            )
    else:
        box(
            "body",
            turn @ Vector((0.31, -0.21, out + 0.0005)),
            (0.115, 0.115, 0.002),
            PATCH,
            turn,
            0,
        )

# The far end: two cameras look out of it.
out = -a + 0.0015
sheet("body", [(out, w, -w), (out, -w, -w), (out, -w, w), (out, w, w)], END)
for y, z, c, d in ((0.13, 0.12, 0.17, 0.17), (-0.15, -0.10, 0.11, 0.17)):
    box("body", (out - 0.0002, y, z), (0.002, c - 0.02, d - 0.02), BLACK, None, 0)
tube("body", (out - 0.0015, 0.13, 0.12), (out - 0.0012, 0.13, 0.12), 0.055, METAL, 32)
tube("body", (out - 0.0018, 0.13, 0.12), (out - 0.0014, 0.13, 0.12), 0.046, GLASS, 32)

# The near end is insulation, with the ring that held it to its rocket. Contact knows nothing of it.
out = a - 0.0015
sheet("body", [(out, -w, -w), (out, w, -w), (out, w, w), (out, -w, w)], BLACK, tile=2.0)
turned(
    "body", [(out, 0.170), (out + 0.034, 0.170), (out + 0.034, 0.155), (out, 0.155)], METAL, seg=64
)
for k in range(8):
    t = 2 * math.pi * (k + 0.5) / 8
    tube("body", ring_of(0.186, out, t), ring_of(0.186, out + 0.012, t), 0.008, METAL, 8)

root = empty("proba_1", (0, 0, 0))
joined("body").parent = root
result = {"triangles": sum(len(p.vertices) - 2 for p in bpy.data.objects["body"].data.polygons)}
