"""D'Souza's closed-form law against a numerical optimum that knows nothing of it."""

import subprocess
import sys

import cvxpy as cp
import numpy as np
import pytest
from scipy.integrate import solve_ivp
from scipy.optimize import minimize_scalar
from talaria_dsouza import Arrival, acceleration, cost, time_to_go

G = np.array([0.0, 0.0, -1.62])
R, V = np.array([-900.0, 120.0, 700.0]), np.array([40.0, -5.0, -20.0])
TO = Arrival(np.array([10.0, 0.0, 30.0]), np.array([0.0, 2.0, -3.0]))
WEIGHT = 0.4


def discrete_optimum(t, n=200):
    """The least effort over n steps of steady acceleration, solved as a quadratic program."""
    h = t / n
    a = cp.Variable((n, 3))
    left = t - h * (np.arange(n) + 0.5)
    constraints = [
        V + h * cp.sum(a, axis=0) == TO.velocity_m_s,
        R + V * t + h * (left @ a) == TO.position_m,
    ]
    problem = cp.Problem(cp.Minimize(h * cp.sum_squares(a - G) / 2), constraints)
    problem.solve(solver=cp.CLARABEL)
    return problem.value + WEIGHT * t, a.value


def test_the_law_is_the_least_effort():
    t = 45.0
    best, a = discrete_optimum(t)
    assert cost(R, V, TO, t, G, WEIGHT) == pytest.approx(best, rel=1e-4)
    h = t / len(a)
    np.testing.assert_allclose(acceleration(R, V, TO, t), 1.5 * a[0] - 0.5 * a[1], atol=1e-3)
    assert h < 1


def test_the_time_is_the_cheapest_of_all():
    t = time_to_go(R, V, TO, G, WEIGHT)
    found = minimize_scalar(
        lambda x: discrete_optimum(x, 60)[0], bounds=(10, 200), method="bounded",
        options=dict(xatol=1e-3),
    )  # fmt: skip
    assert t == pytest.approx(found.x, rel=2e-3)


def test_followed_all_the_way_it_arrives():
    t = 45.0
    flown = solve_ivp(
        lambda s, y: np.r_[y[3:], acceleration(y[:3], y[3:], TO, t - s)],
        (0, t - 1e-3), np.r_[R, V], rtol=1e-10, atol=1e-10,
    ).y[:, -1]  # fmt: skip
    np.testing.assert_allclose(flown[:3], TO.position_m, atol=5e-3)
    np.testing.assert_allclose(flown[3:], TO.velocity_m_s, atol=5e-3)


def test_it_reduces_to_the_published_quartic_at_rest():
    to = Arrival(np.zeros(3), np.zeros(3))
    t = time_to_go(R, V, to, G, WEIGHT)
    left = (WEIGHT + G @ G / 2) * t**4 - 2 * (V @ V) * t**2 - 12 * (V @ R) * t - 18 * (R @ R)
    assert abs(left) < 1e-6 * 18 * (R @ R)


def test_impossible_questions_are_refused():
    with pytest.raises(ValueError, match="time must cost something"):
        time_to_go(R, V, TO, np.zeros(3), 0.0)
    with pytest.raises(ValueError, match="already there"):
        time_to_go(TO.position_m, np.zeros(3), Arrival(TO.position_m, np.zeros(3)), G)
    with pytest.raises(ValueError, match="positive"):
        acceleration(R, V, TO, 0.0)


def test_it_stands_alone():
    code = (
        "import sys, talaria_dsouza\n"
        "assert not [m for m in sys.modules if m.startswith(('talaria_lab', 'talaria_basilisk'))]"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
