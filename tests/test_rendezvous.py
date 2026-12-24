"""Rendezvous: published fuel costs, the frame, and whether the plan's error is understood."""

import math
from dataclasses import replace

import numpy as np
import pytest
import yaml
from conftest import ROOT
from scipy.integrate import solve_ivp
from scipy.linalg import expm
from scipy.optimize import linprog
from talaria_contracts import (
    GuidanceStatus,
    ImpulsePlan,
    RelativeNavigation,
    RendezvousProblem,
    RendezvousSolution,
    SolverDiagnostics,
)
from talaria_hcw import HcwGuidance, transition
from talaria_lab.control import ideal_relative_navigation
from talaria_lab.problems import rendezvous as rv
from talaria_lab.problems import solve

ORBIT = 2 * math.pi


def document(name="carter1991_case1", **changes):
    return yaml.safe_load((ROOT / f"scenarios/{name}.yaml").read_text()) | changes


def scenario(name="carter1991_case1", **changes):
    return rv.Scenario.model_validate(document(name, **changes))


def problem(start=(1, 0, 0), speed=(0, 0, 0), end=(0, 0, 0), final=(0, 0, 0), duration=ORBIT):
    """In the paper's units: mean motion is one."""
    return RendezvousProblem(
        RelativeNavigation(0, start, speed), np.array(end), np.array(final), 1.0, duration
    )


def value(record, name):
    (check,) = [c for c in record.checks if name in c.name]
    return check.value


@pytest.fixture(scope="module")
def flights():
    return {
        name: solve(document(f"carter1991_{name}", truth={"step_ms": 2000}))
        for name in ("case1", "case3")
    }


# Guidance


def test_published_fuel_costs():
    first = HcwGuidance().solve(problem()).plan
    assert first.fuel_m_s == pytest.approx(0.1061, abs=5e-5)
    assert first.fuel_m_s == pytest.approx(1 / (3 * math.pi), abs=1e-9)
    np.testing.assert_allclose(first.time_s, [0, ORBIT])
    np.testing.assert_allclose(first.delta_v_m_s[:, 0], [0.05305, -0.05305], atol=5e-6)

    third = HcwGuidance(intervals=49).solve(problem(final=(0, 0, 0.427))).plan
    # Four printed burns, each good to one in its last figure, add up to 0.2964. The paper's other
    # method bounds the cost from below by 0.2972.
    assert abs(third.fuel_m_s - 0.2964) < 2 * 1e-3 + 2 * 1e-4
    assert third.fuel_m_s == pytest.approx(0.2972, abs=2e-4)
    np.testing.assert_allclose(third.time_s, [0, 1.795, 4.488, 6.283], atol=6e-4)
    np.testing.assert_allclose(third.delta_v_m_s[:, 0], [-0.0392, 0.109, -0.109, 0.0392], atol=6e-4)
    assert np.abs(third.delta_v_m_s[:, 1:]).max() < 1e-9


@pytest.mark.parametrize("angle", [0.0, 0.4, 2.0, ORBIT, 9.0])
def test_transition_matches_the_equations(angle):
    matrix = np.column_stack([rv.linear_rate(1.0, unit) for unit in np.eye(6)])
    np.testing.assert_allclose(transition(angle), expm(matrix * angle), atol=1e-11)


@pytest.mark.parametrize(
    "p",
    [
        problem(),
        problem(final=(0, 0, 0.427)),
        problem(start=(-3, 0.7, 1), speed=(0.1, -0.2, 0.3), end=(0.5, 0, 0), duration=4.0),
        problem(start=(0, 2, 0), duration=5.0),
    ],
)
def test_another_solver_finds_the_same_fuel(p):
    """HiGHS, a simplex code, on matrices made by exponentiating the equations."""
    matrix = np.column_stack([rv.linear_rate(1.0, unit) for unit in np.eye(6)])
    times = np.linspace(0, p.duration_s, 101)
    reach = np.hstack([expm(matrix * (p.duration_s - t))[:, 3:] for t in times])
    first = np.r_[p.initial.position_m, p.initial.velocity_m_s]
    needed = np.r_[p.final_position_m, p.final_velocity_m_s] - expm(matrix * p.duration_s) @ first
    other = linprog(np.ones(2 * reach.shape[1]), A_eq=np.hstack([reach, -reach]), b_eq=needed)
    ours = HcwGuidance(intervals=100).solve(p).plan
    assert ours.fuel_m_s == pytest.approx(other.fun, rel=1e-6)
    assert all(c.passed for c in rv.plan_checks(p, ours))


def test_units_scale_out():
    p = replace(problem(final=(0, 0, 0.427)), mean_motion_rad_s=1e-3, duration_s=ORBIT * 1e3)
    p = replace(p, final_velocity_m_s=p.final_velocity_m_s * 1e-3)
    plan = HcwGuidance().solve(p).plan
    unit = HcwGuidance().solve(problem(final=(0, 0, 0.427))).plan
    np.testing.assert_allclose(plan.delta_v_m_s, unit.delta_v_m_s * 1e-3, atol=1e-9)
    assert all(c.passed for c in rv.plan_checks(p, plan))


@pytest.mark.parametrize("far", [1e-4, 1e7])
def test_distance_scales_out(far):
    plan = HcwGuidance().solve(problem(start=(far, 0, 0), final=(0, 0, 0.427 * far))).plan
    unit = HcwGuidance().solve(problem(final=(0, 0, 0.427))).plan
    np.testing.assert_allclose(plan.delta_v_m_s, unit.delta_v_m_s * far, atol=1e-8 * far)


def test_already_there_burns_nothing():
    plan = HcwGuidance().solve(problem(start=(0, 0, 0))).plan
    assert plan.fuel_m_s == 0 and len(plan.time_s) == 0


def test_out_of_reach_is_infeasible():
    # After a whole orbit, burns at its two ends change only X.
    solution = HcwGuidance(intervals=1).solve(problem(start=(0, 0, 1)))
    assert solution.status is GuidanceStatus.INFEASIBLE and solution.plan is None
    with pytest.raises(ValueError):
        HcwGuidance(intervals=0)


# The bound on fuel


def test_the_bound_is_reached_and_never_passed():
    p = problem(final=(0, 0, 0.427))
    plan = HcwGuidance(intervals=800).solve(p).plan
    least = rv.least_fuel(p, plan.costate)
    assert plan.fuel_m_s * (1 - 1e-5) < least <= plan.fuel_m_s * (1 + 1e-9)
    # Whatever costate it is given, right, wrong or too large, it may not claim more.
    rng = np.random.default_rng(0)
    for wrong in (3 * plan.costate, plan.costate / 7, -plan.costate, *rng.normal(size=(20, 6))):
        assert rv.least_fuel(p, wrong) <= plan.fuel_m_s * (1 + 1e-9)
    assert rv.least_fuel(p, np.zeros(6)) == 0


def failed(checks):
    return [c.name for c in checks if not c.passed]


def test_false_plans_are_caught():
    p = problem(final=(0, 0, 0.427))
    good = HcwGuidance().solve(p).plan
    assert not failed(rv.plan_checks(p, good))

    dear = HcwGuidance(intervals=2).solve(p).plan  # the best with a burn at the middle only
    assert dear.fuel_m_s > 1.01 * good.fuel_m_s
    for costate in (dear.costate, good.costate):
        checks = rv.plan_checks(p, replace(dear, costate=costate))
        assert failed(checks) == ["plan: fuel above the least possible"]

    burns = good.delta_v_m_s.copy()
    burns[1, 2] += 1e-5
    assert "plan: misses the target" in failed(rv.plan_checks(p, replace(good, delta_v_m_s=burns)))
    for shift in (-0.01, 0.01):
        late = replace(good, time_s=good.time_s + shift)
        assert failed(rv.plan_checks(p, late)) == ["plan: burns outside the time allowed"]

    for axis in range(3):
        elsewhere = p.final_position_m + 1e-5 * np.eye(3)[axis]
        checks = rv.plan_checks(replace(p, final_position_m=elsewhere), good)
        assert failed(checks)[0] == "plan: misses the target"

    turning = replace(p, final_velocity_m_s=np.array([0, 1e-5, 0.427]))
    assert "plan: final velocity error" in failed(rv.plan_checks(turning, good))


def test_a_plan_that_fails_its_checks_is_not_flown(monkeypatch):
    class Liar:
        def solve(self, p):
            plan = ImpulsePlan([0.0], [[1.0, 0, 0]], np.ones(6))
            return RendezvousSolution(GuidanceStatus.SOLVED, SolverDiagnostics("liar"), plan)

    monkeypatch.setattr(rv, "make_guidance", lambda *_: Liar())
    record = rv.execute(scenario())
    assert record.outcome == "guidance_failed" and not record.passed and not record.telemetry


# The frame


def test_lvlh_axes_are_the_registered_ones():
    """Z towards the planet, Y against the orbit's axis, X = Y x Z, which leads along the path."""
    for axis, way in enumerate(([0, 1, 0], [0, 0, -1], [-1, 0, 0])):
        offset = [0.0, 0.0, 0.0]
        offset[axis] = 100.0
        chaser, target = rv.start(scenario(initial={"position_m": offset}))
        np.testing.assert_allclose(chaser.position_m - target.position_m, 100 * np.array(way))
    assert chaser.frame == "ICRF" and chaser.position_m[0] < target.position_m[0]  # Z is down


def test_relative_state_survives_the_trip_to_icrf_and_back():
    state = {"position_m": [300, -200, 150], "velocity_m_s": [0.3, 0.2, -0.1]}
    seen = ideal_relative_navigation(*rv.start(scenario(initial=state)))
    np.testing.assert_allclose(seen.position_m, state["position_m"], atol=1e-8)
    np.testing.assert_allclose(seen.velocity_m_s, state["velocity_m_s"], atol=1e-11)
    assert seen.frame == "LVLH_ROTATING"


def test_a_lower_orbit_draws_ahead():
    """A circle 100 m lower turns faster by 3/2 n h, and stays 100 m lower."""
    s = scenario()
    n, down = s.orbit.mean_motion_rad_s, 100.0
    s = scenario(initial={"position_m": [0, 0, down], "velocity_m_s": [1.5 * n * down, 0, 0]})
    log = rv.fly(s, ImpulsePlan([], np.zeros((0, 3)), np.zeros(6)), 600.0, 1_000_000_000)
    assert log["position_m"][-1, 0] == pytest.approx(1.5 * n * down * 600, rel=1e-3)
    assert log["position_m"][-1, 2] == pytest.approx(down, abs=0.05)


# Flight


@pytest.mark.parametrize("name", ["case1", "case3"])
def test_published_cases_fly(flights, name):
    record = flights[name]
    assert record.passed and record.outcome == "target_reached", record.checks
    unit = 1000 * record.scenario.orbit.mean_motion_rad_s
    cost = record.results["fuel_m_s"] / unit
    assert cost == pytest.approx({"case1": 0.10610, "case3": 0.29735}[name], abs=1e-5)
    assert record.results["least_possible_fuel_m_s"] == pytest.approx(cost * unit, rel=1e-5)
    times = record.telemetry["time_s"]
    period = 2 * math.pi / record.scenario.orbit.mean_motion_rad_s
    assert record.results["final_time_s"] == pytest.approx(period) == pytest.approx(times[-1])
    burnt = np.array(record.telemetry["delta_v_m_s"])
    assert np.abs(burnt).sum() == pytest.approx(record.results["fuel_m_s"], rel=1e-12)


@pytest.mark.parametrize("name", ["case1", "case3"])
def test_basilisk_agrees_with_two_body_gravity_integrated_in_the_turning_frame(flights, name):
    record = flights[name]
    s = record.scenario
    n, radius = s.orbit.mean_motion_rad_s, s.orbit.radius_m

    def rate(_, y):
        r, spin = y[:3] - [0, 0, radius], np.array([0, -n, 0])
        pull = -s.orbit.mu_m3_s2 * r / np.linalg.norm(r) ** 3
        return np.r_[y[3:], pull - 2 * np.cross(spin, y[3:]) - np.cross(spin, np.cross(spin, r))]

    log = {k: np.array(v) for k, v in record.telemetry.items()}
    y, t0 = np.array([1000.0, 0, 0, 0, 0, 0]), 0.0
    for t, burn in zip(log["time_s"], log["delta_v_m_s"], strict=True):
        if burn.any():
            if t > t0:
                y = solve_ivp(rate, (t0, t), y, "DOP853", rtol=1e-13, atol=1e-10).y[:, -1]
            y, t0 = np.r_[y[:3], y[3:] + burn], t
    assert t0 == log["time_s"][-1]
    np.testing.assert_allclose(log["position_m"][-1], y[:3], atol=1e-4)
    np.testing.assert_allclose(log["velocity_m_s"][-1], y[3:], atol=1e-7)


def test_the_plans_error_grows_as_the_square_and_what_is_left_as_the_cube():
    errors, left = [], []
    for reach in (20_000, 40_000):
        record = solve(
            document(
                initial={"position_m": [reach, 0, 0]},
                truth={"step_ms": 5000},
                gates={"position_m": 1e5, "speed_m_s": 100},
            )
        )
        errors.append(record.results["largest_error_of_linear_plan_m"])
        left.append(value(record, "unexplained"))
    assert errors[1] / errors[0] == pytest.approx(4, rel=0.03)
    assert left[1] / left[0] == pytest.approx(8, rel=0.03)


def test_the_unexplained_error_would_show_wrong_gravity(monkeypatch):
    """Two parts in a million more gravity than guidance and the bookkeeping believe."""
    real = rv.RigidCraft

    def heavier(state, *, planet_mu_m3_s2, **rest):
        return real(state, planet_mu_m3_s2=planet_mu_m3_s2 * (1 + 2e-6), **rest)

    monkeypatch.setattr(rv, "RigidCraft", heavier)
    assert "flight: target leaves its circle" in failed(rv.execute(scenario()).checks)


def test_the_unexplained_error_would_show_a_stray_pull(monkeypatch):
    """The chaser alone feels one part in 1e8 more gravity. Every other check passes."""
    real, made = rv._craft, []

    def craft(position, velocity, time_ns, mu):
        chaser = abs(position[1]) + abs(position[2]) > 0 or time_ns > 0
        made.append(chaser)
        return real(position, velocity, time_ns, mu * (1 + 1e-8 * chaser))

    monkeypatch.setattr(rv, "_craft", craft)
    record = rv.execute(scenario())
    assert True in made and False in made
    assert failed(record.checks) == ["flight: error the next order of gravity leaves unexplained"]


def test_weak_burns_miss_and_the_reason_is_not_blamed_on_gravity():
    record = solve(document(truth={"burn_scale": 0.9, "step_ms": 5000}))
    assert record.outcome == "missed_target" and not record.passed
    assert failed(record.checks) == ["flight: misses the target"]


def test_arriving_too_fast_is_missing():
    record = solve(document(gates={"position_m": 10, "speed_m_s": 1e-7}))
    assert record.outcome == "missed_target"


def test_half_steps_are_another_run(monkeypatch):
    steps, real = [], rv.fly
    monkeypatch.setattr(
        rv, "fly", lambda s, plan, end, step: (steps.append(step), real(s, plan, end, step))[1]
    )
    record = rv.execute(scenario(truth={"step_ms": 8000}))
    assert steps == [8_000_000_000, 4_000_000_000]
    assert value(record, "half step") > 0


def test_crossing_out_of_the_orbits_plane():
    record = solve(
        document(initial={"position_m": [200, 300, -100]}, duration_orbits=0.7)
        | {"gates": {"position_m": 2, "speed_m_s": 0.01}}
    )
    assert record.passed, record.checks


def test_infeasible_is_reported_and_nothing_flies():
    record = solve(
        document(
            initial={"position_m": [0, 0, 1000]},
            guidance={"config": {"intervals": 1}},
        )
    )
    assert record.outcome == "guidance_failed" and not record.telemetry
    assert record.guidance["status"] == "infeasible" and record.guidance["reference"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"frame": "mars_local_enu"},
        {"duration_orbits": 0},
        {"orbit": {"center_name": "EARTH", "mu_m3_s2": 1, "radius_m": -1}},
        {"truth": {"step_ms": 0}},
    ],
)
def test_nonsense_is_refused(bad):
    with pytest.raises(ValueError):
        solve(document(**bad))


def test_unknown_guidance_is_refused():
    with pytest.raises(ValueError, match="hcw"):
        solve(document(guidance={"algorithm": "nope"}))
    with pytest.raises(ValueError):
        ImpulsePlan([1.0, 0.0], np.zeros((2, 3)), np.zeros(6))
    with pytest.raises(ValueError):
        replace(problem(), mean_motion_rad_s=0.0)
    with pytest.raises(ValueError):
        RelativeNavigation(0, np.zeros(3), np.zeros(3), "ICRF")
