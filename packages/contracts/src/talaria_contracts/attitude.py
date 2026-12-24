"""Landing with attitude: a rigid lander with a swinging engine, planned in full."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .guidance import GuidanceStatus, SolverDiagnostics
from .states import STANDARD_GRAVITY_M_S2, RigidNavigation, _require, _vector

Array = NDArray[np.float64]


@dataclass(frozen=True)
class RigidCapability:
    """What guidance may assume of a lander with one gimballed engine. Its inertia is constant."""

    dry_mass_kg: float
    min_thrust_n: float
    max_thrust_n: float
    isp_s: float
    max_gimbal_deg: float  # between the thrust and the body's z axis
    inertia_kg_m2: Array  # about the body's axes
    engine_m: Array  # from the centre of mass to where the thrust acts, body axes

    def __post_init__(self) -> None:
        for name in ("inertia_kg_m2", "engine_m"):
            object.__setattr__(self, name, _vector(getattr(self, name), name))
        _require(self.dry_mass_kg > 0 and self.isp_s > 0, "dry mass and Isp must be positive")
        _require(0 < self.min_thrust_n < self.max_thrust_n, "need 0 < min_thrust < max_thrust")
        _require(0 < self.max_gimbal_deg < 90, "gimbal limit must be in (0, 90) deg")
        _require(bool(np.all(self.inertia_kg_m2 > 0)), "inertia must be positive")
        _require(self.engine_m[2] < 0, "the engine must be below the centre of mass")

    @property
    def mass_flow_per_newton(self) -> float:
        return 1.0 / (self.isp_s * STANDARD_GRAVITY_M_S2)


@dataclass(frozen=True)
class AttitudeConstraints:
    """Glide slope as for PathConstraints. Tilt: between the body's z axis and straight up."""

    glide_slope_half_angle_deg: float | None = None
    max_tilt_deg: float | None = None
    max_rate_deg_s: float | None = None

    def __post_init__(self) -> None:
        g, t, r = self.glide_slope_half_angle_deg, self.max_tilt_deg, self.max_rate_deg_s
        _require(g is None or 0 < g < 90, "glide slope half-angle must be in (0, 90) deg")
        _require(t is None or 0 < t < 180, "max tilt must be in (0, 180) deg")
        _require(r is None or r > 0, "max rate must be positive")


@dataclass(frozen=True)
class AttitudeDescentProblem:
    """Land upright, not turning, in the least time, with the thrust along the body's axis at the
    end. Heading at the end is zero."""

    initial: RigidNavigation
    attitude_free: bool  # whether guidance may choose the initial attitude
    target_position_m: Array
    target_velocity_m_s: Array
    gravity_m_s2: Array
    capability: RigidCapability
    constraints: AttitudeConstraints = field(default_factory=AttitudeConstraints)

    def __post_init__(self) -> None:
        for name in ("target_position_m", "target_velocity_m_s", "gravity_m_s2"):
            object.__setattr__(self, name, _vector(getattr(self, name), name))
        _require(self.gravity_m_s2[2] < 0, "gravity must point down (-z)")
        _require(self.initial.mass_kg > self.capability.dry_mass_kg, "no propellant available")


@dataclass(frozen=True)
class RigidTrajectory:
    """States at nodes, and thrust in body axes that is linear in time between them.

    The states between nodes are whatever the dynamics give: no interpolation is offered.
    """

    time_s: Array  # (K,) from 0
    position_m: Array  # (K, 3)
    velocity_m_s: Array  # (K, 3)
    quaternion: Array  # (K, 4), body to world, scalar first
    omega_rad_s: Array  # (K, 3), body axes
    mass_kg: Array  # (K,)
    thrust_n: Array  # (K, 3), body axes

    def __post_init__(self) -> None:
        k = len(self.time_s)
        shapes: dict[str, tuple[int, ...]] = dict(
            time_s=(k,),
            position_m=(k, 3),
            velocity_m_s=(k, 3),
            quaternion=(k, 4),
            omega_rad_s=(k, 3),
            mass_kg=(k,),
            thrust_n=(k, 3),
        )
        for name, shape in shapes.items():
            array = np.array(getattr(self, name), dtype=float)
            _require(
                array.shape == shape and bool(np.all(np.isfinite(array))),
                f"{name}: expected finite array of shape {shape}, got {array.shape}",
            )
            array.flags.writeable = False
            object.__setattr__(self, name, array)
        _require(
            k > 1 and self.time_s[0] == 0 and bool(np.all(np.diff(self.time_s) > 0)),
            "time_s must start at 0 and increase strictly",
        )

    @property
    def duration_s(self) -> float:
        return float(self.time_s[-1])

    def thrust(self, t: ArrayLike) -> Array:
        """Body-axis thrust at a time, or at each of several."""
        times = np.asarray(t, dtype=float)
        if np.any(times < 0) or np.any(times > self.duration_s):
            raise ValueError(f"time outside the trajectory [0, {self.duration_s}] s")
        return np.stack([np.interp(times, self.time_s, c) for c in self.thrust_n.T], axis=-1)


@dataclass(frozen=True)
class AttitudeSolution:
    status: GuidanceStatus
    diagnostics: SolverDiagnostics
    trajectory: RigidTrajectory | None = None

    def __post_init__(self) -> None:
        _require(
            (self.trajectory is not None) == (self.status is GuidanceStatus.SOLVED),
            "a trajectory is present exactly when status is SOLVED",
        )


@runtime_checkable
class AttitudeGuidance(Protocol):
    """Constructed with its own keyword configuration; solve() is a pure function."""

    def solve(self, problem: AttitudeDescentProblem) -> AttitudeSolution: ...
