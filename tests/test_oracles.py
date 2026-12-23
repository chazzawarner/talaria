"""Independent implementations solving the same problems."""

import json

import casadi as ca
import gfold as upstream
import numpy as np
import pytest
from conftest import blackmore, descent
from talaria_gfold import GFoldGuidance


def our_fuel(problem, intervals):
    return GFoldGuidance(intervals=intervals).solve(problem).diagnostics.metrics["fuel_kg"]


@pytest.mark.parametrize("problem", [descent(tf=24.0), blackmore()], ids=["demo", "divert"])
def test_against_upstream_rust_gfold(problem):
    """samutoljamo/g-fold 0.3.2 (MIT): first-order hold, Taylor bounds, no shared code.

    Both converge at first order in the step, theirs from below and ours from above, so
    equal-mesh answers differ. Compare the two extrapolated limits.
    """
    p, cap = problem, problem.capability
    half_angle = p.constraints.glide_slope_half_angle_deg

    def theirs(n):
        config = upstream.Config.from_json(
            json.dumps(
                {
                    "spacecraft": {
                        "wet_mass": p.initial.mass_kg,
                        "fuel": p.initial.mass_kg - cap.dry_mass_kg,
                        "real_max_thrust": cap.max_thrust_n,
                        "max_thrust_pct": 1.0,
                        "min_thrust_pct": cap.min_thrust_n / cap.max_thrust_n,
                        "max_velocity": 1000.0,
                        "initial_position": p.initial.position_m.tolist(),
                        "initial_velocity": p.initial.velocity_m_s.tolist(),
                        "target_position": [0.0] * 3,
                        "target_velocity": [0.0] * 3,
                        "fuel_consumption": cap.mass_flow_per_newton,
                    },
                    "environment": {
                        "gravity": p.prediction.gravity_m_s2.tolist(),
                        "max_angle_deg": 180.0,
                        "glide_slope_angle_deg": 0.0 if half_angle is None else 90 - half_angle,
                    },
                    "solver": {"n": n, "time_of_flight": p.final_time_s},
                }
            )
        )
        return p.initial.mass_kg - upstream.solve(config).final_mass

    ours = 2 * our_fuel(problem, 400) - our_fuel(problem, 200)
    assert ours == pytest.approx(2 * theirs(401) - theirs(201), rel=2e-4)


def test_against_nonconvex_direct_transcription():
    """Original problem in (r, v, m, T): no relaxation, no log-mass, bounds on |T| itself.

    Agreement is evidence the relaxation is lossless here. IPOPT is started from a straight
    line, not from our answer.
    """
    p = descent(tf=24.0, glide_slope_half_angle_deg=45)
    cap, n = p.capability, 80
    h, g = p.final_time_s / n, p.prediction.gravity_m_s2
    opti = ca.Opti()
    X, T = opti.variable(7, n + 1), opti.variable(3, n)  # km, 100 m/s, t; 10 kN
    scale = ca.DM([1e3, 1e3, 1e3, 100, 100, 100, 1e3])

    def rhs(x, thrust):
        return ca.vertcat(x[3:6], g + thrust / x[6], -cap.mass_flow_per_newton * ca.norm_2(thrust))

    for k in range(n):
        x, thrust = X[:, k] * scale, T[:, k] * 1e4
        k1 = rhs(x, thrust)
        k2 = rhs(x + h / 2 * k1, thrust)
        k3 = rhs(x + h / 2 * k2, thrust)
        k4 = rhs(x + h * k3, thrust)
        opti.subject_to(X[:, k + 1] == (x + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)) / scale)
        squared = ca.sumsqr(T[:, k])
        opti.subject_to(opti.bounded((cap.min_thrust_n / 1e4) ** 2, squared,
                                     (cap.max_thrust_n / 1e4) ** 2))  # fmt: skip
        opti.subject_to(X[2, k] >= 0)
        opti.subject_to(ca.sumsqr(X[:2, k]) <= X[2, k] ** 2)  # tan(45 deg) = 1
    start = np.concatenate([p.initial.position_m, p.initial.velocity_m_s, [p.initial.mass_kg]])
    opti.subject_to(X[:, 0] == start / np.array(scale).ravel())
    opti.subject_to(X[:6, n] == 0)
    opti.subject_to(X[6, n] >= cap.dry_mass_kg / 1e3)
    opti.minimize(-X[6, n])
    w = np.linspace(1, 0, n + 1)
    guess = np.outer(start / np.array(scale).ravel(), w)
    guess[6] = 1.8 - 0.1 * (1 - w)
    opti.set_initial(X, guess)
    opti.set_initial(T, np.tile([[0.0], [0.0], [0.9]], n))
    opti.solver("ipopt", {"print_time": False}, {"print_level": 0, "sb": "yes"})
    solution = opti.solve()
    theirs = p.initial.mass_kg - 1e3 * float(solution.value(X[6, n]))
    assert our_fuel(p, n) == pytest.approx(theirs, rel=2e-3)
