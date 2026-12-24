"""Closed-form landing guidance: the least squared thrust acceleration, plus a price on time.

C. N. D'Souza, "An Optimal Guidance Law for Planetary Landing", AIAA 97-3709. In uniform gravity g
it minimises

    J = integral over the flight of (weight + |a - g|^2 / 2) dt

where a is the acceleration flown, so a - g is what the engines give. For a given time to go, a is
linear in time and position is a cubic. The published law arrives at rest; this one arrives at any
velocity, by the same derivation.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Vector = NDArray[np.float64]


@dataclass(frozen=True)
class Arrival:
    """Where to be, and how fast, when the time to go runs out."""

    position_m: Vector
    velocity_m_s: Vector


def acceleration(
    position_m: Vector, velocity_m_s: Vector, to: Arrival, time_to_go_s: float
) -> Vector:
    """What to accelerate at now, gravity included. Subtract gravity to get the engines' share."""
    if not time_to_go_s > 0:
        raise ValueError("the time to go must be positive")
    t, gap = time_to_go_s, to.position_m - position_m
    return 6 * gap / t**2 - (4 * velocity_m_s + 2 * to.velocity_m_s) / t


def cost(
    position_m: Vector,
    velocity_m_s: Vector,
    to: Arrival,
    time_to_go_s: float,
    gravity_m_s2: Vector,
    weight_m2_s4: float,
) -> float:
    """J for arriving after exactly this long."""
    t, r, v, w = time_to_go_s, to.position_m - position_m, velocity_m_s, to.velocity_m_s
    effort = 2 * (3 * (r @ r) / t**3 - 3 * (r @ (v + w)) / t**2 + (v @ v + v @ w + w @ w) / t)
    g = gravity_m_s2
    return float(effort - g @ (w - v) + (weight_m2_s4 + g @ g / 2) * t)


def time_to_go(
    position_m: Vector,
    velocity_m_s: Vector,
    to: Arrival,
    gravity_m_s2: Vector,
    weight_m2_s4: float = 0.0,
) -> float:
    """The time that costs least: the best positive root of dJ/dt = 0, a quartic."""
    r, v, w, g = to.position_m - position_m, velocity_m_s, to.velocity_m_s, gravity_m_s2
    price = weight_m2_s4 + g @ g / 2
    if not price > 0:
        raise ValueError("time must cost something, or the best flight never ends")
    quartic = np.array(
        [price, 0.0, -2 * (v @ v + v @ w + w @ w), 12 * (r @ (v + w)), -18 * (r @ r)], dtype=float
    )
    roots = np.roots(quartic)
    # A stationary time is a real root. Rounding leaves a double one slightly off the real line.
    times = [float(x.real) for x in roots if x.real > 0 and abs(x.imag) < 1e-6 * abs(x)]
    if not times:
        raise ValueError("already there")
    return min(times, key=lambda t: cost(position_m, velocity_m_s, to, t, g, weight_m2_s4))
