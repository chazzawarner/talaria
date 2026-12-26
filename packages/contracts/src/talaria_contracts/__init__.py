"""Interface contracts. SI units throughout; angles in degrees only where named `_deg`.

Frames: MARS_LOCAL_ENU is a flat, non-rotating Cartesian frame (x east, y north, z up)
with its origin on the surface, treated as inertial. `docs/frames.md` defines every frame.

Time: simulation time is integer nanoseconds from the run epoch. Trajectory-internal time
is float seconds from the trajectory's own epoch.
"""

from __future__ import annotations

from .attitude import (
    AttitudeConstraints,
    AttitudeDescentProblem,
    AttitudeGuidance,
    AttitudeSolution,
    RigidCapability,
    RigidTrajectory,
)
from .guidance import (
    Capability,
    FlatGravityPointMass,
    GuidanceAlgorithm,
    GuidanceSolution,
    GuidanceStatus,
    InfeasibilityProof,
    InFlightGuidance,
    PathConstraints,
    PoweredDescentProblem,
    SolverDiagnostics,
)
from .plant import (
    AdvanceResult,
    CommandRejected,
    PlantEvent,
    SimulationBackend,
    ThrustCommand,
)
from .rendezvous import (
    ImpulsePlan,
    ImpulsiveGuidance,
    RelativeNavigation,
    RendezvousProblem,
    RendezvousSolution,
)
from .states import (
    EARTH_SITE_ENU,
    ICRF,
    LVLH_ROTATING,
    MARS_LOCAL_ENU,
    MOON_SITE_ENU,
    NS_PER_S,
    STANDARD_GRAVITY_M_S2,
    TARGET_START_INERTIAL,
    NavigationState,
    RigidNavigation,
    RigidTruth,
    TruthState,
)
from .trajectory import (
    Trajectory,
)

__all__ = [
    "AdvanceResult",
    "AttitudeConstraints",
    "AttitudeDescentProblem",
    "AttitudeGuidance",
    "AttitudeSolution",
    "Capability",
    "CommandRejected",
    "EARTH_SITE_ENU",
    "FlatGravityPointMass",
    "GuidanceAlgorithm",
    "GuidanceSolution",
    "GuidanceStatus",
    "ICRF",
    "ImpulsePlan",
    "ImpulsiveGuidance",
    "InFlightGuidance",
    "InfeasibilityProof",
    "LVLH_ROTATING",
    "MARS_LOCAL_ENU",
    "MOON_SITE_ENU",
    "NS_PER_S",
    "NavigationState",
    "PathConstraints",
    "PlantEvent",
    "PoweredDescentProblem",
    "RelativeNavigation",
    "RendezvousProblem",
    "RendezvousSolution",
    "RigidCapability",
    "RigidNavigation",
    "RigidTrajectory",
    "RigidTruth",
    "STANDARD_GRAVITY_M_S2",
    "SimulationBackend",
    "SolverDiagnostics",
    "TARGET_START_INERTIAL",
    "ThrustCommand",
    "Trajectory",
    "TruthState",
]
