"""Slow air on a long round craft with flaps: its shape, and the push that shape feels.

The method is Jorgensen's for slender bodies at any angle of attack (NASA TR R-474), cut into slices
so that turning is damped, with a flat plate for each flap. Basilisk works out the same push for the
flight itself (`packages/basilisk/cpp/air.h`). This copy is what flight software knows of the air,
and a second opinion on the first. Neither depends on Mach number: keep below about 0.4.

Body axes: z to the nose, x out of the belly, y to complete them. Heights here are from the tail.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Annotated, Any

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

from .config import NonNegative, Positive, Vec3
from .turning import cross

Vector = NDArray[np.float64]
SLICES = 40


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Air(_Model):
    """An atmosphere in which density falls evenly with height, and a steady wind."""

    density_kg_m3: Positive  # at the frame's zero height
    scale_height_m: Positive
    wind_m_s: Vec3 = (0.0, 0.0, 0.0)

    def density(self, height_m: float) -> float:
        return self.density_kg_m3 * math.exp(-height_m / self.scale_height_m)


class FlapPair(_Model):
    """Two flaps, mirrored in y. This describes the one on the +y side, spread flat.

    A flap folds away from the belly by turning about its hinge.
    """

    hinge_m: Vec3  # the point on the hinge line level with the middle of the flap's area
    hinge_along: Vec3  # towards the nose
    reach: Vec3  # from the hinge out to the middle of the area, as a direction
    reach_m: Positive
    area_m2: Positive  # of one
    drag_coefficient: Positive  # face on
    folded_deg: Annotated[float, Field(gt=0, le=90)]
    rate_deg_s: Positive


class Shape(_Model):
    length_m: Positive
    radius_m: Positive
    nose_length_m: Positive  # a pointed arch, tangent to the barrel
    crossflow_drag: Positive  # of an endless cylinder, by its area seen from the side
    nose_drag: NonNegative  # flow straight at the nose, by cross-section
    tail_drag: NonNegative
    forward: FlapPair
    aft: FlapPair

    def radius_at(self, height_m: Vector) -> Vector:
        """The hull's outline, by height from the tail."""
        r, n = self.radius_m, self.nose_length_m
        arch = (r * r + n * n) / (2 * r)
        up = np.maximum(height_m - (self.length_m - n), 0.0)
        return np.asarray(np.sqrt(np.maximum(arch**2 - up**2, 0)) + r - arch)


@dataclass(frozen=True)
class Plate:
    hinge: Vector
    axis: Vector
    arm: Vector
    normal: Vector
    drag_area_m2: float

    # What turning about the axis needs of each: the axis crossed with it, and its part along that.

    @cached_property
    def arm_turning(self) -> tuple[Vector, Vector]:
        return cross(self.axis, self.arm), float(self.axis @ self.arm) * self.axis

    @cached_property
    def normal_turning(self) -> tuple[Vector, Vector]:
        return cross(self.axis, self.normal), float(self.axis @ self.normal) * self.axis


def _unit(v: Sequence[float]) -> Vector:
    out = np.array(v, float)
    return np.asarray(out / np.linalg.norm(out))


class Surfaces:
    """A shape cut up about a centre of mass. Flaps are in the order forward +y, -y, aft +y, -y."""

    def __init__(self, shape: Shape, centre_of_mass_m: float):
        edges = np.linspace(0.0, shape.length_m, SLICES * 8 + 1)
        r = shape.radius_at(edges)
        side = 2 * (r[1:] + r[:-1]) / 2 * np.diff(edges)
        growth = -np.diff(math.pi * r**2)
        middle = (edges[1:] + edges[:-1]) / 2
        # Coarse slices, each at the middle of the area it stands for.
        side, growth, moment = (x.reshape(SLICES, 8).sum(1) for x in (side, growth, side * middle))
        self.z = moment / side - centre_of_mass_m
        self.drag_area, self.growth = shape.crossflow_drag * side, growth
        section = math.pi * shape.radius_m**2
        self.nose_drag_area, self.tail_drag_area = (
            shape.nose_drag * section,
            shape.tail_drag * section,
        )
        self.plates: list[Plate] = []
        for pair in (shape.forward, shape.aft):
            hinge = np.array(pair.hinge_m) - [0, 0, centre_of_mass_m]
            axis, reach = _unit(pair.hinge_along), _unit(pair.reach)
            for sign in (1, -1):
                mirror = np.array([1.0, sign, 1.0])
                # A turn is a pseudovector: mirrored in y, it is its other two parts that change.
                on = sign * axis * mirror
                out = reach * mirror
                self.plates.append(
                    Plate(
                        hinge * mirror, on, pair.reach_m * out, _unit(np.cross(on, out).tolist()),
                        pair.drag_coefficient * pair.area_m2,
                    )
                )  # fmt: skip

    def for_basilisk(self, air: Air) -> tuple[Any, Any, Any]:
        """What `Scene.fly_in` wants, apart from the site."""
        flow = (air.density_kg_m3, air.scale_height_m, air.wind_m_s,
                self.nose_drag_area, self.tail_drag_area)  # fmt: skip
        slices = np.stack([self.z, self.drag_area, self.growth], 1).tolist()
        plates = [
            (p.hinge.tolist(), p.axis.tolist(), p.arm.tolist(), p.normal.tolist(), p.drag_area_m2)
            for p in self.plates
        ]
        return flow, slices, plates

    def _plates(
        self, half: float, v: Vector, w: Vector, folds_rad: Sequence[float] | Vector
    ) -> tuple[Vector, Vector]:
        """Each flap's force and torque, one a row."""
        forces, torques = np.zeros((4, 3)), np.zeros((4, 3))
        for k, (p, angle) in enumerate(zip(self.plates, folds_rad, strict=True)):
            c, s = math.cos(angle), math.sin(angle)

            # Rodrigues, for the arm and the normal.
            arm, normal = (
                c * a + s * across + (1 - c) * along
                for a, across, along in ((p.arm, *p.arm_turning), (p.normal, *p.normal_turning))
            )
            at = p.hinge + arm
            u = v + cross(w, at)
            forces[k] = -half * p.drag_area_m2 * np.linalg.norm(u) * float(u @ normal) * normal
            torques[k] = cross(at, forces[k])
        return forces, torques

    def load(
        self,
        density: float,
        velocity: Vector,
        omega: Vector,
        folds_rad: Sequence[float] | Vector,
    ) -> tuple[Vector, Vector]:
        """Force and torque about the centre of mass, in body axes, from the velocity through the
        air and the turn rate in the same axes."""
        half = density / 2
        ux, uy = velocity[0] + omega[1] * self.z, velocity[1] - omega[0] * self.z
        side = np.hypot(ux, uy)
        speed = np.hypot(side, velocity[2])
        cosine = velocity[2] / np.maximum(speed, 1e-9)
        lift = np.where(cosine > 0, 2 * side * cosine * np.sqrt((1 + np.abs(cosine)) / 2), 0)
        # Over the crossflow speed, since it is multiplied by the crossflow velocity below.
        each = -half * (self.growth * speed * lift / np.maximum(side, 1e-9) + self.drag_area * side)
        fx, fy = each * ux, each * uy
        end = self.nose_drag_area if velocity[2] > 0 else self.tail_drag_area
        force = np.array([fx.sum(), fy.sum(), -half * end * abs(velocity[2]) * velocity[2]])
        torque = np.array([-(self.z @ fy), self.z @ fx, 0.0])
        forces, torques = self._plates(half, velocity, omega, folds_rad)
        return force + forces.sum(0), torque + torques.sum(0)

    def flaps(
        self, density: float, velocity: Vector, omega: Vector, folds_rad: Sequence[float] | Vector
    ) -> Vector:
        """The torque of each flap alone, one a row."""
        return self._plates(density / 2, velocity, omega, folds_rad)[1]
