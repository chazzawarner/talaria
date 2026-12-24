"""Fuel-optimal powered descent by lossless convexification. See docs/math/pdg.md.

With z = ln(m/m0), u = T/m and slack sigma >= |u| the dynamics are linear and only the
thrust bounds Tmin e^-z <= sigma m0 <= Tmax e^-z couple sigma to z:

* lower bound: e^-z is convex, so this is an exponential cone. Exact.
* upper bound: non-convex. It is bracketed by
    - the chord of e^-z over the reachable mass range (outer: contains every feasible point);
    - a tangent (inner: every point obeys the true bound, for any expansion point).

`refined` solves the outer problem first. If that is infeasible, so is the original
transcription; otherwise its fuel is a lower bound, and its mass history seeds tangent
passes that improve monotonically. `paper` is the published formulation: one pass, tangent
upper bound and quadratic-Taylor lower bound about the maximum-thrust mass history.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from typing import Any, Literal

import cvxpy as cp
import numpy as np
from numpy.typing import NDArray
from talaria_contracts import (
    NS_PER_S,
    FlatGravityPointMass,
    GuidanceSolution,
    GuidanceStatus,
    InfeasibilityProof,
    NavigationState,
    PoweredDescentProblem,
    SolverDiagnostics,
    Trajectory,
)

Array = NDArray[np.float64]
UpperBound = Literal["chord", "tangent"]
# About one descent in thirty stops just short of the tolerance, and which one depends on the last
# digits of the input. Solving it again with different rounding, to the same tolerance, gets there.
STALLED: tuple[dict[str, float], ...] = (
    {"static_regularization_constant": 1e-9},
    {"max_step_fraction": 0.9},
)


@dataclass(frozen=True)
class _Pass:
    status: str
    iterations: int
    solve_time_s: float
    primal_residual: float
    dual_residual: float
    duality_gap: float
    proof: InfeasibilityProof | None
    r: Array
    v: Array
    z: Array
    u: Array
    sigma: Array

    @property
    def solved(self) -> bool:
        return self.status == "Solved"

    @property
    def infeasible(self) -> bool:
        return self.status == "PrimalInfeasible"


class _Transcription:
    """Zero-order hold on u over N equal intervals; the state recursion is exact.

    Scaling: length |r0 - target|, acceleration |g|, time sqrt(length/|g|), mass m0.
    """

    def __init__(self, problem: PoweredDescentProblem, intervals: int):
        p, cap = problem, problem.capability
        self.n = intervals
        self.g = p.prediction.gravity_m_s2
        self.accel = float(np.linalg.norm(self.g))
        r0 = p.initial.position_m - p.target_position_m
        self.length = max(float(np.linalg.norm(r0)), 1.0)
        self.time = float(np.sqrt(self.length / self.accel))
        self.speed = self.length / self.time
        self.m0 = p.initial.mass_kg
        self.h = p.final_time_s / self.time / intervals
        force = self.m0 * self.accel
        self.t_min, self.t_max = cap.min_thrust_n / force, cap.max_thrust_n / force
        self.alpha = cap.mass_flow_per_newton * self.speed
        self.r0, self.v0 = r0 / self.length, p.initial.velocity_m_s / self.speed
        self.vf = p.target_velocity_m_s / self.speed
        self.z_dry = float(np.log(cap.dry_mass_kg / self.m0))
        self.constraints = p.constraints
        t = np.arange(intervals + 1) * self.h
        dry = np.exp(self.z_dry)
        self.z_low = np.log(np.maximum(1 - self.alpha * self.t_max * t, dry))
        self.z_high = np.log(np.maximum(1 - self.alpha * self.t_min * t, dry))

    def solve(
        self, upper: UpperBound, z_ref: Array, taylor_lower: bool, settings: dict[str, Any]
    ) -> _Pass:
        n, h, g = self.n, self.h, self.g / self.accel
        r, v = cp.Variable((n + 1, 3)), cp.Variable((n + 1, 3))
        z, u, s = cp.Variable(n + 1), cp.Variable((n, 3)), cp.Variable(n)
        net = u + g[None, :]
        cons = [
            r[0] == self.r0,
            v[0] == self.v0,
            z[0] == 0,
            r[n] == 0,
            v[n] == self.vf,
            r[1:] == r[:-1] + h * v[:-1] + h**2 / 2 * net,
            v[1:] == v[:-1] + h * net,
            z[1:] == z[:-1] - self.alpha * h * s,
            cp.norm(u, 2, axis=1) <= s,
            z[n] >= self.z_dry,
        ]
        # sigma is constant and mass falls across an interval, so thrust peaks at the start
        # and bottoms at the end: these two placements hold for all time, not only at nodes.
        zk = z[:-1]
        if upper == "tangent":
            e = np.exp(-z_ref[:-1])
            cons.append(s <= self.t_max * cp.multiply(e, 1 - (zk - z_ref[:-1])))
        else:
            lo, hi = self.z_low[:-1], self.z_high[:-1]
            width = np.maximum(hi - lo, 1e-12)
            slope = np.where(hi - lo > 1e-9, (np.exp(-hi) - np.exp(-lo)) / width, -np.exp(-lo))
            cons.append(s <= self.t_max * (np.exp(-lo) + cp.multiply(slope, zk - lo)))
        if self.t_min > 0:
            if taylor_lower:
                d, e = z[1:] - z_ref[1:], np.exp(-z_ref[1:])
                cons += [s >= self.t_min * cp.multiply(e, 1 - d + cp.square(d) / 2), d >= 0]
            else:
                cons.append(s >= self.t_min * cp.exp(-z[1:]))

        # On each interval r(t) is a quadratic Bezier curve with these control points, so
        # keeping them in a convex set keeps the whole arc in it. Terminal node is the apex.
        c = self.constraints
        middle = r[:-1] + h / 2 * v[:-1]
        for points in (r[:-1], middle):
            if c.glide_slope_half_angle_deg is None:
                cons.append(points[:, 2] >= 0)
            else:
                tan = np.tan(np.radians(c.glide_slope_half_angle_deg))
                cons.append(cp.norm(points[:, :2], 2, axis=1) <= tan * points[:, 2])
        if c.max_speed_m_s is not None:  # v(t) is linear on an interval and the ball is convex
            cons.append(cp.norm(v, 2, axis=1) <= c.max_speed_m_s / self.speed)
        if c.max_tilt_deg is not None:
            cons.append(u[:, 2] >= np.cos(np.radians(c.max_tilt_deg)) * s)

        prob = cp.Problem(cp.Maximize(z[n]), cons)
        # Go through CVXPY's solver interface to keep Clarabel's own status and residuals,
        # which cvxpy 1.10 drops from solver_stats.
        data, chain, inverse = prob.get_problem_data(cp.CLARABEL, solver_opts=settings)
        iterations, solve_time = 0, 0.0
        for change in ({}, *STALLED):
            left = settings["time_limit"] - solve_time
            if left <= 0:
                break
            raw = chain.solve_via_data(
                prob, data, solver_opts=settings | change | {"time_limit": left}
            )
            status = str(raw.status)
            iterations += int(raw.iterations)
            solve_time += float(raw.solve_time)
            if status not in ("AlmostSolved", "InsufficientProgress"):
                break
        nan = np.full(1, np.nan)
        values: list[Any] = [nan] * 5
        if status == "Solved":
            prob.unpack_results(raw, chain, inverse)
            values = [np.asarray(x.value) for x in (r, v, z, u, s)]
        proof = None
        if status == "PrimalInfeasible":
            entries, dims = data["A"].tocoo(), data["dims"]
            proof = InfeasibilityProof(
                entries.row,
                entries.col,
                entries.data,
                np.asarray(data["b"]),
                (
                    ("zero", dims.zero),
                    ("nonnegative", dims.nonneg),
                    *(("second_order", n) for n in dims.soc),
                    *(("exponential", 3) for _ in range(dims.exp)),
                ),
                np.asarray(raw.z),
            )
        return _Pass(
            status,
            iterations,
            solve_time,
            float(raw.r_prim),
            float(raw.r_dual),
            abs(float(raw.obj_val) - float(raw.obj_val_dual)),
            proof,
            *values,
        )


def _predict(nav: NavigationState, plan: Trajectory, start_ns: int) -> NavigationState:
    """Where the craft will be if it goes on as planned, carrying the error it has now."""
    r0, v0, m0, _ = plan.sample((nav.time_ns - plan.epoch_ns) / NS_PER_S)
    r1, v1, m1, _ = plan.sample((start_ns - plan.epoch_ns) / NS_PER_S)
    ahead = (start_ns - nav.time_ns) / NS_PER_S
    off, drift = nav.position_m - r0, nav.velocity_m_s - v0
    return replace(
        nav,
        time_ns=start_ns,
        position_m=r1 + off + drift * ahead,
        velocity_m_s=v1 + drift,
        mass_kg=nav.mass_kg * m1 / m0,
    )


class GFoldGuidance:
    def __init__(
        self,
        intervals: int = 100,
        formulation: Literal["refined", "paper"] = "refined",
        max_passes: int = 6,
        fuel_tolerance_kg: float = 1e-3,
        relaxation_tolerance: float = 1e-4,
        solver_tolerance: float = 1e-9,
        time_limit_s: float = 10.0,
        replan_every_s: float | None = None,
        replan_lead_s: float = 0.5,
        replan_min_to_go_s: float = 5.0,
    ):
        """relaxation_tolerance bounds (sigma - |u|) m as a fraction of maximum thrust.

        With `replan_every_s` it plans again in flight, that often. Each new plan starts
        `replan_lead_s` after it is asked for, to leave time to work it out, and none is made for
        the last `replan_min_to_go_s`.
        """
        if intervals < 2 or max_passes < 1:
            raise ValueError("need intervals >= 2 and max_passes >= 1")
        if formulation not in ("refined", "paper"):
            raise ValueError(f"unknown formulation {formulation!r}")
        if replan_every_s is not None and not 0 <= replan_lead_s < replan_every_s:
            raise ValueError("need 0 <= replan_lead_s < replan_every_s")
        if replan_min_to_go_s <= 0:
            raise ValueError("replan_min_to_go_s must be positive")
        self.replan_every_s, self.replan_lead_s = replan_every_s, replan_lead_s
        self.replan_min_to_go_s = replan_min_to_go_s
        self._next_ns: int | None = None
        self.intervals, self.formulation = intervals, formulation
        self.max_passes, self.fuel_tolerance_kg = max_passes, fuel_tolerance_kg
        self.relaxation_tolerance = relaxation_tolerance
        self.time_limit_s = time_limit_s
        self._settings = dict(
            tol_feas=solver_tolerance, tol_gap_abs=solver_tolerance, tol_gap_rel=solver_tolerance
        )

    def update(self, problem: PoweredDescentProblem, plan: Trajectory) -> GuidanceSolution | None:
        """The same landing time, planned again from where the craft will be a little later."""
        if self.replan_every_s is None:
            return None
        now, every = problem.initial.time_ns, round(self.replan_every_s * NS_PER_S)
        if self._next_ns is None:
            self._next_ns = plan.epoch_ns + every
        start = now + round(self.replan_lead_s * NS_PER_S)
        left_ns = plan.end_ns - start
        if now < self._next_ns or left_ns < round(self.replan_min_to_go_s * NS_PER_S):
            return None
        self._next_ns = now + every
        return self.solve(
            replace(
                problem,
                initial=_predict(problem.initial, plan, start),
                final_time_s=left_ns / NS_PER_S,
            )
        )

    def solve(self, problem: PoweredDescentProblem) -> GuidanceSolution:
        if not isinstance(problem.prediction, FlatGravityPointMass):
            raise TypeError(f"unsupported prediction model {type(problem.prediction).__name__}")
        started = time.perf_counter()
        scaled = _Transcription(problem, self.intervals)
        m0 = scaled.m0
        passes: list[_Pass] = []
        metrics: dict[str, float] = {}

        def run(upper: UpperBound, z_ref: Array, taylor: bool = False) -> _Pass:
            left = self.time_limit_s - (time.perf_counter() - started)
            passes.append(
                scaled.solve(
                    upper, z_ref, taylor, {**self._settings, "time_limit": max(left, 1e-3)}
                )
            )
            return passes[-1]

        def finish(
            status: GuidanceStatus, message: str = "", trajectory: Trajectory | None = None
        ) -> GuidanceSolution:
            last = passes[-1] if trajectory is None else best
            metrics.update(
                passes=len(passes),
                primal_residual=last.primal_residual,
                dual_residual=last.dual_residual,
                duality_gap=last.duality_gap,
                wall_time_s=time.perf_counter() - started,
            )
            return GuidanceSolution(
                status,
                SolverDiagnostics(
                    f"clarabel/{self.formulation}",
                    last.status,
                    sum(p.iterations for p in passes),
                    sum(p.solve_time_s for p in passes),
                    metrics,
                    message,
                ),
                trajectory,
                last.proof if status is GuidanceStatus.INFEASIBLE else None,
            )

        def failure(p: _Pass) -> GuidanceSolution:
            if p.status == "MaxTime":
                return finish(GuidanceStatus.TIME_LIMIT, "solver time limit reached")
            return finish(GuidanceStatus.NUMERICAL_FAILURE, f"solver returned {p.status}")

        if self.formulation == "paper":
            best = run("tangent", scaled.z_low, taylor=True)
            if best.infeasible:
                return finish(
                    GuidanceStatus.INFEASIBLE,
                    "infeasible under the published conservative thrust bounds",
                )
            if not best.solved:
                return failure(best)
        else:
            outer = run("chord", scaled.z_low)
            if outer.infeasible:
                return finish(
                    GuidanceStatus.INFEASIBLE,
                    "outer relaxation infeasible: no trajectory at this final time",
                )
            if not outer.solved:
                return failure(outer)
            metrics["fuel_lower_bound_kg"] = m0 * (1 - float(np.exp(outer.z[-1])))
            best = run("tangent", outer.z)
            if best.infeasible:
                return finish(
                    GuidanceStatus.NUMERICAL_FAILURE,
                    "marginal: outer relaxation feasible, inner approximation not",
                )
            if not best.solved:
                return failure(best)
            for _ in range(self.max_passes - 1):
                trial = run("tangent", best.z)
                if not trial.solved:
                    break  # the previous pass is still a valid, slightly dearer, answer
                gain = m0 * float(np.exp(trial.z[-1]) - np.exp(best.z[-1]))
                metrics["last_pass_gain_kg"] = gain
                if gain > 0:
                    best = trial
                if gain < self.fuel_tolerance_kg:
                    break

        mass = m0 * np.exp(best.z)
        gap = best.sigma - np.linalg.norm(best.u, axis=1)
        relative_gap = float(
            (gap * mass[:-1] * scaled.accel).max() / problem.capability.max_thrust_n
        )
        metrics["relaxation_gap_fraction_of_max_thrust"] = relative_gap
        metrics["fuel_kg"] = m0 - float(mass[-1])
        if relative_gap > self.relaxation_tolerance:
            return finish(
                GuidanceStatus.RELAXATION_NOT_TIGHT,
                f"gap {relative_gap:.2e} exceeds {self.relaxation_tolerance:.2e}",
            )
        accel = best.u * scaled.accel
        return finish(
            GuidanceStatus.SOLVED,
            "",
            Trajectory(
                epoch_ns=problem.initial.time_ns,
                time_s=np.linspace(0, problem.final_time_s, self.intervals + 1),
                position_m=best.r * scaled.length + problem.target_position_m,
                velocity_m_s=best.v * scaled.speed,
                mass_kg=mass,
                thrust_accel_start=accel,
                thrust_accel_end=accel,
                gravity_m_s2=problem.prediction.gravity_m_s2,
            ),
        )
