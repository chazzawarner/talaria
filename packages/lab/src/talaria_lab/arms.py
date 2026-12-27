"""Jointed arms that close round something: their shape, how MuJoCo holds them, and what moves them.

Each joint is a spring and a damper in the simulated scene. The flight side moves the point at which
the spring rests, as a geared motor does, and never by more than its torque allows. So an arm that
meets something presses with a force that is limited, however far it was told to go.
"""

from __future__ import annotations

import math
from typing import Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import Finite, NonNegative, Positive

Vector = NDArray[np.float64]
STAGES = ("enclosing", "gripping")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Link(_Model):
    """A flat bar with round edges, and the joint at its root. At angle zero it goes straight on
    from the one before; a positive angle turns it outwards."""

    length_m: Positive
    width_m: Positive
    thick_m: Positive
    mass_kg: Positive
    stiffness_n_m_rad: Positive
    damping_n_m_s_rad: NonNegative
    torque_n_m: Positive  # the most its motor gives
    open_deg: Finite
    caged_deg: Finite  # round the client and not touching it
    closed_deg: Finite  # where it would go if nothing were in the way

    @model_validator(mode="after")
    def _flat(self) -> Self:
        if self.thick_m > self.width_m:
            raise ValueError("a link cannot be thicker than it is wide")
        return self

    @property
    def inertia(self) -> tuple[float, float, float]:
        """Of a solid bar about its middle."""
        x, y, z, m = self.length_m, self.thick_m, self.width_m, self.mass_kg / 12
        return m * (y**2 + z**2), m * (x**2 + z**2), m * (x**2 + y**2)


class Arm(_Model):
    """One kind of arm, and where each of them stands round the craft's x axis."""

    name: str = Field(pattern=r"^[a-z_]+$")
    around_deg: tuple[Finite, ...] = Field(min_length=1)  # from y towards z
    forward_m: Finite  # its root, from the craft's centre of mass
    outward_m: Positive
    hooks: bool = False  # its end goes behind the client, and keeps it from leaving
    links: tuple[Link, ...] = Field(min_length=1)

    @property
    def mass_kg(self) -> float:
        return sum(link.mass_kg for link in self.links)

    def joints(self, bends_rad: Vector) -> Vector:
        """The root, each joint after it and the tip, one a row: forward and outward."""
        angles = np.cumsum(bends_rad)
        steps = (
            np.array([link.length_m for link in self.links])[:, None]
            * np.array([np.cos(angles), np.sin(angles)]).T
        )
        joints = np.vstack([[0.0, 0.0], np.cumsum(steps, axis=0)])
        return np.asarray(joints + [self.forward_m, self.outward_m])


def out_from(around_deg: float) -> Vector:
    """The way an arm's root lies from the x axis, in the craft's axes."""
    a = math.radians(around_deg)
    return np.array([0.0, math.cos(a), math.sin(a)])


class Closing(_Model):
    enclosing_s: Positive  # from open to a cage
    gripping_s: Positive  # from a cage to where the client stops them
    settle_s: Positive = 5.0  # and then, before the pair is trusted to be one


class Gripper:
    """All the arms of a craft, in the order they are written: each kind, each place, each link."""

    def __init__(self, arms: tuple[Arm, ...], closing: Closing, late_s: float = 0.0):
        """`late_s`: a fault. The first arm starts this much after the others."""
        self.closing, self._late_s = closing, late_s
        self.arms = [(arm, around) for arm in arms for around in arm.around_deg]
        self.links = [link for arm, _ in self.arms for link in arm.links]
        self.names = [
            f"arm_{i}_{k}" for i, (arm, _) in enumerate(self.arms) for k in range(len(arm.links))
        ]

        def pose(which: str) -> Vector:
            return np.radians([getattr(link, which) for link in self.links])

        self.poses = [pose("open_deg"), pose("caged_deg"), pose("closed_deg")]
        self._stiff = np.array([link.stiffness_n_m_rad for link in self.links])
        self._most = np.array([link.torque_n_m for link in self.links]) / self._stiff
        self._first = len(self.arms[0][0].links)
        self.began_s: float | None = None

    def split(self, joints: Vector) -> list[Vector]:
        """One value for each joint, sorted into arms."""
        ends = np.cumsum([len(arm.links) for arm, _ in self.arms])
        return np.split(joints, ends[:-1])

    @property
    def starts(self) -> dict[str, float]:
        if self.began_s is None:
            return {}
        return {STAGES[0]: self.began_s, STAGES[1]: self.began_s + self.closing.enclosing_s}

    @property
    def done_s(self) -> float:
        """When they have closed and had time to settle."""
        if self.began_s is None:
            return math.inf
        c = self.closing
        return self.began_s + c.enclosing_s + c.gripping_s + c.settle_s

    def rests(self, t: float, joints: Vector) -> Vector:
        """Where the springs should rest, given the angles that the joints' own sensors read."""
        since = -1.0 if self.began_s is None else t - self.began_s
        c = self.closing
        ages = np.full(len(joints), since)
        ages[: self._first] -= self._late_s
        opened, caged, closed = self.poses
        aim = opened + _smooth(ages / c.enclosing_s) * (caged - opened)
        aim = aim + _smooth((ages - c.enclosing_s) / c.gripping_s) * (closed - caged)
        return np.asarray(np.clip(aim, joints - self._most, joints + self._most))

    def torques(self, rests: Vector) -> Vector:
        """What each motor must give for its spring to rest there."""
        return np.asarray(self._stiff * rests)


def _smooth(share: Vector) -> Vector:
    s = np.clip(share, 0.0, 1.0)
    return np.asarray(s**2 * (3 - 2 * s))
