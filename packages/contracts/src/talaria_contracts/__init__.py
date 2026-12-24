"""Interface contracts. SI units throughout; angles in degrees only where named `_deg`.

Frame: MARS_LOCAL_ENU is a flat, non-rotating Cartesian frame (x east, y north, z up)
with its origin on the surface. It is treated as inertial. FREE_SPACE is inertial axes with no
gravity, for bodies near each other over times short against an orbit.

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
from .states import (
    FREE_SPACE,
    MARS_LOCAL_ENU,
    NS_PER_S,
    STANDARD_GRAVITY_M_S2,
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
    "FREE_SPACE",
    "FlatGravityPointMass",
    "GuidanceAlgorithm",
    "GuidanceSolution",
    "GuidanceStatus",
    "MARS_LOCAL_ENU",
    "NS_PER_S",
    "NavigationState",
    "PathConstraints",
    "PlantEvent",
    "PoweredDescentProblem",
    "RigidCapability",
    "RigidNavigation",
    "RigidTrajectory",
    "RigidTruth",
    "STANDARD_GRAVITY_M_S2",
    "SimulationBackend",
    "SolverDiagnostics",
    "ThrustCommand",
    "Trajectory",
    "TruthState",
]
