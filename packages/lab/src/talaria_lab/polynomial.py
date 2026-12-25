"""Baseline: linear total-acceleration profile meeting both terminal conditions.

Closed form and constraint-blind, so the finished path is checked against the problem and
refused if it breaks a constraint.
"""

from __future__ import annotations

import time

import numpy as np
from talaria_contracts import (
    NS_PER_S,
    FlatGravityPointMass,
    GuidanceSolution,
    GuidanceStatus,
    PoweredDescentProblem,
    SolverDiagnostics,
    Trajectory,
)

from .verification import violations


class PolynomialGuidance:
    def __init__(
        self,
        intervals: int = 100,
        replan_every_s: float | None = None,
        replan_min_to_go_s: float = 1.0,
    ):
        """With `replan_every_s` it plans again in flight, once each plan is that old."""
        if replan_every_s is not None and replan_every_s <= 0 or replan_min_to_go_s <= 0:
            raise ValueError("replan_every_s and replan_min_to_go_s must be positive")
        self.intervals, self.replan_every_s = intervals, replan_every_s
        self.replan_min_to_go_s = replan_min_to_go_s

    def update(self, problem: PoweredDescentProblem, plan: Trajectory) -> GuidanceSolution | None:
        """A plan from where the craft is now. It takes microseconds, so it can start at once."""
        age_ns = problem.initial.time_ns - plan.epoch_ns
        if (
            self.replan_every_s is None
            or age_ns < round(self.replan_every_s * NS_PER_S)
            or problem.final_time_s < self.replan_min_to_go_s
        ):
            return None
        return self.solve(problem)

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        if not isinstance(problem.prediction, FlatGravityPointMass):
            raise TypeError(f"unsupported prediction model {type(problem.prediction).__name__}")
        started = time.perf_counter()
        p, tf, g = problem, problem.final_time_s, problem.prediction.gravity_m_s2
        r0, v0 = p.initial.position_m, p.initial.velocity_m_s
        dv = p.target_velocity_m_s - v0
        dr = p.target_position_m - r0 - v0 * tf
        c1 = 12 / tf**3 * (dv * tf / 2 - dr)
        c0 = dv / tf - c1 * tf / 2

        t = np.linspace(0, tf, self.intervals + 1)[:, None]
        thrust = c0 + c1 * t - g
        mid = c0 + c1 * (t[:-1] + t[1:]) / 2 - g
        norm, norm_mid = np.linalg.norm(thrust, axis=1), np.linalg.norm(mid, axis=1)
        delta_v = np.diff(t[:, 0]) * (norm[:-1] + 4 * norm_mid + norm[1:]) / 6  # Simpson
        exponent = np.concatenate([[0], np.cumsum(delta_v)]) * p.capability.mass_flow_per_newton
        trajectory = Trajectory(
            p.initial.time_ns,
            t[:, 0],
            r0 + v0 * t + c0 * t**2 / 2 + c1 * t**3 / 6,
            v0 + c0 * t + c1 * t**2 / 2,
            p.initial.mass_kg * np.exp(-exponent),
            thrust[:-1],
            thrust[1:],
            g,
        )
        broken = violations(problem, trajectory)
        metrics = {"fuel_kg": p.initial.mass_kg - float(trajectory.mass_kg[-1])}
        diagnostics = SolverDiagnostics(
            "closed-form", "", 0, time.perf_counter() - started, metrics, "; ".join(broken)
        )
        if broken:
            return GuidanceSolution(GuidanceStatus.CONSTRAINT_VIOLATION, diagnostics)
        return GuidanceSolution(GuidanceStatus.SOLVED, diagnostics, trajectory)
