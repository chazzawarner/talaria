"""Minimum-time landing with attitude, by successive convexification.

Algorithm 1 of Szmuk and Acikmese, "Successive Convexification for 6-DoF Mars Rocket Powered
Landing with Free-Final-Time", 2018 (arXiv:1802.03827). Each pass linearises the dynamics about the
last one, solves a convex problem with a soft trust region and a heavily priced virtual control,
and stops when neither does anything. Our axes are z up; theirs are x up. One addition: the trust
region tightens when passes stop settling, since some problems otherwise alternate for ever.

Lengths, times and masses are scaled so that the starting distance, gravity and the wet mass are of
order one, which the paper's weights assume.
"""

from __future__ import annotations

import time
import warnings
from dataclasses import dataclass

import cvxpy as cp
import numpy as np
from talaria_contracts import (
    AttitudeDescentProblem,
    AttitudeSolution,
    GuidanceStatus,
    RigidTrajectory,
    SolverDiagnostics,
)

from .dynamics import MASS, NU, NX, POSITION, QUATERNION, RATE, VELOCITY, Array, Dynamics

STALLED, FIRMER = 0.9, 2.0
UPRIGHT = np.array([1.0, 0.0, 0.0, 0.0])


@dataclass(frozen=True)
class Units:
    length: float
    time: float
    mass: float

    @classmethod
    def natural(cls, p: AttitudeDescentProblem) -> Units:
        gravity = float(np.linalg.norm(p.gravity_m_s2))
        height = float(np.linalg.norm(p.initial.position_m - p.target_position_m))
        speed = float(np.linalg.norm(p.initial.velocity_m_s - p.target_velocity_m_s))
        length = max(height, speed**2 / gravity) / 5
        return cls(length, float(np.sqrt(length / gravity)), p.initial.mass_kg / 2)

    @property
    def state(self) -> Array:
        speed = self.length / self.time
        return np.array(
            [self.mass, *[self.length] * 3, *[speed] * 3, *[1.0] * 4, *[1 / self.time] * 3]
        )

    @property
    def force(self) -> float:
        return self.mass * self.length / self.time**2


@dataclass(frozen=True)
class _Pass:
    status: str
    iterations: int
    solve_time_s: float
    x: Array
    u: Array
    total: float
    virtual: float  # 1-norm of the virtual control
    change: float  # 2-norm of the squared changes at each node


def _side_by_side(by: Array) -> Array:
    """The steps' derivatives as one matrix, on every starting state, then every thrust, then the
    total time."""
    steps = len(by)
    whole = np.zeros((steps, NX, steps * NX + (steps + 1) * NU + 1))
    for k in range(steps):
        whole[k, :, k * NX : (k + 1) * NX] = by[k, :, :NX]
        thrusts = steps * NX + k * NU
        whole[k, :, thrusts : thrusts + 2 * NU] = by[k, :, NX:-1]
    whole[:, :, -1] = by[:, :, -1]
    return whole.reshape(steps * NX, -1)


class ScvxGuidance:
    """`final_time_guess_s` starts the search; the answer should not depend on it.

    `margin` holds every path limit this fraction inside itself. The limits are only imposed at the
    nodes, and flight can pass them slightly in between.
    """

    def __init__(
        self,
        nodes: int = 50,
        final_time_guess_s: float | None = None,
        max_passes: int = 60,
        margin: float = 0.0,
        virtual_weight: float = 1e5,
        change_weight: float = 1e-3,
        time_change_weight: float = 1e-1,
        virtual_tolerance: float = 1e-10,
        change_tolerance: float = 1e-3,
        substeps: int = 10,
    ):
        if nodes < 3 or max_passes < 1 or substeps < 1:
            raise ValueError("need at least 3 nodes, 1 pass and 1 substep")
        if final_time_guess_s is not None and final_time_guess_s <= 0:
            raise ValueError("final_time_guess_s must be positive")
        if not 0 <= margin < 0.5:
            raise ValueError("margin must be in [0, 0.5)")
        self._nodes, self._guess, self._max_passes = nodes, final_time_guess_s, max_passes
        self._margin, self._substeps = margin, substeps
        self._weights = virtual_weight, change_weight, time_change_weight
        self._tolerances = virtual_tolerance, change_tolerance

    def solve(self, problem: AttitudeDescentProblem) -> AttitudeSolution:
        p, n = problem, self._nodes
        units = Units.natural(p)
        cap, by_state = p.capability, units.state
        dynamics = Dynamics(
            p.gravity_m_s2 * units.time**2 / units.length,
            cap.inertia_kg_m2 / (units.mass * units.length**2),
            cap.engine_m / units.length,
            cap.mass_flow_per_newton * units.length / units.time,
        )
        start = (
            np.concatenate(
                [
                    [p.initial.mass_kg],
                    p.initial.position_m - p.target_position_m,
                    p.initial.velocity_m_s,
                    p.initial.quaternion,
                    p.initial.omega_rad_s,
                ]
            )
            / by_state
        )
        landing = p.target_velocity_m_s * units.time / units.length

        # A straight line, upright, thrust holding the weight. It need not be flyable.
        along = np.linspace(0, 1, n)[:, None]
        x = np.zeros((n, NX))
        x[:, [MASS]] = start[MASS] * (1 - along) + cap.dry_mass_kg / units.mass * along
        x[:, POSITION] = start[POSITION] * (1 - along)
        x[:, VELOCITY] = start[VELOCITY] * (1 - along) + landing * along
        x[:, QUATERNION] = UPRIGHT
        u = -x[:, [MASS]] * dynamics.gravity
        if self._guess is None:
            speed = float(np.linalg.norm(start[VELOCITY] - landing))
            total = float(np.linalg.norm(start[POSITION])) / max(speed / 2, 1.0)
        else:
            total = self._guess / units.time

        began, iterations, solving = time.perf_counter(), 0, 0.0
        times: list[float] = []
        firmness, changes = 1.0, [np.inf, np.inf]
        for _ in range(self._max_passes):
            done = self._pass(p, units, dynamics, start, landing, x, u, total, firmness)
            iterations += done.iterations
            solving += done.solve_time_s
            if done.status not in (cp.OPTIMAL, cp.OPTIMAL_INACCURATE):
                break
            x, u, total = done.x, done.u, done.total
            times.append(total * units.time)
            if done.virtual <= self._tolerances[0]:
                if done.change <= self._tolerances[1]:
                    break
                # Flyable but still moving. Passes can take turns between two answers for ever, so
                # hold them closer together whenever two passes have settled nothing.
                if done.change > STALLED * changes[-2]:
                    firmness *= FIRMER
                changes.append(done.change)

        converged = (
            bool(times)
            and done.virtual <= self._tolerances[0]
            and done.change <= self._tolerances[1]
        )
        diagnostics = SolverDiagnostics(
            solver="clarabel, successively",
            solver_status=done.status,
            iterations=iterations,
            solve_time_s=solving,
            metrics=dict(
                passes=len(times),
                final_time_s=times[-1] if times else float("nan"),
                virtual_control=done.virtual,
                last_change=done.change,
                wall_time_s=time.perf_counter() - began,
                **{f"final_time_pass_{i + 1}_s": t for i, t in enumerate(times)},
            ),
            message="" if converged else f"did not converge in {len(times)} passes",
        )
        if not converged:
            stuck = bool(times) and done.virtual > self._tolerances[0]
            status = (
                GuidanceStatus.CONSTRAINT_VIOLATION if stuck else GuidanceStatus.NUMERICAL_FAILURE
            )
            return AttitudeSolution(status, diagnostics)
        si = x * by_state
        trajectory = RigidTrajectory(
            time_s=np.linspace(0, total * units.time, n),
            position_m=si[:, POSITION] + p.target_position_m,
            velocity_m_s=si[:, VELOCITY],
            quaternion=si[:, QUATERNION],
            omega_rad_s=si[:, RATE],
            mass_kg=si[:, MASS],
            thrust_n=u * units.force,
        )
        return AttitudeSolution(GuidanceStatus.SOLVED, diagnostics, trajectory)

    def _pass(
        self,
        p: AttitudeDescentProblem,
        units: Units,
        dynamics: Dynamics,
        start: Array,
        landing: Array,
        x_was: Array,
        u_was: Array,
        total_was: float,
        firmness: float,
    ) -> _Pass:
        """Solve the convex problem about the last pass."""
        n, cap, limits, keep = self._nodes, p.capability, p.constraints, 1 - self._margin
        x, u = cp.Variable((n, NX)), cp.Variable((n, NU))
        virtual, change = cp.Variable((n - 1, NX)), cp.Variable(n)
        total, total_change = cp.Variable(), cp.Variable()

        end, by = dynamics.linearise(
            x_was[:-1], u_was[:-1], u_was[1:], total_was, 1 / (n - 1), self._substeps
        )
        rules = [
            x[0, :7] == start[:7],
            x[0, RATE] == start[RATE],
            x[-1, 1:] == np.concatenate([np.zeros(3), landing, UPRIGHT, np.zeros(3)]),
            u[-1, :2] == 0,
        ]
        if not p.attitude_free:
            rules.append(x[0, QUATERNION] == start[QUATERNION])
        # Every step at once. One rule each is the same problem, but slower to set up than to solve.
        moved = cp.hstack(
            [
                cp.vec(x[:-1] - x_was[:-1], order="C"),
                cp.vec(u - u_was, order="C"),
                total - total_was,
            ]
        )
        steps = _side_by_side(by) @ moved
        rules.append(x[1:] == end + cp.reshape(steps, (n - 1, NX), order="C") + virtual)

        strongest = cap.max_thrust_n / units.force
        weakest = cap.min_thrust_n / units.force
        spare = self._margin * (strongest - weakest)
        size = cp.norm(u, axis=1)
        direction = u_was / np.linalg.norm(u_was, axis=1, keepdims=True)
        rules += [
            x[:, MASS] >= cap.dry_mass_kg / units.mass,
            size <= strongest - spare,
            cp.sum(cp.multiply(direction, u), axis=1) >= weakest + spare,
            np.cos(np.radians(keep * cap.max_gimbal_deg)) * size <= u[:, 2],
        ]
        if limits.glide_slope_half_angle_deg is not None:
            slope = np.tan(np.radians(keep * limits.glide_slope_half_angle_deg))
            rules.append(cp.norm(x[:, 1:3], axis=1) <= slope * x[:, 3])
        if limits.max_tilt_deg is not None:
            rules.append(
                cp.norm(x[:, 8:10], axis=1) <= np.sin(np.radians(keep * limits.max_tilt_deg / 2))
            )
        if limits.max_rate_deg_s is not None:
            fastest = keep * np.radians(limits.max_rate_deg_s) * units.time
            rules.append(cp.norm(x[:, RATE], axis=1) <= fastest)

        moves = cp.hstack([x - x_was, u - u_was])
        rules += [
            cp.sum(cp.square(moves), axis=1) <= change,
            cp.square(total - total_was) <= total_change,
            total >= 1e-3,
        ]
        for_virtual, for_change, for_time = self._weights
        cost = (
            total
            + for_virtual * cp.sum(cp.abs(virtual))
            + firmness * for_change * cp.norm(change)
            + for_time * total_change
        )
        convex = cp.Problem(cp.Minimize(cost), rules)
        try:
            with warnings.catch_warnings():
                # An inaccurate pass does no harm: the next starts there, and callers check.
                warnings.simplefilter("ignore", UserWarning)
                convex.solve(solver=cp.CLARABEL)  # type: ignore[no-untyped-call]
        except cp.SolverError as error:
            return _Pass(str(error), 0, 0.0, x_was, u_was, total_was, np.inf, np.inf)
        stats = convex.solver_stats
        raw = str(convex.status)
        if x.value is None:
            return _Pass(raw, stats.num_iters or 0, 0.0, x_was, u_was, total_was, np.inf, np.inf)
        x_now, u_now, virtual_now = (np.asarray(v.value, dtype=float) for v in (x, u, virtual))
        moved_by = np.hstack([x_now - x_was, u_now - u_was])
        return _Pass(
            raw,
            stats.num_iters or 0,
            stats.solve_time or 0.0,
            x_now,
            u_now,
            float(np.asarray(total.value)),
            float(np.abs(virtual_now).sum()),
            float(np.linalg.norm((moved_by**2).sum(axis=1))),
        )
