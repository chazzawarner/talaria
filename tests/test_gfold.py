from dataclasses import replace

import numpy as np
import pytest
from conftest import blackmore, descent
from talaria_contracts import GuidanceStatus
from talaria_gfold import GFoldGuidance
from talaria_lab.verification import constraint_checks, propagation_checks


def solve(problem, **kw):
    solution = GFoldGuidance(**kw).solve(problem)
    assert solution.status is GuidanceStatus.SOLVED, solution.diagnostics
    return solution


def fuel(problem, **kw):
    return solve(problem, **kw).diagnostics.metrics["fuel_kg"]


def assert_verified(problem, solution):
    for check in constraint_checks(problem, solution.trajectory) + propagation_checks(
        problem, solution.trajectory
    ):
        assert check.passed, check


# --- Published results (doi 10.2514/1.47202, section V.A) ------------------------------


def test_published_case_1_fuel():
    assert fuel(blackmore(), intervals=54) == pytest.approx(399.4, abs=0.5)


def test_published_case_2_is_infeasible_with_400_kg():
    for tf in range(70, 95, 2):
        s = GFoldGuidance(intervals=54).solve(blackmore(crossrange_speed=40, tf=float(tf)))
        assert s.status is GuidanceStatus.INFEASIBLE
        assert s.trajectory is None


def test_published_case_2_needs_414_kg():
    best = min(
        fuel(blackmore(crossrange_speed=40, tf=tf, dry=1300), intervals=54)
        for tf in np.arange(80.0, 85.0)
    )
    assert best == pytest.approx(414, abs=1.0)


def test_paper_alpha_as_printed_does_not_reproduce_its_fuel():
    """Guards the documented finding that the printed alpha omits the engine cant."""
    assert fuel(blackmore(isp=1 / (4.53e-4 * 9.80665)), intervals=54) < 365


# --- Formulation ----------------------------------------------------------------------

CASES = {
    "min_fuel": descent(tf=23.4, glide_slope_half_angle_deg=45),
    "loose_time": descent(tf=50.0, glide_slope_half_angle_deg=45),
    "divert": blackmore(),
    "tilt": descent(r=(600, 0, 1500), tf=28.0, max_tilt_deg=20),
    "speed": descent(tf=30.0, max_speed_m_s=70),
    "glide": descent(r=(1400, 300, 1500), v=(20, 0, -40), tf=45.0, glide_slope_half_angle_deg=50),
    "no_minimum_thrust": descent(tf=25.0, thrust=(0.0, 22000.0)),
}


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("formulation", ["refined", "paper"])
def test_solutions_verify_between_nodes_and_when_propagated(name, formulation):
    problem = CASES[name]
    solution = solve(problem, formulation=formulation)
    assert_verified(problem, solution)
    assert solution.diagnostics.metrics["relaxation_gap_fraction_of_max_thrust"] < 1e-5


@pytest.mark.parametrize("name", CASES)
def test_fuel_is_bracketed_and_no_worse_than_the_paper(name):
    m = solve(CASES[name]).diagnostics.metrics
    assert -1e-4 <= m["fuel_kg"] - m["fuel_lower_bound_kg"] < 0.2
    assert m["fuel_kg"] <= fuel(CASES[name], formulation="paper") + 1e-3


@pytest.mark.parametrize("name, key", [("tilt", "excess tilt"), ("speed", "overspeed")])
def test_optional_constraints_are_active(name, key):
    """Without this the two cases above could pass while testing nothing."""
    problem = CASES[name]
    checks = constraint_checks(problem, solve(problem).trajectory)
    assert next(c.value for c in checks if key in c.name) > -0.1
    loose = replace(problem.constraints, max_tilt_deg=None, max_speed_m_s=None)
    free = solve(replace(problem, constraints=loose)).trajectory
    assert next(c.value for c in constraint_checks(problem, free) if key in c.name) > 1


def test_glide_slope_is_active_and_holds_between_nodes():
    problem = CASES["divert"]
    traj = solve(problem).trajectory
    tan = np.tan(np.radians(problem.constraints.glide_slope_half_angle_deg))
    times = np.linspace(5, 70, 5000)
    margin = [tan * r[2] - np.hypot(r[0], r[1]) for r in (traj.sample(t)[0] for t in times)]
    assert -1e-3 < min(margin) < 5.0


def test_mesh_refinement_converges():
    # A lighter dry mass: with the paper's 0.4 kg to spare, coarse meshes are truly infeasible.
    values = [fuel(blackmore(dry=1400), intervals=n) for n in (40, 80, 160)]
    assert abs(values[2] - values[1]) < abs(values[1] - values[0]) < 1.0


def test_horizon_beyond_maximum_thrust_burnout():
    """ln(wet - alpha Tmax t) is undefined here; the published expansion would be NaN."""
    problem = descent(tf=120.0, r=(0, 0, 3000), v=(0, 0, -20), thrust=(1000.0, 50000.0))
    assert 1800 < problem.capability.mass_flow_per_newton * 50000 * 120
    assert_verified(problem, solve(problem))


def test_infeasible_when_too_short():
    s = GFoldGuidance().solve(descent(tf=10.0))
    assert s.status is GuidanceStatus.INFEASIBLE and "outer relaxation" in s.diagnostics.message


def test_time_limit_is_reported():
    s = GFoldGuidance(intervals=400, time_limit_s=1e-3).solve(CASES["divert"])
    assert s.status is GuidanceStatus.TIME_LIMIT


def test_unknown_prediction_model_is_refused():
    with pytest.raises(TypeError, match="unsupported prediction model"):
        GFoldGuidance().solve(replace(CASES["divert"], prediction=object()))


def test_verification_catches_a_corrupted_plan():
    problem = CASES["min_fuel"]
    traj = solve(problem).trajectory
    bent = replace(
        traj,
        thrust_accel_start=traj.thrust_accel_start * 1.01,
        thrust_accel_end=traj.thrust_accel_end * 1.01,
    )
    assert not all(c.passed for c in propagation_checks(problem, bent))
    assert not all(c.passed for c in constraint_checks(problem, bent))


def test_no_start_defeats_the_solver_by_rounding():
    """One start in twenty used to stall just short of the solver's tolerance. Which one depends on
    the last digits of the input, so this tries a spread of them."""
    random, stalled = np.random.default_rng(1), []
    for _ in range(60):
        r = random.normal([300, -150, 1495], [50, 50, 30])
        v = random.normal([-10, 5, -65], 2)
        problem = descent(
            r=r, v=v, tf=50.0, thrust=(2050.0, 20950.0), glide_slope_half_angle_deg=45
        )
        solution = GFoldGuidance(intervals=100).solve(problem)
        if solution.status is not GuidanceStatus.SOLVED:
            stalled.append((r, v, solution.diagnostics.message))
    assert not stalled
