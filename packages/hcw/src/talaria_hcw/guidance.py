"""Least-fuel rendezvous by linear programming, on the Hill-Clohessy-Wiltshire equations.

Burns are allowed at evenly spaced times. The motion between them is linear, so the final state is
linear in the burns and the least sum of absolute components is a linear programme.
"""

from __future__ import annotations

import time

import cvxpy as cp
import numpy as np
from numpy.typing import NDArray
from talaria_contracts import (
    GuidanceStatus,
    ImpulsePlan,
    RendezvousProblem,
    RendezvousSolution,
    SolverDiagnostics,
)

Array = NDArray[np.float64]
NEGLIGIBLE = 1e-4  # of all the fuel; the solver leaves crumbs where it wants nothing


def transition(angle: float) -> Array:
    """How a state in LVLH_ROTATING changes while the target turns through `angle`.

    Rates are per radian of the target's orbit, so mean motion does not appear.
    """
    s, c, t = np.sin(angle), np.cos(angle), angle
    return np.array(
        [
            [1, 0, 6 * (t - s), 4 * s - 3 * t, 0, 2 * (1 - c)],
            [0, c, 0, 0, s, 0],
            [0, 0, 4 - 3 * c, -2 * (1 - c), 0, s],
            [0, 0, 6 * (1 - c), 4 * c - 3, 0, 2 * s],
            [0, -s, 0, 0, c, 0],
            [0, 0, 3 * s, -2 * s, 0, c],
        ]
    )


class HcwGuidance:
    def __init__(self, *, intervals: int = 200):
        if intervals < 1:
            raise ValueError("intervals must be at least 1")
        self._intervals = intervals

    def solve(self, problem: RendezvousProblem) -> RendezvousSolution:
        p, began = problem, time.perf_counter()
        n, whole = p.mean_motion_rad_s, p.mean_motion_rad_s * p.duration_s
        start = np.concatenate([p.initial.position_m, p.initial.velocity_m_s / n])
        end = np.concatenate([p.final_position_m, p.final_velocity_m_s / n])
        angles = np.linspace(0, whole, self._intervals + 1)
        needed = end - transition(whole) @ start
        length = float(np.abs(needed).max()) or 1.0

        burns = cp.Variable((len(angles), 3))
        reach = np.hstack([transition(whole - a)[:, 3:] for a in angles])
        arrives = reach @ cp.vec(burns, order="C") == needed / length
        programme = cp.Problem(cp.Minimize(cp.sum(cp.abs(burns))), [arrives])
        try:
            programme.solve(solver=cp.CLARABEL)  # type: ignore[no-untyped-call]
            status = programme.status
        except cp.SolverError as error:
            status = str(error)
        solved = status in (cp.OPTIMAL, cp.OPTIMAL_INACCURATE)
        stats = programme.solver_stats
        diagnostics = SolverDiagnostics(
            solver="clarabel",
            solver_status=status,
            iterations=int(stats.num_iters or 0) if solved else 0,
            solve_time_s=float(stats.solve_time or 0.0) if solved else 0.0,
            metrics=dict(wall_time_s=time.perf_counter() - began),
            message="" if solved else "no plan found",
        )
        if not solved:
            infeasible = status in (cp.INFEASIBLE, cp.INFEASIBLE_INACCURATE)
            return RendezvousSolution(
                GuidanceStatus.INFEASIBLE if infeasible else GuidanceStatus.NUMERICAL_FAILURE,
                diagnostics,
            )
        found = np.asarray(burns.value, dtype=float)
        total = max(float(np.abs(found).sum()), 1e-9)
        real = np.abs(found) > NEGLIGIBLE * total
        # Drop the crumbs, then let the real burns make up exactly for what they did.
        swept = np.where(real, found, 0).ravel()
        used = real.ravel()
        short = needed / length - reach @ swept
        swept[used] += np.linalg.lstsq(reach[:, used], short)[0]
        found, kept = swept.reshape(found.shape), real.any(axis=1)
        # CVXPY prices the left side minus the right; we want the price of asking for more.
        price = -np.asarray(arrives.dual_value, dtype=float)
        plan = ImpulsePlan(
            time_s=angles[kept] / n,
            delta_v_m_s=found[kept] * length * n,
            costate=price * np.array([n, n, n, 1, 1, 1]),
        )
        return RendezvousSolution(GuidanceStatus.SOLVED, diagnostics, plan)
