"""Flight-side pieces of the slice: ideal navigation and a trajectory tracker."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from numpy.typing import NDArray
from talaria_contracts import (
    NS_PER_S,
    Capability,
    NavigationState,
    RelativeNavigation,
    RigidNavigation,
    RigidTruth,
    ThrustCommand,
    Trajectory,
    TruthState,
)

from .config import Control, Navigation
from .turning import cross

Vector = NDArray[np.float64]


def ideal_navigation(truth: TruthState) -> NavigationState:
    """The only sanctioned route from truth to flight software. Zero error, zero latency."""
    return NavigationState(
        truth.time_ns,
        truth.position_m,
        truth.velocity_m_s,
        truth.mass_kg,
        truth.frame,
        source="ideal",
    )


class Navigator:
    """Navigation with stated errors. It starts from `ideal_navigation`, like everything else in
    flight software, and never sees the truth itself. The same seed gives the same errors."""

    def __init__(self, errors: Navigation | None):
        self._errors = errors
        if errors:
            self._random = np.random.default_rng(errors.seed)
            self._bias = self._draw(errors.bias.position_m, errors.bias.velocity_m_s)

    def _draw(self, position: float, velocity: float) -> tuple[Vector, Vector]:
        return self._random.normal(0, position, 3), self._random.normal(0, velocity, 3)

    def read(self, exact: NavigationState) -> NavigationState:
        if not self._errors:
            return exact
        noise = self._draw(self._errors.noise.position_m, self._errors.noise.velocity_m_s)
        return replace(
            exact,
            position_m=exact.position_m + self._bias[0] + noise[0],
            velocity_m_s=exact.velocity_m_s + self._bias[1] + noise[1],
            source="simulated errors",
        )


def ideal_rigid_navigation(truth: RigidTruth) -> RigidNavigation:
    """The same, for a body with attitude."""
    return RigidNavigation(
        truth.time_ns,
        truth.position_m,
        truth.velocity_m_s,
        truth.quaternion,
        truth.omega_rad_s,
        truth.mass_kg,
        truth.frame,
        source="ideal",
    )


def lvlh(position_m: Vector, velocity_m_s: Vector) -> tuple[Vector, Vector]:
    """LVLH_ROTATING at a craft in orbit: its axes, one a row, and their turn rate, in ICRF."""
    r, v = position_m, velocity_m_s
    momentum = cross(r, v)
    down, across = -r / np.linalg.norm(r), -momentum / np.linalg.norm(momentum)
    return np.array([cross(across, down), across, down]), np.asarray(momentum / (r @ r))


def ideal_relative_navigation(chaser: RigidTruth, target: RigidTruth) -> RelativeNavigation:
    """The chaser as seen from the target, in LVLH_ROTATING, without error."""
    axes, turning = lvlh(target.position_m, target.velocity_m_s)
    apart = chaser.position_m - target.position_m
    seen = chaser.velocity_m_s - target.velocity_m_s - cross(turning, apart)
    return RelativeNavigation(chaser.time_ns, axes @ apart, axes @ seen, source="ideal")


class Tracker:
    """Feedforward of the reference thrust acceleration plus PID feedback on the error.

    Integral action matters more than it looks: a steady offset of h metres below the
    reference becomes contact at about sqrt(2 a h), so 1 m low at 10 m/s^2 is a 4.5 m/s
    crash. The three closed-loop poles are placed together at `bandwidth_rad_s`.
    """

    def __init__(self, reference: Trajectory, limits: Capability, config: Control):
        self._reference, self._limits = reference, limits
        w = config.bandwidth_rad_s
        self._kp, self._kd, self._ki = 3 * w**2, 3 * w, w**3
        self._integral = np.zeros(3)

    def follow(self, reference: Trajectory) -> None:
        """Take up another plan. What has been learnt about steady errors is kept."""
        self._reference = reference

    def command(self, nav: NavigationState, until_ns: int) -> ThrustCommand:
        ref = self._reference
        t0 = (nav.time_ns - ref.epoch_ns) / NS_PER_S
        # Rounding to ns can overshoot the end by < 1 ns; anything more is an error in sample().
        t1 = (until_ns - ref.epoch_ns) / NS_PER_S
        if 0 < t1 - ref.duration_s < 2e-9:
            t1 = ref.duration_s
        r, v, _, _ = ref.sample(t0)
        error = r - nav.position_m
        accel = (
            ref.mean_thrust_accel(t0, t1)
            + self._kp * error
            + self._kd * (v - nav.velocity_m_s)
            + self._ki * self._integral
        )
        # Hold a force, not an acceleration: use the mass expected mid-interval.
        flow = nav.mass_kg * np.linalg.norm(accel) * self._limits.mass_flow_per_newton
        force = accel * (nav.mass_kg - flow * (t1 - t0) / 2)
        magnitude = float(np.linalg.norm(force))
        allowed = float(np.clip(magnitude, self._limits.min_thrust_n, self._limits.max_thrust_n))
        if magnitude > 0:
            force *= allowed / magnitude
        if allowed == magnitude:  # anti-windup: do not integrate while saturated
            self._integral += error * (t1 - t0)
        return ThrustCommand(force, nav.time_ns, until_ns, nav.frame)
