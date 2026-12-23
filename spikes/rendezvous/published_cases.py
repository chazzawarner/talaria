"""Can we reproduce published minimum-fuel rendezvous answers before building on them?

Two cases of Carter (1991), as restated in arXiv:1110.3674, examples 7 and 8: Clohessy-Wiltshire
motion, impulses allowed at grid times, fuel measured as the sum of absolute components. Time is
true anomaly over one orbit. The second paper value is summed from its printed impulses.

    uv run python spikes/rendezvous/published_cases.py
"""

import cvxpy as cp
import numpy as np
from scipy.linalg import expm

# State (X along track, Z radial, and their rates).
A = np.array([[0, 0, 1, 0], [0, 0, 0, 1], [0, 0, 0, 2], [0, 3, -2, 0]], dtype=float)
END = 2 * np.pi


def solve(final, intervals):
    times = np.linspace(0, END, intervals + 1)
    impulse = cp.Variable((intervals + 1, 2))
    reach = np.hstack([expm(A * (END - t))[:, 2:] for t in times])
    coast = expm(A * END) @ [1, 0, 0, 0]
    problem = cp.Problem(
        cp.Minimize(cp.sum(cp.abs(impulse))),
        [coast + reach @ cp.vec(impulse, order="C") == final],
    )
    problem.solve(solver=cp.CLARABEL)
    assert problem.status == cp.OPTIMAL, problem.status
    # Fly the impulses separately from the constraint that produced them.
    state = np.array([1.0, 0, 0, 0])
    step = expm(A * END / intervals)
    for k, dv in enumerate(impulse.value):
        state = (step @ state if k else state) + np.r_[0, 0, dv]
    return problem.value, np.abs(state - final).max()


for name, final, paper in [
    ("case 1", [0, 0, 0, 0], 0.1061),
    ("case 3", [0, 0, 0, 0.427], 0.0392 + 0.109 + 0.109 + 0.0392),
]:
    for intervals in (49, 200, 800):
        cost, miss = solve(np.array(final, dtype=float), intervals)
        print(f"{name}, {intervals} intervals: {cost:.5f} (paper {paper:.4f}), miss {miss:.0e}")
