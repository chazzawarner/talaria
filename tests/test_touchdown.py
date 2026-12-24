"""Touchdown against answers worked out by hand."""

import math

import numpy as np
import pytest
from conftest import document as case
from pydantic import ValidationError
from scipy.spatial.transform import Rotation
from talaria_basilisk import Scene
from talaria_contracts import NS_PER_S, RigidTruth
from talaria_lab.problems import solve
from talaria_lab.problems import touchdown as td

G = 3.711


def document(**changes):
    return case("touchdown", **changes)


def legs(**values):
    lander = document()["lander"]
    return lander | {"legs": lander["legs"] | values}


@pytest.fixture(scope="module")
def landed():
    return solve(document())


def test_lands_and_passes_every_check(landed):
    assert landed.outcome == "landed" and landed.passed
    assert landed.results["contact_sink_rate_m_s"] == pytest.approx(1.5, abs=0.01)


def test_flight_before_contact_is_steady_and_upright(landed):
    log = landed.telemetry
    k = np.searchsorted(log["time_s"], landed.results["contact_time_s"]) - 2
    up = 1 - 2 * (log["quaternion"][k][1] ** 2 + log["quaternion"][k][2] ** 2)
    assert math.degrees(math.acos(up)) < 0.2
    assert log["velocity_m_s"][k][2] == pytest.approx(-1.5, abs=0.01)


def test_legs_give_by_the_weight_over_their_stiffness():
    level = {"ground": {"slope_deg": 0}, "initial": {"velocity_m_s": [0, 0, -3]}}
    level = solve(document(**level, truth={"settle_s": 10}))
    expected = (1550 - 40) * G / (4 * 40_000)
    np.testing.assert_allclose(level.telemetry["stroke_m"][-1], expected, rtol=1e-6)
    assert td.resting_stroke_m(level.scenario.lander, G) == pytest.approx(expected)


def test_downhill_legs_carry_the_extra_load(landed):
    """Moments about the centre of mass: the load moves downhill by h tan(slope)."""
    stroke = np.array(landed.telemetry["stroke_m"][-1])
    up = 1 - 2 * np.sum(np.square(landed.telemetry["quaternion"][-1][1:3]))
    lean = math.acos(up)
    height = 1.8 - stroke.mean()
    # Two legs a side, 2 sqrt(2) apart; the feet's own weight goes straight into the ground.
    body = 1510 * G
    moment = body * height * math.sin(lean)
    difference = moment / (2 * math.sqrt(2)) / 40_000
    downhill, uphill = stroke[[0, 3]].mean(), stroke[[1, 2]].mean()
    assert downhill - uphill == pytest.approx(difference, rel=0.05)


def drop(ground, initial, settle_s=5.0):
    d = document(
        ground=ground | {"friction": 3.0},
        truth={"step_us": 500, "settle_s": settle_s},
        lander={"legs": legs(stiffness_n_m=2e6, damping_n_s_m=28_000)["legs"]},
    )
    d["initial"] = {"clearance_m": 0.0, "velocity_m_s": [0, 0, 0]} | initial
    return d


def tips(ground, initial):
    """Without the second flight at half the step, which these many flights do not need."""
    s = td.Scenario.model_validate(drop(ground, initial))
    return td._Fall(s, s.truth.step_us * 1000).peak_lean_deg > td.TIPPED_LEAN_DEG


@pytest.mark.parametrize("heading, limit", [(45, 38.156), (0, 48.013)])
def test_tips_on_the_right_side_of_the_static_slope(heading, limit):
    """Rigid legs tip when the centre of mass is straight above the downhill feet."""
    lander = td.Scenario.model_validate(document()).lander
    assert td.tipping_slope_deg(lander, heading) == pytest.approx(limit, abs=1e-3)
    for slope, falls in ((limit - 1.5, False), (limit + 1.5, True)):
        start = {"tilt_deg": slope, "heading_deg": heading}
        assert tips({"slope_deg": slope}, start) == falls


@pytest.mark.parametrize("heading, lever", [(45, math.sqrt(2)), (0, 2.0)])
def test_trips_near_the_speed_that_lifts_it_over_its_feet(heading, lever):
    """Feet stop dead: angular momentum about them is kept, and the rest is climbing over them."""
    mass, inertia, height = 1550, 1500, 1.8
    reach = math.hypot(lever, height)
    about_feet = inertia + mass * reach**2
    speed = math.sqrt(2 * mass * G * (reach - height) * about_feet) / (mass * height)
    for factor, falls in ((0.85, False), (1.15, True)):
        start = {"velocity_m_s": [factor * speed, 0, 0], "heading_deg": heading}
        assert tips({"slope_deg": 0}, start) == falls


def test_rolling_back_onto_its_feet_still_counts_as_tipping():
    start = {"tilt_deg": 40.0, "heading_deg": 45}
    record = solve(drop({"slope_deg": 40.0}, start, settle_s=7.3))
    assert record.results["rest_tilt_deg"] < td.TIPPED_LEAN_DEG
    assert record.outcome == "tipped_over"


def test_the_model_has_the_mass_centre_and_inertia_asked_for():
    scenario = td.Scenario.model_validate(document())
    scene = Scene(td._model(scenario), gravity_m_s2=(0, 0, 0), step_ns=1000, sites=[])
    body, totals = scene.body("lander"), scene.totals()
    assert totals.mass_kg == pytest.approx(1550)
    np.testing.assert_allclose(totals.centre_of_mass_m, body.position_m, atol=1e-12)
    turn = Rotation.from_quat(body.quaternion, scalar_first=True)
    for axis, inertia in zip(np.eye(3), (1500, 1500, 2000), strict=True):
        scene.set_velocity("lander", (0, 0, 0), axis)
        expected = turn.apply(inertia * axis)
        np.testing.assert_allclose(scene.totals().angular_momentum_n_m_s, expected, atol=1e-9)


def test_the_engine_dies_away_over_its_lag(landed):
    log, contact = landed.telemetry, landed.results["contact_time_s"]
    time, thrust = np.array(log["time_s"]), np.array(log["thrust_n"])
    first = np.searchsorted(time, contact) + 1
    np.testing.assert_allclose(thrust[first + 10] / thrust[first], math.exp(-1), rtol=1e-6)


def test_the_engines_work_is_not_blamed_on_the_ground(monkeypatch):
    """An engine left running lifts the lander off again, and the ground did not do that."""
    monkeypatch.setattr(td.SteadyDescent, "command", lambda *_: (8000.0, np.zeros(3)))
    record = solve(document(initial={"clearance_m": 0.0}, truth={"settle_s": 3.0}))
    assert record.telemetry["position_m"][-1][2] > 5
    checks = {c.name: c for c in record.checks}
    assert checks["contact: energy gained"].passed


def test_checks_fail_while_it_is_still_settling():
    checks = {c.name: c.passed for c in solve(document(truth={"settle_s": 0.1})).checks}
    assert not checks["rest: ground force minus weight"] and not checks["rest: speed"]


def test_the_half_step_run_is_another_run(landed):
    values = {c.name: c.value for c in landed.checks}
    assert values["half step: resting place moves"] > 0
    assert values["half step: peak stroke changes"] > 0


def test_falls_over_when_it_drifts_too_fast():
    record = solve(document(initial={"velocity_m_s": [4, 0, -3]}))
    assert record.outcome == "tipped_over" and not record.passed


def test_legs_that_run_out_of_travel_fail():
    record = solve(document(lander={"legs": legs(travel_m=0.08)["legs"]}))
    assert record.outcome == "legs_bottomed_out" and not record.passed


def test_never_reaching_the_ground_is_a_failure():
    record = solve(document(truth={"give_up_s": 1.0}))
    assert record.outcome == "never_touched" and not record.passed


def test_a_leg_that_pushes_back_harder_is_caught(monkeypatch):
    """Damping turned round feeds energy in, which the energy check has to see."""
    honest = td._model
    monkeypatch.setattr(
        td, "_model", lambda s: honest(s).replace('damping="4000.0"', 'damping="-200.0"')
    )
    checks = {c.name: c for c in solve(document()).checks}
    assert not checks["contact: energy gained"].passed


@pytest.mark.parametrize(
    "changes",
    [
        {"lander": {"mass_kg": 30}},
        {"lander": {"body_height_m": 3.5}},
        {"lander": {"inertia_kg_m2": [100, 100, 100]}},
        {"ground": {"slope_deg": 70}},
        {"truth": {"gravity_m_s2": [0, 0, 3]}},
        {"truth": {"step_us": 0}},
    ],
)
def test_nonsense_is_refused(changes):
    with pytest.raises((ValidationError, ValueError)):
        solve(document(**changes))


def test_the_work_of_a_steady_push_by_hand():
    def at(seconds, tilt_deg, position, rate):
        q = Rotation.from_euler("y", tilt_deg, degrees=True).as_quat(scalar_first=True)
        return RigidTruth(round(seconds * NS_PER_S), position, (0, 0, 0), q, (0, rate, 0), 1.0)

    # 100 N along an axis leaning 60 degrees then 0, moved 2 m along x and 3 m up; 5 N m turning.
    before, after = at(0, 60, (0, 0, 0), 0.2), at(0.5, 0, (2, 0, 3), 0.4)
    by_hand = 100 * (2 * np.sqrt(3) / 4 + 3 * 0.75) + 5 * 0.3 * 0.5
    assert td._work_j(before, after, 100, np.array([0, 5, 0])) == pytest.approx(by_hand, rel=1e-12)


@pytest.mark.parametrize("q", [(1, 0, 0), (1, 0, 0, 0.01), (0, 0, 0, 0), (np.nan, 0, 0, 0)])
def test_an_attitude_must_be_a_unit_quaternion(q):
    with pytest.raises(ValueError, match="unit length"):
        RigidTruth(0, (0, 0, 0), (0, 0, 0), q, (0, 0, 0), 1.0)
