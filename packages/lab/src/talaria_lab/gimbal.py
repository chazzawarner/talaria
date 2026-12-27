"""Engines that swivel and throttle: which way to point each, and how one follows."""

from __future__ import annotations

import math
from typing import Annotated, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from talaria_contracts import STANDARD_GRAVITY_M_S2

from .config import Positive

Vector = NDArray[np.float64]


class Cluster(BaseModel):
    """Alike engines that push up the body's z axis from below its centre of mass."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    thrust_n: Positive  # of one, at full throttle
    isp_s: Positive
    least_throttle: Annotated[float, Field(gt=0, lt=1)]
    throttle_rate_per_s: Positive
    gimbal_deg: Annotated[float, Field(gt=0, le=30)]
    gimbal_rate_deg_s: Positive
    pivot_height_m: float  # from the tail
    positions_m: tuple[tuple[float, float], ...] = Field(min_length=1)  # body x and y

    @model_validator(mode="after")
    def _apart(self) -> Self:
        if len(set(self.positions_m)) != len(self.positions_m):
            raise ValueError("two engines share a place")
        return self

    @property
    def flow_per_newton(self) -> float:
        return 1 / (self.isp_s * STANDARD_GRAVITY_M_S2)


def _fits(push: Vector, more: Vector, most: float) -> float:
    """The largest share of `more`, up to 1, with which no row of the sum outgrows `most`."""
    a, b = (more**2).sum(1), (push * more).sum(1)
    c = np.minimum((push**2).sum(1) - most**2, 0.0)
    grows = a > (1e-9 * most) ** 2  # an engine asked for nothing more limits none of the others
    share = (np.sqrt(b**2 - a * c) - b)[grows] / a[grows]
    return float(np.clip(share.min(initial=1.0), 0.0, 1.0))


def point(
    cluster: Cluster, below_m: float, lit: list[int], thrust_n: float, torque: Vector
) -> tuple[float, Vector]:
    """The throttle all lit engines share, and each engine's swivel in radians about the body's x
    and y (a row of zeros for one not lit). `below_m` is from the pivots up to the centre of mass.

    Swivels are the smallest that give the torque. One engine cannot roll the craft: that is left
    out."""
    swivels = np.zeros((len(cluster.positions_m), 2))
    if not lit:
        return 0.0, swivels
    n = len(lit)
    throttle = float(np.clip(thrust_n / (n * cluster.thrust_n), cluster.least_throttle, 1.0))
    each = throttle * cluster.thrust_n
    x, y = np.array([cluster.positions_m[k] for k in lit]).T
    # Sideways force of each engine, x then y, against the torque it makes.
    arms = np.zeros((3, 2 * n))
    arms[0, n:], arms[1, :n] = below_m, -below_m
    arms[2, :n], arms[2, n:] = -y, x
    wanted = np.array([torque[0] - each * y.sum(), torque[1] + each * x.sum(), torque[2]])
    most = each * math.sin(math.radians(cluster.gimbal_deg))
    # Pitch and yaw first, scaled down if too much, then as much of the roll as still fits.
    reach = np.linalg.pinv(arms if n > 1 else arms[:2], rcond=1e-6)
    upright = np.array([*wanted[:2], 0.0])[: 2 if n == 1 else 3]
    push = (reach @ upright).reshape(2, n).T
    push *= min(1.0, most / max(float(np.linalg.norm(push, axis=1).max()), 1e-9))
    if n > 1:
        roll = (reach[:, 2] * wanted[2]).reshape(2, n).T
        push += roll * _fits(push, roll, most)
    # Turned by a about x, then b about y, one pushes along (sin b cos a, -sin a, cos b cos a).
    about_x = -np.arcsin(push[:, 1] / each)
    about_y = np.arcsin(np.clip(push[:, 0] / each / np.cos(about_x), -1, 1))
    swivels[lit] = np.stack([about_x, about_y], 1)
    return throttle, swivels


def direction(swivel: Vector) -> Vector:
    """Which way an engine pushes, in body axes."""
    a, b = float(swivel[0]), float(swivel[1])
    return np.array([math.sin(b) * math.cos(a), -math.sin(a), math.cos(b) * math.cos(a)])


class Nozzles:
    """What the engines really do: throttle and swivel follow their orders at a limited rate."""

    def __init__(self, cluster: Cluster):
        self._cluster = cluster
        n = len(cluster.positions_m)
        self.throttle, self.swivel_rad = np.zeros(n), np.zeros((n, 2))

    def follow(self, lit: list[int], throttle: float, swivel_rad: Vector, dt_s: float) -> None:
        """An engine lights at, and never runs below, its least throttle. Out is out at once."""
        c = self._cluster
        for k in range(len(self.throttle)):
            if k not in lit:
                self.throttle[k] = 0.0
                continue
            step = c.throttle_rate_per_s * dt_s
            now = max(self.throttle[k], c.least_throttle)
            self.throttle[k] = now + float(np.clip(throttle - now, -step, step))
        gap = swivel_rad - self.swivel_rad
        most = math.radians(c.gimbal_rate_deg_s) * dt_s
        size = np.linalg.norm(gap, axis=1)
        self.swivel_rad = (
            self.swivel_rad + gap * np.minimum(1.0, most / np.maximum(size, 1e-12))[:, None]
        )

    @property
    def forces_n(self) -> Vector:
        """One a row, in body axes."""
        return np.array(
            [
                t * self._cluster.thrust_n * direction(s)
                for t, s in zip(self.throttle, self.swivel_rad, strict=True)
            ]
        )
