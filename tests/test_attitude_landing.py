"""Landing with attitude, from scenario to flight."""

import math
from dataclasses import replace

import numpy as np
import pytest
import yaml
from conftest import ROOT
from pydantic import ValidationError
from scipy.spatial.transform import Rotation
from talaria_basilisk import RigidCraft
from talaria_contracts import (
    AttitudeSolution,
    GuidanceStatus,
    RigidTrajectory,
    RigidTruth,
    SolverDiagnostics,
)
from talaria_lab.problems import attitude_landing as al
from talaria_lab.problems import solve


def document(name="szmuk2018_in_plane", **changes):
    d = yaml.safe_load((ROOT / "scenarios" / f"{name}.yaml").read_text())
    for section, values in changes.items():
        d[section] = d.get(section, {}) | values
    return d


@pytest.fixture(scope="module", params=["szmuk2018_in_plane", "szmuk2018_out_of_plane"])
def landed(request):
    return solve(document(request.param))


@pytest.fixture(scope="module")
def planned():
    """A problem and its plan, for tests that fly it differently."""
    s = al.Scenario.model_validate(document())
    problem = al.make_problem(s, al.initial_truth(s))
    return s, problem, al.make_guidance("scvx", s.guidance.config).solve(problem)


def failed(checks):
    return {c.name for c in checks if not c.passed}


def test_lands_with_every_limit_held_between_nodes(landed):
    assert landed.outcome == "target_reached" and landed.passed
    # Again from the telemetry, by formulas unlike the checks' own.
    s, log = landed.scenario, {k: np.array(v) for k, v in landed.telemetry.items()}
    assert len(log["time_s"]) > 50 * 20
    thrust = np.linalg.norm(log["thrust_n"][:-1], axis=1)
    engine = s.lander.engine
    assert engine.min_thrust_n < thrust.min() and thrust.max() < engine.max_thrust_n
    along = log["thrust_n"][:-1, 2] / thrust
    assert along.min() > math.cos(math.radians(engine.max_gimbal_deg))
    x, y = log["quaternion"][:, 1], log["quaternion"][:, 2]
    assert (1 - 2 * (x**2 + y**2)).min() > math.cos(math.radians(s.limits.max_tilt_deg))
    rate = np.linalg.norm(log["omega_rad_s"], axis=1)
    assert rate.max() < math.radians(s.limits.max_rate_deg_s)
    r = log["position_m"]
    slope = math.tan(math.radians(s.limits.glide_slope_half_angle_deg))
    assert (np.hypot(r[:, 0], r[:, 1]) - slope * r[:, 2]).max() < 1e-3
    assert log["mass_kg"].min() > s.lander.dry_mass_kg


def test_basilisk_and_scipy_agree_on_where_the_thrust_leads(planned):
    """The same thrust through two sets of equations with nothing in common."""
    s, problem, solution = planned
    plan = solution.trajectory
    _, states = al.propagate(problem, plan)
    start = al.initial_truth(s)
    start = replace(start, quaternion=plan.quaternion[0] / np.linalg.norm(plan.quaternion[0]))
    end = {k: v[-1] for k, v in al.fly(s, start, plan, 1_000_000).items()}
    np.testing.assert_allclose(end["position_m"], states[-1][:3], atol=1e-3)
    np.testing.assert_allclose(end["velocity_m_s"], states[-1][3:6], atol=1e-3)
    np.testing.assert_allclose(end["omega_rad_s"], states[-1][10:13], atol=1e-5)
    np.testing.assert_allclose(end["mass_kg"], states[-1][13], atol=1e-3)
    turn = states[-1][6:10] * np.sign(states[-1][6]) - end["quaternion"]
    np.testing.assert_allclose(turn, 0, atol=1e-5)


def test_they_agree_on_a_lopsided_tumble_too(planned):
    """Paper landers have equal inertias and barely roll, which hides most of Euler's equations."""
    s = al.Scenario.model_validate(
        document(
            lander={"inertia_kg_m2": [1000, 1600, 2300]},
            initial={"attitude_deg": [20, -30, 40], "rate_deg_s": [50, -40, 60]},
        )
    )
    start = al.initial_truth(s)
    plan = replace(planned[2].trajectory, thrust_n=planned[2].trajectory.thrust_n + [500, 300, 0])
    _, states = al.propagate(al.make_problem(s, start), plan)
    end = {k: v[-1] for k, v in al.fly(s, start, plan, 1_000_000).items()}
    np.testing.assert_allclose(end["position_m"], states[-1][:3], atol=2e-3)
    np.testing.assert_allclose(end["omega_rad_s"], states[-1][10:13], atol=1e-5)
    assert abs(end["quaternion"] @ states[-1][6:10]) == pytest.approx(1, abs=1e-9)


def test_a_plan_for_another_starting_attitude_is_not_flown(monkeypatch, planned):
    fake(monkeypatch, planned[2])
    record = solve(document(initial={"attitude_deg": [0, 30, 0]}))
    assert record.outcome == "guidance_failed" and not record.telemetry


def test_reaching_the_target_past_a_limit_is_not_success():
    generous = {"position_m": 1e3, "speed_m_s": 1e3, "tilt_deg": 180, "rate_deg_s": 1e3}
    record = solve(document(truth={"thrust_scale": 1.05}, gates=generous))
    assert record.outcome == "broke_a_limit" and not record.passed


def test_the_half_step_run_is_another_run(landed):
    assert {c.name: c.value for c in landed.checks}["half step: landing place moves"] > 0


def test_without_a_margin_flight_passes_limits_between_nodes():
    """Why the scenarios ask for one: guidance only sees the nodes."""
    record = solve(document(guidance={"config": {"margin": 0.0}}))
    assert record.outcome == "guidance_failed" and not record.telemetry
    assert "plan: turn rate past its limit" in failed(record.checks)


def fake(monkeypatch, solution):
    class Liar:
        def solve(self, problem):
            return solution

    monkeypatch.setattr(al, "make_guidance", lambda *_: Liar())


@pytest.mark.parametrize(
    "field, change, caught",
    [
        ("position_m", lambda v: v + 0.1, "plan: departs from its own states"),
        ("mass_kg", lambda v: v + 0.1, "plan: mass departs from its own"),
        ("thrust_n", lambda v: v * 1.001, "plan: misses the target"),
        ("thrust_n", lambda v: v * 1.5, "plan: thrust above maximum"),
        ("thrust_n", lambda v: v * 0.5, "plan: thrust below minimum"),
        ("thrust_n", lambda v: v + [900, 0, 0], "plan: gimbal past its limit"),
        ("quaternion", lambda v: v @ np.diag([1, 1, -1, 1]), "plan: misses the target"),
    ],
)
def test_a_plan_that_lies_is_not_flown(monkeypatch, planned, field, change, caught):
    solution = planned[2]
    altered = replace(solution.trajectory, **{field: change(getattr(solution.trajectory, field))})
    fake(monkeypatch, replace(solution, trajectory=altered))
    record = solve(document())
    assert record.outcome == "guidance_failed" and not record.passed
    assert not record.telemetry
    assert caught in failed(record.checks)


def test_no_plan_no_flight(monkeypatch):
    diagnostics = SolverDiagnostics("none", message="gave up")
    fake(monkeypatch, AttitudeSolution(GuidanceStatus.NUMERICAL_FAILURE, diagnostics))
    record = solve(document())
    assert record.outcome == "guidance_failed" and not record.checks and not record.passed


def test_limits_by_hand(planned):
    problem = planned[1]
    good = np.zeros((3, 14))
    good[:, 2], good[:, 6], good[:, 13] = 10, 1, 1500
    push = np.tile([0.0, 0.0, 10_000.0], (3, 1))
    assert not failed(al.limit_checks(problem, good, push, "x"))

    def spoiled(column, value):
        states = good.copy()
        states[1, column] = value
        return failed(al.limit_checks(problem, states, push, "x"))

    assert spoiled(0, 28) == {"x: outside glide slope"}  # tan 70 is 2.75
    assert not spoiled(0, 27)
    assert "x: below the target" in spoiled(2, -0.1)
    assert spoiled(11, math.radians(36.6)) == {"x: turn rate past its limit"}
    assert not spoiled(11, math.radians(36.5))
    assert spoiled(13, 999) == {"x: dry mass shortfall"}
    states = good.copy()
    states[1, 6:10] = Rotation.from_rotvec([0, 91, 0], degrees=True).as_quat(scalar_first=True)
    assert failed(al.limit_checks(problem, states, push, "x")) == {"x: tilt past its limit"}
    for thrust, name in (
        ([0, 0, 19_000], "x: thrust above maximum"),
        ([0, 0, 3_000], "x: thrust below minimum"),
        ([3_800, 0, 10_000], "x: gimbal past its limit"),  # 20.8 degrees
    ):
        spoilt = push.copy()
        spoilt[1] = thrust
        assert failed(al.limit_checks(problem, good, spoilt, "x")) == {name}


def test_the_rebuilt_equations_by_hand(planned):
    """A steady sideways push at the engine: spin grows with arm times force over inertia."""
    s, problem, _ = planned
    still = replace(problem, attitude_free=False, gravity_m_s2=(0, 0, -1e-12))
    plan = RigidTrajectory(
        [0, 0.1], np.zeros((2, 3)), np.zeros((2, 3)), np.tile([1, 0, 0, 0], (2, 1)),
        np.zeros((2, 3)), [2000, 2000], np.tile([100, 0, 0], (2, 1)),
    )  # fmt: skip
    _, states = al.propagate(still, plan)
    # The arm is 0.1 m down, so a push to +x turns it by -y: torque -10 N m on 1000 kg m^2.
    np.testing.assert_allclose(states[-1][10:13], [0, -0.1 * 100 / 1000 * 0.1, 0], atol=1e-12)
    speed = np.array(s.initial.velocity_m_s) + [100 / 2000 * 0.1, 0, 0]
    np.testing.assert_allclose(states[-1][3:6], speed, atol=1e-5)


def test_quaternions_reach_basilisk_and_back():
    for turn in ([20, -30, 40], [170, 20, 0], [0, 0, 0], [-100, 100, 100]):
        q = Rotation.from_rotvec(turn, degrees=True).as_quat(scalar_first=True)
        for sign in (1, -1):
            start = RigidTruth(0, (0, 0, 0), (0, 0, 0), sign * q, (0, 0, 0), 10.0)
            craft = RigidCraft(
                start, dry_mass_kg=5, inertia_kg_m2=(1, 2, 3), gravity_m_s2=(0, 0, -1)
            )
            end = craft.step(1_000_000, force_body_n=(0, 0, 1000.0))
            assert abs(end.quaternion @ q) == pytest.approx(1, abs=1e-12)
            axis = Rotation.from_quat(q, scalar_first=True).apply([0, 0, 0.1])
            np.testing.assert_allclose(end.velocity_m_s, axis - [0, 0, 1e-3], atol=1e-12)


@pytest.mark.parametrize("truth", [{"thrust_scale": 0.97}, {"gravity_m_s2": [0, 0, -3.8]}])
def test_open_loop_flight_misses_when_the_world_differs(truth):
    record = solve(document(truth=truth))
    assert record.outcome == "missed_target" and not record.passed
    assert all(c.passed for c in record.checks if c.name.startswith("plan"))


def test_a_given_attitude_is_the_one_flown():
    start = {"attitude_deg": [0, 30, 0], "rate_deg_s": [0, 5, 0]}
    record = solve(document(initial=start))
    assert record.passed
    half = math.radians(15)
    first = record.telemetry["quaternion"][0]
    np.testing.assert_allclose(first, [math.cos(half), 0, math.sin(half), 0], atol=1e-12)
    np.testing.assert_allclose(record.telemetry["omega_rad_s"][0], [0, math.radians(5), 0])


@pytest.mark.parametrize(
    "changes",
    [
        {"lander": {"propellant_kg": 0}},
        {"limits": {"max_tilt_deg": 200}},
        {"guidance": {"algorithm": "gfold"}},
        {"truth": {"gravity_m_s2": [0, 0, 1]}},
        {"initial": {"attitude": [0, 0, 0]}},
    ],
)
def test_nonsense_is_refused(changes):
    with pytest.raises((ValidationError, ValueError)):
        solve(document(**changes))


@pytest.mark.parametrize("name", ["szmuk2018_in_plane", "szmuk2018_out_of_plane"])
def test_the_lander_is_drawn_at_a_size_that_fits_its_inertia(name):
    d = document(name)
    lander = d["lander"]
    mass = lander["dry_mass_kg"] + lander["propellant_kg"]
    r, height = lander["visual"]["body_radius_m"], lander["visual"]["body_height_m"]
    across = mass * (3 * r**2 + height**2) / 12
    np.testing.assert_allclose(
        [mass * r**2 / 2, across, across], lander["inertia_kg_m2"], rtol=0.05
    )
    del lander["visual"]
    with pytest.raises(ValidationError, match="visual"):
        solve(d)
