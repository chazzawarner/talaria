# ruff: noqa: F821, E501 (shapes.py runs first in the same session)
"""Builds what a tanker Starship docks and pumps with, in Blender. See README.md.

Metres, in the axes of `../starship/build.py`, so that it lies on that hull: z up the ship from the
bottom of its skirt, x out of its belly, and so -x out of the side that docks. Parts are their own
objects, each with its origin at its joint and no turn of its own:
  mounts is fixed to the hull;
  probes is the frame that gives, about the middle of its four tips on the docking plane;
  coupling_0 and coupling_1 are the two propellant lines, each from the tanker's plate to the other
  ship's. Slid in by its own length, one is hidden in the hull.
"""

import math

PAINT = material("gear_paint", base="paint_base", normal="paint_normal", orm="paint_orm")
STEEL = material("gear_steel", base="metal_base", orm="metal_orm")
HOSE = material("hose", base="bellows_base", normal="bellows_normal", orm="bellows_orm")
DARK = material("gear_dark", (0.05, 0.05, 0.055), 0.5, 0.5)

R, PLANE = 4.5, 4.85  # the hull, and out to the docking plane: half of what parts two docked ships
# Where the hull's own drogues are: y, station, and how far out their mouths stand.
DROGUES = [(2.89, 34.5, 3.55), (-2.89, 34.5, 3.55), (1.83, 2.55, 4.33), (-1.83, 2.55, 4.33)]
MIDDLE = (-PLANE, 0.0, sum(d[1] for d in DROGUES) / 4)
DEEP = 0.30  # how far a tip sits down in the other ship's drogue


def frame(p):
    """A place on the ship, from the middle of the probes."""
    return tuple(a - b for a, b in zip(p, MIDDLE, strict=True))


for y, z, mouth in DROGUES:
    tip = -(2 * PLANE - mouth) - DEEP  # the other ship's drogue is a mirror image of this one's
    side = math.copysign(1.0, y)
    # A housing that sits over the tanker's own drogue, with a door folded back on its outer side.
    tube("mounts", (-mouth + 0.10, y, z), (-mouth - 0.10, y, z), 0.42, STEEL, 40, tile=1)
    tube("mounts", (-mouth - 0.10, y, z), (-mouth - 0.24, y, z), 0.34, PAINT, 8, r2=0.27, tile=1)
    box("mounts", (-mouth - 0.12, y + side * 0.46, z), (0.34, 0.05, 0.5), PAINT, None, 0.015)
    for k in range(3):  # sockets that the struts slide through
        a = 2 * math.pi * (k + 0.5) / 3
        c, s = 0.17 * math.cos(a), 0.17 * math.sin(a)
        tube(
            "mounts", (-mouth - 0.22, y + c, z + s), (-mouth - 0.32, y + c, z + s), 0.055, DARK, 16
        )
        tube("probes", frame((-mouth + 0.05, y + 1.05 * c, z + 1.05 * s)), frame((tip + 0.22, y + 0.16 * c, z + 0.16 * s)), 0.030, STEEL, 12)  # fmt: skip
    # A collar that ties the three together, and the head that goes into the drogue.
    tube("probes", frame((tip + 0.30, y, z)), frame((tip + 0.17, y, z)), 0.085, STEEL, 24)
    head = lathe(
        [(0.0, 0.0), (0.035, 0.006), (0.055, 0.03), (0.06, 0.06), (0.05, 0.1), (0.045, 0.18)], 28
    )
    add("probes", head, STEEL, along(frame((tip, y, z)), frame((tip + 1, y, z))))

# Two lines, on the two plates that the ground fills the ship through.
PLATE, STATION = 4.67, 3.0
GAP = 2 * (PLANE - PLATE)
LINES = [(-PLATE, side * R * math.sin(0.045), STATION) for side in (1, -1)]
for k in range(2):
    g = f"coupling_{k}"
    tube(g, (0.02, 0, 0), (-0.05, 0, 0), 0.135, STEEL, 32)
    tube(g, (-0.05, 0, 0), (-GAP + 0.05, 0, 0), 0.095, HOSE, 32, tile=1.0)
    tube(g, (-GAP + 0.05, 0, 0), (-GAP - 0.02, 0, 0), 0.135, STEEL, 32)
    for t in range(6):  # bolts round each collar
        a = 2 * math.pi * t / 6
        at = (0.115 * math.cos(a), 0.115 * math.sin(a))
        tube(g, (-0.05, *at), (-0.065, *at), 0.012, DARK, 8)

root = empty("docking", (0, 0, 0))
made = {name: joined(name) for name in groups}
for part in made.values():
    part.parent = root
made["probes"].location = MIDDLE
for k, at in enumerate(LINES):
    made[f"coupling_{k}"].location = at
result = {
    "triangles": {k: sum(len(p.vertices) - 2 for p in o.data.polygons) for k, o in made.items()},
    "gap": GAP,
}
