"""Checks on a guidance solution that do not trust the algorithm that produced it."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.integrate import solve_ivp
from talaria_contracts import InfeasibilityProof, PoweredDescentProblem, Trajectory

from .plant import derivative

SAMPLES_PER_SEGMENT = 20

# Declared numerical tolerances, in the units a reader can judge.
LENGTH_TOL_M = 1e-3
SPEED_TOL_M_S = 1e-3
THRUST_TOL_FRACTION = 1e-5  # of maximum thrust
MASS_TOL_KG = 1e-2
TILT_TOL_DEG = 1e-3
INFEASIBLE_BEYOND = 1e4  # largest scaled unknown a real solution could have, with room to spare


@dataclass(frozen=True)
class Check:
    name: str
    value: float
    limit: float
    unit: str

    @property
    def passed(self) -> bool:
        return bool(self.value <= self.limit)  # NaN fails

    def as_dict(self) -> dict[str, object]:
        return {**asdict(self), "passed": self.passed}


def constraint_checks(problem: PoweredDescentProblem, trajectory: Trajectory) -> list[Check]:
    """Worst violation of each constraint, sampled densely between nodes (<= 0 is satisfied)."""
    cap, limits, traj = problem.capability, problem.constraints, trajectory
    fractions = np.linspace(0, 1, SAMPLES_PER_SEGMENT, endpoint=False)
    rows, thrust = [], []
    for k in range(len(traj.time_s) - 1):
        h = traj.time_s[k + 1] - traj.time_s[k]
        for f in (*fractions, 1 - 1e-12):  # include the segment's own right-hand limit
            r, v, m, _ = traj.sample(traj.time_s[k] + f * h)
            a = (1 - f) * traj.thrust_accel_start[k] + f * traj.thrust_accel_end[k]
            rows.append((*(r - problem.target_position_m), *v))
            thrust.append(m * a)
    state, force = np.array(rows), np.array(thrust)
    magnitude = np.linalg.norm(force, axis=1)
    thrust_tol = THRUST_TOL_FRACTION * cap.max_thrust_n
    end_r = np.linalg.norm(traj.position_m[-1] - problem.target_position_m)
    end_v = np.linalg.norm(traj.velocity_m_s[-1] - problem.target_velocity_m_s)
    checks = [
        Check("plan: terminal position error", float(end_r), LENGTH_TOL_M, "m"),
        Check("plan: terminal velocity error", float(end_v), SPEED_TOL_M_S, "m/s"),
        Check(
            "plan: thrust above maximum", float(magnitude.max() - cap.max_thrust_n), thrust_tol, "N"
        ),
        Check(
            "plan: thrust below minimum", float(cap.min_thrust_n - magnitude.min()), thrust_tol, "N"
        ),
        Check(
            "plan: dry mass shortfall", float(cap.dry_mass_kg - traj.mass_kg[-1]), MASS_TOL_KG, "kg"
        ),
        Check("plan: depth below target plane", float(-state[:, 2].min()), LENGTH_TOL_M, "m"),
    ]
    if limits.glide_slope_half_angle_deg is not None:
        tan = np.tan(np.radians(limits.glide_slope_half_angle_deg))
        excess = np.linalg.norm(state[:, :2], axis=1) - tan * state[:, 2]
        checks.append(Check("plan: outside glide slope", float(excess.max()), LENGTH_TOL_M, "m"))
    if limits.max_speed_m_s is not None:
        excess = np.linalg.norm(state[:, 3:], axis=1) - limits.max_speed_m_s
        checks.append(Check("plan: overspeed", float(excess.max()), SPEED_TOL_M_S, "m/s"))
    if limits.max_tilt_deg is not None:
        on = magnitude > thrust_tol
        cosine = np.clip(force[on, 2] / magnitude[on], -1, 1)
        worst = float(np.degrees(np.arccos(cosine)).max()) if on.any() else 0.0
        checks.append(Check("plan: excess tilt", worst - limits.max_tilt_deg, TILT_TOL_DEG, "deg"))
    return checks


def infeasibility_checks(proof: InfeasibilityProof) -> list[Check]:
    """Whether the numbers a solver gave with "infeasible" prove it. Solves nothing.

    In exact arithmetic A'z would be zero. It is not quite, which leaves room only for solutions
    past some size. The problem is scaled so that a real one is of order one to a hundred.
    """
    z, b = proof.z, proof.b
    if not len(z) == len(b) == sum(size for _, size in proof.cones):
        return [Check("proof of infeasibility: its parts do not fit together", np.inf, 0.0, "")]
    residual = np.zeros(int(proof.columns.max()) + 1)
    np.add.at(residual, proof.columns.astype(int), proof.values * z[proof.rows.astype(int)])
    gain = -float(b @ z)
    room = float(np.abs(residual).sum()) * INFEASIBLE_BEYOND / gain if gain > 0 else np.inf
    outside, at = -np.inf, 0
    for kind, size in proof.cones:
        part, at = z[at : at + size], at + size
        if kind == "nonnegative" and size:
            outside = max(outside, float(-part.min()))
        elif kind == "second_order":
            outside = max(outside, float(np.linalg.norm(part[1:]) - part[0]))
        elif kind == "exponential":
            # The dual of {(x, y, z): y e^(x/y) <= z, y > 0}.
            u, v, w = part
            if u < 0:
                outside = max(outside, float(-u * np.exp(min(v / u - 1, 700.0)) - w))
            else:
                outside = max(outside, float(u), float(-v), float(-w))
        elif kind != "zero":
            outside = np.inf
    return [
        Check("proof of infeasibility: outside the dual cones", outside, 0.0, ""),
        Check("proof of infeasibility: room left for a solution", room, 1.0, ""),
    ]


def violations(problem: PoweredDescentProblem, trajectory: Trajectory) -> list[str]:
    return [
        f"{c.name} {c.value:.4g} {c.unit}"
        for c in constraint_checks(problem, trajectory)
        if not c.passed
    ]


def propagation_checks(problem: PoweredDescentProblem, trajectory: Trajectory) -> list[Check]:
    """Fly the planned force history open loop through the physical-variable dynamics.

    T(t) = m_plan(t) u(t), with mass depleted by the plant equations, not by the plan.
    """
    traj = trajectory
    y = np.concatenate(
        [problem.initial.position_m, problem.initial.velocity_m_s, [problem.initial.mass_kg]]
    )
    worst_r = worst_m = 0.0
    for k in range(len(traj.time_s) - 1):
        t0, t1 = traj.time_s[k], traj.time_s[k + 1]
        h, m0, ratio = t1 - t0, traj.mass_kg[k], traj.mass_kg[k + 1] / traj.mass_kg[k]
        a0, da = traj.thrust_accel_start[k], traj.thrust_accel_end[k] - traj.thrust_accel_start[k]

        def rhs(tau, state, h=h, m0=m0, ratio=ratio, a0=a0, da=da):  # type: ignore[no-untyped-def]
            force = m0 * ratio ** (tau / h) * (a0 + da * tau / h)
            return derivative(state, force, traj.gravity_m_s2, problem.capability.isp_s)

        y = solve_ivp(rhs, (0, h), y, method="DOP853", rtol=1e-11, atol=1e-11).y[:, -1]
        worst_r = max(worst_r, float(np.linalg.norm(y[:3] - traj.position_m[k + 1])))
        worst_m = max(worst_m, abs(float(y[6] - traj.mass_kg[k + 1])))
    return [
        Check(
            "propagated: terminal position error",
            float(np.linalg.norm(y[:3] - problem.target_position_m)),
            1e-2,
            "m",
        ),
        Check(
            "propagated: terminal velocity error",
            float(np.linalg.norm(y[3:6] - problem.target_velocity_m_s)),
            1e-2,
            "m/s",
        ),
        Check("propagated: worst position departure from plan", worst_r, 1e-2, "m"),
        Check("propagated: worst mass departure from plan", worst_m, MASS_TOL_KG, "kg"),
    ]
