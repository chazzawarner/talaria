"""A landing site on a turning Moon: its frame, and the map flight software steers on.

`docs/frames.md` defines both frames. The Moon is a sphere with a point mass at its centre.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .turning import cross

Vector = NDArray[np.float64]
SPIN_RAD_S = 2.6616995e-6  # once in 27.321661 days


@dataclass(frozen=True)
class OnMap:
    """East and north along the surface, and height above it, with their rates."""

    position_m: Vector
    velocity_m_s: Vector
    axes: Vector  # columns: east, north and up where the craft is, in site axes
    # Rate of change of the velocity above with nothing pushing, and what one m/s^2 of push does.
    drift_m_s2: Vector
    scale: Vector


@dataclass(frozen=True)
class Site:
    latitude_deg: float
    radius_m: float  # of the ground at the site, from the Moon's centre
    mu_m3_s2: float

    @property
    def gravity_m_s2(self) -> float:
        """What a scale at the site would read: gravity, less the little the turning takes off."""
        off = SPIN_RAD_S**2 * self.radius_m * math.cos(math.radians(self.latitude_deg)) ** 2
        return self.mu_m3_s2 / self.radius_m**2 - off

    @property
    def _spin(self) -> Vector:  # in site axes
        phi = math.radians(self.latitude_deg)
        return np.array([0.0, SPIN_RAD_S * math.cos(phi), SPIN_RAD_S * math.sin(phi)])

    def axes(self, time_s: float) -> Vector:
        """Columns: the site's east, north and up in ICRF."""
        phi, turn = math.radians(self.latitude_deg), SPIN_RAD_S * time_s
        (cp, sp), (ct, st) = (math.cos(phi), math.sin(phi)), (math.cos(turn), math.sin(turn))
        return np.array([[-st, -sp * ct, cp * ct], [ct, -sp * st, cp * st], [0.0, cp, sp]])

    def to_icrf(
        self, position_m: Vector, velocity_m_s: Vector, time_s: float
    ) -> tuple[Vector, Vector]:
        axes, out = self.axes(time_s), position_m + [0.0, 0.0, self.radius_m]
        return axes @ out, axes @ (velocity_m_s + cross(self._spin, out))

    def from_icrf(
        self, position_m: Vector, velocity_m_s: Vector, time_s: float
    ) -> tuple[Vector, Vector]:
        axes = self.axes(time_s)
        out = axes.T @ position_m
        return out - [0.0, 0.0, self.radius_m], axes.T @ velocity_m_s - cross(self._spin, out)

    def rate_in_site(
        self, omega_body_rad_s: Vector, body_to_site: Vector, sign: int = -1
    ) -> Vector:
        """Takes the Moon's own turning out of a body's rates, or with sign 1 puts it back."""
        return omega_body_rad_s + sign * (body_to_site.T @ self._spin)

    def on_map(self, position_m: Vector, velocity_m_s: Vector) -> OnMap:
        x, y, z = out = position_m + np.array([0.0, 0.0, self.radius_m])
        rho, level = float(np.linalg.norm(out)), math.hypot(x, z)
        lon, lat = math.atan2(x, z), math.atan2(y, level)
        up = out / rho
        east = np.array([z / level, 0.0, -x / level])
        axes = np.column_stack([east, cross(up, east), up])
        ve, vn, vu = axes.T @ velocity_m_s
        fall = axes.T @ (-2 * cross(self._spin, velocity_m_s)
                         - cross(self._spin, cross(self._spin, out)))  # fmt: skip
        fall[2] -= self.mu_m3_s2 / rho**2
        tan = math.tan(lat)
        drift = fall + np.array(
            [ve * (vn * tan - vu) / rho, -(vn * vu + ve**2 * tan) / rho, (ve**2 + vn**2) / rho]
        )
        # From speeds on the ground track to rates of the map's own coordinates.
        shrink = self.radius_m / rho
        scale = np.array([shrink / math.cos(lat), shrink, 1.0])
        rates = scale * [ve, vn, vu]
        turn = np.array([rates[0] * (vn * tan - vu) / rho, -rates[1] * vu / rho, 0.0])
        return OnMap(
            np.array([self.radius_m * lon, self.radius_m * lat, rho - self.radius_m]),
            rates,
            axes,
            scale * drift + turn,
            scale,
        )
