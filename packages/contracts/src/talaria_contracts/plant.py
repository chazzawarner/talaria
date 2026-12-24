"""What the simulation of a point mass accepts and returns."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from .states import MARS_LOCAL_ENU, TruthState, Vector, _require, _vector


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
