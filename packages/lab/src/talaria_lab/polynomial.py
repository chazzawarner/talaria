"""Baseline: linear total-acceleration profile meeting both terminal conditions.

Closed form and constraint-blind, so the finished path is checked against the problem and
refused if it breaks a constraint.
"""

from __future__ import annotations

import time

import numpy as np
from talaria_contracts import (
    FlatGravityPointMass,
    GuidanceSolution,
    GuidanceStatus,
    PoweredDescentProblem,
    SolverDiagnostics,
    Trajectory,
)

from .verification import violations


class PolynomialGuidance:
    def __init__(self, intervals: int = 100):
        self.intervals = intervals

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
