import numpy as np
import pytest
from conftest import descent
from talaria_contracts import (
    Capability,
    GuidanceSolution,
    GuidanceStatus,
    NavigationState,
    SolverDiagnostics,
    ThrustCommand,
    Trajectory,
    TruthState,
)

G = np.array([0.0, 0.0, -3.711])


def linear_accel_trajectory():
    """Two segments with a jump in thrust acceleration at the shared node."""
    a0 = np.array([[1.0, 0, 5], [0, 2, 3]])
    a1 = np.array([[2.0, 1, 4], [1, 0, 6]])
    t = np.array([0.0, 2.0, 5.0])
    r, v = [np.array([10.0, 20, 300])], [np.array([1.0, -2, -30])]
    for k in range(2):
        h = t[k + 1] - t[k]
        r.append(r[-1] + v[-1] * h + G * h**2 / 2 + (2 * a0[k] + a1[k]) * h**2 / 6)
        v.append(v[-1] + G * h + (a0[k] + a1[k]) * h / 2)
    return Trajectory(0, t, np.array(r), np.array(v), np.array([100.0, 95, 90]), a0, a1, G)


def test_sample_matches_quadrature_of_the_control():
    traj = linear_accel_trajectory()
    assert max(traj.dynamics_defect()) < 1e-12
    dt = 1e-4
    r, v = traj.position_m[0].copy(), traj.velocity_m_s[0].copy()
    for i in range(int(3.7 / dt)):  # midpoint rule, across the jump at t = 2
        a = traj.sample((i + 0.5) * dt)[3] + G
        r, v = r + v * dt + a * dt**2 / 2, v + a * dt
    np.testing.assert_allclose(traj.sample(3.7)[0], r, atol=1e-3)
    np.testing.assert_allclose(traj.sample(3.7)[1], v, atol=1e-6)


def test_mean_accel_across_a_jump():
    traj = linear_accel_trajectory()
    expected = (0.5 * (traj.sample(1.0)[3] + np.array([2.0, 1, 4])) / 2
                + (np.array([0, 2, 3]) + traj.sample(3.0)[3]) / 2 / 2)  # fmt: skip
    np.testing.assert_allclose(traj.mean_thrust_accel(1.0, 3.0), expected, atol=1e-12)


@pytest.mark.parametrize("t", [-1e-9, 5.0 + 1e-9])
def test_extrapolation_is_an_error(t):
    with pytest.raises(ValueError, match="outside the trajectory"):
        linear_accel_trajectory().sample(t)


def test_arrays_are_read_only():
    traj = linear_accel_trajectory()
    with pytest.raises(ValueError, match="read-only"):
        traj.position_m[0, 0] = 1.0


@pytest.mark.parametrize("status", GuidanceStatus)
def test_trajectory_present_exactly_when_solved(status):
    wrong = None if status is GuidanceStatus.SOLVED else linear_accel_trajectory()
    with pytest.raises(ValueError, match="exactly when"):
        GuidanceSolution(status, SolverDiagnostics("x"), wrong)


def test_a_problem_needs_propellant():
    with pytest.raises(ValueError, match="no propellant"):
        descent(wet=1000.0, dry=1000.0)


def test_truth_and_navigation_are_not_interchangeable():
    assert not issubclass(TruthState, NavigationState)
    assert not issubclass(NavigationState, TruthState)


@pytest.mark.parametrize(
    "build",
    [
        lambda: NavigationState(0, [0, 0, np.nan], [0, 0, 0], 1.0),
        lambda: NavigationState(0, [0, 0], [0, 0, 0], 1.0),
        lambda: NavigationState(0, [0, 0, 0], [0, 0, 0], 1.0, frame="j2000"),
        lambda: ThrustCommand([0, 0, 1], 0, 10, frame="j2000"),
        lambda: ThrustCommand([0, 0, 1], 10, 10),
        lambda: Capability(100, 10, 5, 300),
    ],
)
def test_malformed_values_are_refused(build):
    with pytest.raises(ValueError):
        build()
