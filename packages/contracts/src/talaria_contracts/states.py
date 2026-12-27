"""Frames, units and vehicle states. Every frame is defined in `docs/frames.md`."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

MARS_LOCAL_ENU = "mars_local_enu"
MOON_SITE_ENU = "moon_site_enu"  # turns with the Moon
EARTH_SITE_ENU = "earth_site_enu"  # turns with the Earth
TARGET_START_INERTIAL = "target_start_inertial"
ICRF = "ICRF"  # centred on the planet the scenario names
LVLH_ROTATING = "LVLH_ROTATING"  # for relative states only
FRAMES = (MARS_LOCAL_ENU, MOON_SITE_ENU, EARTH_SITE_ENU, TARGET_START_INERTIAL, ICRF)
STANDARD_GRAVITY_M_S2 = 9.80665
NS_PER_S = 1_000_000_000
Vector = NDArray[np.float64]


def _vector(value: ArrayLike, name: str) -> Vector:
    array = np.array(value, dtype=float)
    # Plain floats: this runs several times a step, and numpy is slow on three numbers.
    if array.shape != (3,) or not all(abs(v) < np.inf for v in array.tolist()):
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
            q.shape == (4,) and abs(sum(v * v for v in q.tolist()) ** 0.5 - 1) < 1e-6,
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
