"""Landing a point mass: the problem, and what a guidance algorithm returns."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, runtime_checkable

import numpy as np

from .states import STANDARD_GRAVITY_M_S2, NavigationState, Vector, _require, _vector
from .trajectory import Array, Trajectory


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
class InfeasibilityProof:
    """Why no solution exists, in a form anyone can check without solving anything.

    The solver was asked for x with s = b - A x, and s in a product of cones. It claims that `z`,
    which lies in the dual cones, has A'z = 0 and b'z < 0. Any x would then give 0 <= z's = b'z < 0.
    `A` is given by its non-zero entries.
    """

    rows: Array
    columns: Array
    values: Array
    b: Array
    # In order down the rows: ("zero" | "nonnegative" | "second_order" | "exponential", size).
    cones: tuple[tuple[str, int], ...]
    z: Array


@dataclass(frozen=True)
class GuidanceSolution:
    status: GuidanceStatus
    diagnostics: SolverDiagnostics
    trajectory: Trajectory | None = None
    proof: InfeasibilityProof | None = None  # may come with INFEASIBLE

    def __post_init__(self) -> None:
        _require(
            self.proof is None or self.status is GuidanceStatus.INFEASIBLE,
            "a proof of infeasibility needs that status",
        )
        _require(
            (self.trajectory is not None) == (self.status is GuidanceStatus.SOLVED),
            "a trajectory is present exactly when status is SOLVED",
        )


@runtime_checkable
class GuidanceAlgorithm(Protocol):
    """Constructed with its own keyword configuration; solve() is a pure function."""

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution: ...


@runtime_checkable
class InFlightGuidance(GuidanceAlgorithm, Protocol):
    """Guidance that may change its plan in flight. When, why and how is up to it.

    `update` is called once a control period with the problem as it now stands: from where
    navigation says the craft is, with the time left on `plan`, the one being flown. It returns
    None to carry on. A new plan's `epoch_ns` is when it takes over, now or later, and the plan may
    end whenever it likes. A fresh object is made for each flight, so `update` may keep notes.
    """

    def update(
        self, problem: PoweredDescentProblem, plan: Trajectory
    ) -> GuidanceSolution | None: ...
