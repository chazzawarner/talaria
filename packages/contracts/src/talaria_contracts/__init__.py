"""Interface contracts. SI units throughout; angles in degrees only where named `_deg`.

Frame: MARS_LOCAL_ENU is a flat, non-rotating Cartesian frame (x east, y north, z up)
with its origin on the surface. It is treated as inertial. FREE_SPACE is inertial axes with no
gravity, for bodies near each other over times short against an orbit.

Time: simulation time is integer nanoseconds from the run epoch. Trajectory-internal time
is float seconds from the trajectory's own epoch.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .trajectory import Trajectory

__all__ = [
    "MARS_LOCAL_ENU",
    "NS_PER_S",
    "FREE_SPACE",
    "STANDARD_GRAVITY_M_S2",
    "AdvanceResult",
    "Capability",
    "CommandRejected",
    "FlatGravityPointMass",
    "GuidanceAlgorithm",
    "GuidanceSolution",
    "GuidanceStatus",
    "NavigationState",
    "PathConstraints",
    "PlantEvent",
    "PoweredDescentProblem",
    "RigidNavigation",
    "RigidTruth",
    "SimulationBackend",
    "SolverDiagnostics",
    "ThrustCommand",
    "Trajectory",
    "TruthState",
]

MARS_LOCAL_ENU = "mars_local_enu"
FREE_SPACE = "free_space"
FRAMES = (MARS_LOCAL_ENU, FREE_SPACE)
STANDARD_GRAVITY_M_S2 = 9.80665
NS_PER_S = 1_000_000_000
Vector = NDArray[np.float64]


def _vector(value: ArrayLike, name: str) -> Vector:
    array = np.array(value, dtype=float)
    if array.shape != (3,) or not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must be three finite numbers, got {value!r}")
    array.flags.writeable = False
    return array


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class _PointMassState:
    time_ns: int
    position_m: Vector
    velocity_m_s: Vector
    mass_kg: float
    frame: str = MARS_LOCAL_ENU

    def __post_init__(self) -> None:
        object.__setattr__(self, "position_m", _vector(self.position_m, "position_m"))
        object.__setattr__(self, "velocity_m_s", _vector(self.velocity_m_s, "velocity_m_s"))
        _require(self.frame == MARS_LOCAL_ENU, f"unsupported frame {self.frame!r}")
        _require(self.mass_kg > 0, "mass_kg must be positive")


@dataclass(frozen=True)
class TruthState(_PointMassState):
    """What the plant is actually doing. Must not reach guidance or control."""


@dataclass(frozen=True)
class NavigationState(_PointMassState):
    """What flight software believes. Deliberately not a TruthState."""

    source: str = "unspecified"


@dataclass(frozen=True)
class _RigidState:
    time_ns: int
    position_m: Vector  # of the body's own origin
    velocity_m_s: Vector
    quaternion: Vector  # body to world, scalar first
    omega_rad_s: Vector  # in body axes
    mass_kg: float
    frame: str = MARS_LOCAL_ENU

    def __post_init__(self) -> None:
        for name in ("position_m", "velocity_m_s", "omega_rad_s"):
            object.__setattr__(self, name, _vector(getattr(self, name), name))
        q = np.array(self.quaternion, dtype=float)
        _require(
            q.shape == (4,) and abs(float(np.linalg.norm(q)) - 1) < 1e-6,
            "quaternion must be four numbers of unit length",
        )
        q.flags.writeable = False
        object.__setattr__(self, "quaternion", q)
        _require(self.frame in FRAMES, f"unsupported frame {self.frame!r}")
        _require(self.mass_kg > 0, "mass_kg must be positive")


@dataclass(frozen=True)
class RigidTruth(_RigidState):
    """What a body with attitude is actually doing. Must not reach flight software."""


@dataclass(frozen=True)
class RigidNavigation(_RigidState):
    """What flight software believes about a body with attitude."""

    source: str = "unspecified"


@dataclass(frozen=True)
class Capability:
    """What guidance may assume the vehicle can do; already includes any reserved margin."""

    dry_mass_kg: float
    min_thrust_n: float
    max_thrust_n: float
    isp_s: float

    def __post_init__(self) -> None:
        _require(self.dry_mass_kg > 0 and self.isp_s > 0, "dry mass and Isp must be positive")
        _require(0 <= self.min_thrust_n < self.max_thrust_n, "need 0 <= min_thrust < max_thrust")

    @property
    def mass_flow_per_newton(self) -> float:
        """alpha = 1/(Isp g0), kg/s per N (equivalently s/m)."""
        return 1.0 / (self.isp_s * STANDARD_GRAVITY_M_S2)


@dataclass(frozen=True)
class FlatGravityPointMass:
    """Prediction model: r' = v, v' = g + T/m, m' = -alpha |T|. No atmosphere, no rotation."""

    gravity_m_s2: Vector

    def __post_init__(self) -> None:
        object.__setattr__(self, "gravity_m_s2", _vector(self.gravity_m_s2, "gravity_m_s2"))
        _require(self.gravity_m_s2[2] < 0, "gravity must point down (-z)")


@dataclass(frozen=True)
class PathConstraints:
    """Glide slope: |r_xy - target_xy| <= tan(half_angle) (r_z - target_z), angle from vertical.
    Tilt: angle between thrust and +z."""

    glide_slope_half_angle_deg: float | None = None
    max_speed_m_s: float | None = None
    max_tilt_deg: float | None = None

    def __post_init__(self) -> None:
        g, s, t = self.glide_slope_half_angle_deg, self.max_speed_m_s, self.max_tilt_deg
        _require(g is None or 0 < g < 90, "glide slope half-angle must be in (0, 90) deg")
        _require(s is None or s > 0, "max speed must be positive")
        _require(t is None or 0 < t <= 180, "max tilt must be in (0, 180] deg")


@dataclass(frozen=True)
class PoweredDescentProblem:
    """The mathematical problem. Says nothing about how, or with what solver, it is solved."""

    initial: NavigationState
    target_position_m: Vector
    target_velocity_m_s: Vector
    final_time_s: float
    capability: Capability
    prediction: FlatGravityPointMass
    constraints: PathConstraints = field(default_factory=PathConstraints)

    def __post_init__(self) -> None:
        for name in ("target_position_m", "target_velocity_m_s"):
            object.__setattr__(self, name, _vector(getattr(self, name), name))
        _require(
            np.isfinite(self.final_time_s) and self.final_time_s > 0, "final_time_s must be > 0"
        )
        _require(self.initial.mass_kg > self.capability.dry_mass_kg, "no propellant available")


class GuidanceStatus(StrEnum):
    SOLVED = "solved"
    INFEASIBLE = "infeasible"  # certified: no trajectory exists for this transcription
    CONSTRAINT_VIOLATION = "constraint_violation"  # method found a path but it breaks the problem
    RELAXATION_NOT_TIGHT = "relaxation_not_tight"
    TIME_LIMIT = "time_limit"
    NUMERICAL_FAILURE = "numerical_failure"


@dataclass(frozen=True)
class SolverDiagnostics:
    solver: str
    solver_status: str = ""
    iterations: int = 0
    solve_time_s: float = 0.0
    metrics: Mapping[str, float] = field(default_factory=dict)
    message: str = ""


@dataclass(frozen=True)
class GuidanceSolution:
    status: GuidanceStatus
    diagnostics: SolverDiagnostics
    trajectory: Trajectory | None = None

    def __post_init__(self) -> None:
        _require(
            (self.trajectory is not None) == (self.status is GuidanceStatus.SOLVED),
            "a trajectory is present exactly when status is SOLVED",
        )


@runtime_checkable
class GuidanceAlgorithm(Protocol):
    """Constructed with its own keyword configuration; solve() is a pure function."""

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution: ...


@dataclass(frozen=True)
class ThrustCommand:
    """Constant force over [valid_from_ns, expires_ns). Zero force means engine off."""

    force_n: Vector
    valid_from_ns: int
    expires_ns: int
    frame: str = MARS_LOCAL_ENU

    def __post_init__(self) -> None:
        object.__setattr__(self, "force_n", _vector(self.force_n, "force_n"))
        _require(self.frame == MARS_LOCAL_ENU, f"unsupported frame {self.frame!r}")
        _require(self.valid_from_ns < self.expires_ns, "command validity interval is empty")


class CommandRejected(RuntimeError):
    """The plant was asked to fly a command outside its validity interval."""


class PlantEvent(StrEnum):
    NONE = "none"
    GROUND_CONTACT = "ground_contact"
    PROPELLANT_EXHAUSTED = "propellant_exhausted"


@dataclass(frozen=True)
class AdvanceResult:
    state: TruthState
    applied_force_n: Vector
    saturated: bool
    event: PlantEvent


class SimulationBackend(Protocol):
    """Owns truth. advance() integrates to `until_ns` or to the first terminal event."""

    def reset(self, state: TruthState) -> None: ...

    def advance(self, command: ThrustCommand, until_ns: int) -> AdvanceResult: ...

    def describe(self) -> dict[str, Any]: ...
