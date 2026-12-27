# ruff: noqa: F821, B023, E501 (shapes.py runs first in the same session; shapes are used at once)
"""Docking ports to the International Docking System Standard, with and without the soft-capture ring.

A model's build.py runs this after shapes.py and names the materials METAL, SILVER, COPPER, GOLD, DARK
and WHITE, and GLASS if it wants a passive port. Metres; x out through the port, the docking plane at x = 0. Moving parts:
  ring is the soft-capture ring, its face at its own x = 0, and drawn back it sits at x = 0;
  strut_0..5 run from the docking tunnel to the ring, their ends in STRUTS.
"""

import math

import numpy as np

# Struts are one metre long along +x from their joint, and the app stretches them to the ring.
STRUTS = [
    (
        ring_of(0.60, -0.42, math.radians(30 + 120 * (k // 2) + (26 if k % 2 else -26) + 60)),
        ring_of(0.585, -0.05, math.radians(30 + 120 * (k // 2) + (7 if k % 2 else -7) + 60)),
    )
    for k in range(6)
]


def docking_port():
    """A tunnel, its flange with hooks, and the hatch at the bottom."""
    turned(
        "body", [(-0.24, 0.80), (-0.05, 0.775), (-0.012, 0.765), (0.0, 0.752)], METAL, tile=(10, 1)
    )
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
    turned(
        "body", [(-0.60, 0.42), (-0.585, 0.40), (-0.575, 0.2), (-0.57, 0.0005)], WHITE, tile=(1, 1)
    )
    box("body", (-0.55, 0, 0.24), (0.03, 0.34, 0.03), METAL)
    box("body", (-0.55, -0.22, -0.05), (0.03, 0.03, 0.3), DARK)
    tube("body", (-0.57, 0, 0), (-0.51, 0, 0), 0.075, DARK, 28)
    ball = lathe(
        [(0.06 * math.sin(t), -0.06 * math.cos(t)) for t in np.linspace(0, math.pi, 14)], 28
    )
    add("body", ball, METAL, Matrix.Translation((-0.50, 0, 0)))


def passive_port():
    """The port of the craft that waits: the same tunnel, its ring fixed and drawn in, and reflectors.

    Its petals stand between those of the ring that comes to it, whichever third that one is turned by.
    """
    docking_port()
    turned("body", [(-0.31, 0.575), (-0.31, 0.63), (-0.235, 0.628), (-0.23, 0.618), (-0.23, 0.585), (-0.236, 0.575), (-0.31, 0.575)], METAL, tile=(10, 1))  # fmt: skip
    for k in range(3):
        mid = math.radians(30 + 120 * k)

        def petal(i, j, mid=mid, lift=0.0):
            t = i / 6
            a = mid + (j / 6 - 1) * math.radians(25) * (1 - 0.6 * t)
            return ring_of(0.590 - 0.12 * t - lift, -0.235 + 0.18 * t, a)

        uv = lambda i, j: (j / 12, i / 6)  # noqa: E731
        surface("body", 6, 12, petal, GOLD, uv)
        surface("body", 6, 12, lambda i, j: petal(i, 12 - j, lift=0.014), GOLD, uv)
        turn = Matrix.Rotation(mid, 4, "X")
        box("body", turn @ Vector((-0.10, 0.90, 0)), (0.10, 0.10, 0.14), DARK, turn)
        tube(
            "body",
            turn @ Vector((-0.05, 0.90, 0)),
            turn @ Vector((-0.035, 0.90, 0)),
            0.035,
            GLASS,
            16,
        )


def soft_ring():
    """The ring, with three petals that lean inwards, and its struts."""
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
    for k in range(6):
        m = lathe([(0.0, 0.0), (0.017, 0.0), (0.017, 1.0), (0.0, 1.0)], 14)
        add(f"strut_{k}", m, METAL, TO_X.copy())


def place_struts(made):
    """From the tunnel to the ring drawn back, once the parts are `made`."""
    for k, (at, to) in enumerate(STRUTS):
        way = Vector(to) - Vector(at)
        s = made[f"strut_{k}"]
        s.location, s.rotation_mode = at, "QUATERNION"
        s.rotation_quaternion = Vector((1, 0, 0)).rotation_difference(way.normalized())
        s.scale = (way.length, 1, 1)
