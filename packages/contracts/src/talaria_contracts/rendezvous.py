"""Meeting a target in circular orbit with a few instant changes of velocity."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray

from .guidance import GuidanceStatus, SolverDiagnostics
from .states import LVLH_ROTATING, Vector, _require, _vector

Array = NDArray[np.float64]


@dataclass(frozen=True)
class RelativeNavigation:
    """What flight software believes about a craft's motion past its target.

    The origin is the target. The velocity is the one seen from the turning frame.
    """

    time_ns: int
    position_m: Vector
    velocity_m_s: Vector
    frame: str = LVLH_ROTATING
    source: str = "unspecified"

    def __post_init__(self) -> None:
        for name in ("position_m", "velocity_m_s"):
            object.__setattr__(self, name, _vector(getattr(self, name), name))
        _require(self.frame == LVLH_ROTATING, f"unsupported frame {self.frame!r}")


@dataclass(frozen=True)
class RendezvousProblem:
    """Reach a state relative to the target at a set time on the least fuel.

    Fuel is the sum of the absolute components of every burn, as for thrusters along each axis.
    """

    initial: RelativeNavigation
    final_position_m: Array
    final_velocity_m_s: Array
    mean_motion_rad_s: float
    duration_s: float

    def __post_init__(self) -> None:
        for name in ("final_position_m", "final_velocity_m_s"):
            object.__setattr__(self, name, _vector(getattr(self, name), name))
        for name in ("mean_motion_rad_s", "duration_s"):
            value = getattr(self, name)
            _require(np.isfinite(value) and value > 0, f"{name} must be positive")


@dataclass(frozen=True)
class ImpulsePlan:
    """Burns, and the evidence that no cheaper set exists.

    `costate` is how fast the cost would grow with each component of the final position (1/s) and
    velocity. Any costate gives a lower bound on fuel, right or wrong, so it can be checked without
    trusting whoever supplied it.
    """

    time_s: Array  # (K,), increasing
    delta_v_m_s: Array  # (K, 3)
    costate: Array  # (6,)

    def __post_init__(self) -> None:
        k = len(self.time_s)
        for name, shape in dict(time_s=(k,), delta_v_m_s=(k, 3), costate=(6,)).items():
            array = np.array(getattr(self, name), dtype=float)
            _require(
                array.shape == shape and bool(np.all(np.isfinite(array))),
                f"{name}: expected finite array of shape {shape}, got {array.shape}",
            )
            array.flags.writeable = False
            object.__setattr__(self, name, array)
        _require(bool(np.all(np.diff(self.time_s) > 0)), "time_s must increase strictly")

    @property
    def fuel_m_s(self) -> float:
        return float(np.abs(self.delta_v_m_s).sum())


@dataclass(frozen=True)
class RendezvousSolution:
    status: GuidanceStatus
    diagnostics: SolverDiagnostics
    plan: ImpulsePlan | None = None

    def __post_init__(self) -> None:
        _require(
            (self.plan is not None) == (self.status is GuidanceStatus.SOLVED),
            "a plan is present exactly when status is SOLVED",
        )


@runtime_checkable
class ImpulsiveGuidance(Protocol):
    """Constructed with its own keyword configuration; solve() is a pure function."""

    def solve(self, problem: RendezvousProblem) -> RendezvousSolution: ...
