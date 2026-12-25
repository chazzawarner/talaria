from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .states import NS_PER_S

Array = NDArray[np.float64]


@dataclass(frozen=True)
class Trajectory:
    """K segments with thrust acceleration linear in time on each segment.

    `thrust_accel_start/end` hold the acceleration at both ends of every segment, so
    zero-order hold is start == end, and jumps at nodes are representable. Position and
    velocity between nodes follow exactly from r'' = g + a(t); log-mass is interpolated
    linearly, which is exact for zero-order hold. Extrapolation is an error.
    """

    epoch_ns: int
    time_s: Array  # (K+1,) starting at 0
    position_m: Array  # (K+1, 3)
    velocity_m_s: Array  # (K+1, 3)
    mass_kg: Array  # (K+1,)
    thrust_accel_start: Array  # (K, 3)
    thrust_accel_end: Array  # (K, 3)
    gravity_m_s2: Array  # (3,) the prediction model's value

    def __post_init__(self) -> None:
        k = len(self.time_s) - 1
        shapes = dict(
            time_s=(k + 1,),
            position_m=(k + 1, 3),
            velocity_m_s=(k + 1, 3),
            mass_kg=(k + 1,),
            thrust_accel_start=(k, 3),
            thrust_accel_end=(k, 3),
            gravity_m_s2=(3,),
        )
        for name, shape in shapes.items():
            array = np.array(getattr(self, name), dtype=float)
            if array.shape != shape or not np.all(np.isfinite(array)):
                raise ValueError(
                    f"{name}: expected finite array of shape {shape}, got {array.shape}"
                )
            array.flags.writeable = False
            object.__setattr__(self, name, array)
        if k < 1 or self.time_s[0] != 0 or np.any(np.diff(self.time_s) <= 0):
            raise ValueError("time_s must start at 0 and increase strictly")

    @property
    def duration_s(self) -> float:
        return float(self.time_s[-1])

    @property
    def end_ns(self) -> int:
        return self.epoch_ns + round(self.duration_s * NS_PER_S)

    def sample(self, t: float) -> tuple[Array, Array, float, Array]:
        """(position, velocity, mass, thrust acceleration) at t seconds after the epoch."""
        if not 0 <= t <= self.duration_s:
            raise ValueError(f"t={t} s is outside the trajectory [0, {self.duration_s}] s")
        k = min(int(np.searchsorted(self.time_s, t, side="right")) - 1, len(self.time_s) - 2)
        h, tau = self.time_s[k + 1] - self.time_s[k], t - self.time_s[k]
        a0 = self.thrust_accel_start[k]
        slope = (self.thrust_accel_end[k] - a0) / h
        net = self.gravity_m_s2 + a0
        v = self.velocity_m_s[k] + net * tau + slope * tau**2 / 2
        r = self.position_m[k] + self.velocity_m_s[k] * tau + net * tau**2 / 2 + slope * tau**3 / 6
        mass = self.mass_kg[k] * (self.mass_kg[k + 1] / self.mass_kg[k]) ** (tau / h)
        return r, v, float(mass), a0 + slope * tau

    def mean_thrust_accel(self, t0: float, t1: float) -> Array:
        """Exact mean of the thrust acceleration over [t0, t1]."""
        v0, v1 = self.sample(t0)[1], self.sample(t1)[1]
        return np.asarray((v1 - v0) / (t1 - t0) - self.gravity_m_s2)

    def dynamics_defect(self) -> tuple[float, float]:
        """Largest (position m, velocity m/s) mismatch between nodes and segment dynamics."""
        h = np.diff(self.time_s)[:, None]
        a0, a1, g = self.thrust_accel_start, self.thrust_accel_end, self.gravity_m_s2
        dv = self.velocity_m_s[:-1] + g * h + (a0 + a1) * h / 2 - self.velocity_m_s[1:]
        dr = (
            self.position_m[:-1]
            + self.velocity_m_s[:-1] * h
            + g * h**2 / 2
            + (2 * a0 + a1) * h**2 / 6
            - self.position_m[1:]
        )
        return float(np.abs(dr).max()), float(np.abs(dv).max())
