# ruff: noqa: F821, E501 (shapes.py and docking_port.py run first in the same session)
"""Builds the docking port at the tip of a Starship's nose, in Blender. See README.md.

Metres, in the axes of `../starship/build.py`, so that it lies on that hull: z up the ship from the
bottom of its skirt, x out of its belly. One part:
  port has its origin on the docking plane, on the ship's axis, and no turn of its own.
"""

import math

WHITE = material("port_paint", (0.62, 0.62, 0.61), 0.5)
METAL = material("port_metal", base="metal_base", orm="metal_orm", metal=1)
SILVER = material("port_silver", (0.42, 0.42, 0.44), 0.35, 1, both=True)
COPPER = material("port_copper", (0.62, 0.24, 0.12), 0.35, 0.7)
GOLD = material("port_anodised", (0.62, 0.52, 0.34), 0.4, 0.8)
DARK = material("port_dark", (0.03, 0.03, 0.034), 0.45, 0.5, both=True)
GLASS = material("port_lens", (0.01, 0.02, 0.03), 0.05)

PLANE = 52.6
passive_port()
# A collar that stands on the hull where it is this wide, and hides the round tip inside the tunnel.
FOOT, WIDE = 50.3 - PLANE, 1.62
turned("body", [(FOOT - 0.12, WIDE + 0.08), (FOOT, WIDE + 0.06), (FOOT + 0.06, WIDE - 0.02)], METAL)
turned("body", [(FOOT + 0.06, WIDE - 0.02), (-0.55, 0.98), (-0.24, 0.84), (-0.20, 0.80)], DARK)
for k in range(36):  # bolts round its foot
    turn = Matrix.Rotation(2 * math.pi * k / 36, 4, "X")
    tube(
        "body",
        turn @ Vector((FOOT - 0.03, WIDE + 0.06, 0)),
        turn @ Vector((FOOT - 0.03, WIDE + 0.085, 0)),
        0.02,
        METAL,
        6,
    )
for k in range(6):  # ribs up the collar
    turn = Matrix.Rotation(2 * math.pi * (k + 0.5) / 6, 4, "X")
    tube(
        "body",
        turn @ Vector((FOOT + 0.06, WIDE - 0.01, 0)),
        turn @ Vector((-0.50, 0.97, 0)),
        0.022,
        METAL,
        8,
    )

UP = Matrix.Rotation(-math.pi / 2, 4, "Y")  # the port's x to the ship's z
for part in groups["body"]:
    part.transform(UP)
groups["port"] = groups.pop("body")
root = empty("starship_port", (0, 0, 0))
port = joined("port")
port.parent, port.location = root, (0, 0, PLANE)
result = {"triangles": sum(len(p.vertices) - 2 for p in port.data.polygons)}
