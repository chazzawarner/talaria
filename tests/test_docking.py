"""Docking against momentum, and against impacts worked out by hand."""

import math

import numpy as np
import pytest
from conftest import document as case
from pydantic import ValidationError
from scipy.spatial.transform import Rotation
from talaria_basilisk import Scene
from talaria_contracts import TARGET_START_INERTIAL, RigidTruth
from talaria_lab.problems import docking as dk
from talaria_lab.problems import solve


def document(**changes):
    return case("docking", **changes)


def head_on(**changes):
    """Straight down the axis, nothing turning, so that the impact is one-dimensional."""
    d = document(**changes)
    d["initial"] = {"range_m": 1.0}
    d["control"] = {"contact_speed_m_s": 0.075}
    return d


def state(position=(0, 0, 0), velocity=(0, 0, 0), turn=(0, 0, 0), rate=(0, 0, 0)):
    q = Rotation.from_rotvec(turn, degrees=True).as_quat(scalar_first=True)
    return RigidTruth(0, position, velocity, q, np.radians(rate), 1.0, TARGET_START_INERTIAL)


@pytest.fixture(scope="module")
def docked():
    return solve(document())


def test_docks_and_passes_every_check(docked):
    assert docked.outcome == "docked" and docked.passed
    assert docked.results["contact_lateral_m"] == pytest.approx(0.05, abs=0.005)  # as misaimed
    assert docked.results["contact_pitch_yaw_deg"] == pytest.approx(math.hypot(1.5, 1), abs=0.05)
    assert docked.results["contact_roll_deg"] == pytest.approx(1, abs=0.05)


def test_thrusters_keep_to_their_limits_and_stop_at_contact(docked):
    log = {k: np.array(v) for k, v in docked.telemetry.items()}
    assert np.abs(log["force_n"]).max() <= 400 and np.abs(log["torque_n_m"]).max() <= 400
    after = log["time_s"] >= docked.results["contact_time_s"]
    assert not log["force_n"][after].any() and not log["torque_n_m"][after].any()
    assert log["force_n"][~after].any()
    feeble = solve(document(chaser={"max_torque_n_m": 5}, truth={"give_up_s": 20.0}))
    assert np.abs(feeble.telemetry["torque_n_m"]).max() == 5


def test_a_head_on_impact_by_hand():
    record = solve(head_on(truth={"settle_s": 30}))
    assert record.passed
    v, m1, m2 = record.results["contact_closing_m_s"], 10_000, 20_000
    reduced, k, c = m1 * m2 / (m1 + m2), 3000, 6300
    assert v == pytest.approx(0.075, abs=5e-4)
    for craft in ("chaser", "target"):
        end = record.telemetry[f"{craft}_velocity_m_s"][-1]
        np.testing.assert_allclose(end, [m1 * v / (m1 + m2), 0, 0], atol=1e-6)
    assert record.results["energy_absorbed_j"] == pytest.approx(reduced * v**2 / 2, rel=1e-3)
    # A mass on a damped spring, stopped from speed v. The ring's own 50 kg is left out.
    w = math.sqrt(k / reduced)
    z = c / (2 * reduced * w)
    root = math.sqrt(1 - z**2)
    peak = v / w * math.exp(-z / root * math.atan2(root, z))
    assert record.results["peak_stroke_m"] == pytest.approx(peak, rel=0.01)


def test_the_model_has_the_mass_centre_and_inertia_asked_for():
    scenario = dk.Scenario.model_validate(document())
    for craft, body, other in (
        (scenario.chaser, "chaser", scenario.target),
        (scenario.target, "target", scenario.chaser),
    ):
        scene = Scene(dk._model(scenario), gravity_m_s2=(0, 0, 0), step_ns=1000, sites=[])
        assert scene.totals().mass_kg == pytest.approx(craft.mass_kg + other.mass_kg)
        here = scene.body(body)
        turn = Rotation.from_quat(here.quaternion, scalar_first=True)
        for axis, inertia in zip(np.eye(3), craft.inertia_kg_m2, strict=True):
            scene.set_velocity(body, (0, 0, 0), axis)
            totals = scene.totals()
            np.testing.assert_allclose(totals.momentum_n_s, 0, atol=1e-9)
            expected = turn.apply(inertia * axis)
            np.testing.assert_allclose(totals.angular_momentum_n_m_s, expected, atol=1e-6)


def test_relative_motion_by_hand():
    chaser = state(position=(-10, 0.3, 0.4), velocity=(0.1, 0.03, 0.04), turn=(2, 0, 0))
    at = dk.relative(chaser, state(rate=(0, 0, 0)), face_m=4, port_m=5)
    assert at.range_m == pytest.approx(1) and at.lateral_m == pytest.approx(0.5)
    assert at.closing_m_s == pytest.approx(0.1) and at.lateral_m_s == pytest.approx(0.05)
    assert at.roll_deg == pytest.approx(2) and at.pitch_yaw_deg == pytest.approx(0, abs=1e-12)
    # Rolled a quarter turn, its own y axis is the target's z.
    chaser = state(position=(-9, 0, 0), turn=(90, 0, 0), rate=(0.1, 0.5, 0))
    at = dk.relative(chaser, state(rate=(0, 0, 0.5)), face_m=4, port_m=5)
    assert at.pitch_yaw_rate_deg_s == pytest.approx(0, abs=1e-12)
    chaser = state(position=(-9, 0, 0), rate=(0.1, 0.3, 0.4))
    at = dk.relative(chaser, state(), face_m=4, port_m=5)
    assert at.roll_rate_deg_s == pytest.approx(0.1)
    assert at.pitch_yaw_rate_deg_s == pytest.approx(0.5)
    assert at.lateral_m_s == pytest.approx(4 * math.radians(0.5))


def test_turning_together_is_not_relative_motion():
    turn, rate = Rotation.from_rotvec((20, -30, 40), degrees=True), np.array([1.0, 2.0, -3.0])
    arm = turn.apply([-9, 0, 0])
    swept = np.cross(turn.apply(np.radians(rate)), arm)
    target = state(turn=(20, -30, 40), rate=rate)
    chaser = state(position=arm, velocity=swept, turn=(20, -30, 40), rate=rate)
    at = dk.relative(chaser, target, face_m=4, port_m=5)
    np.testing.assert_allclose(list(vars(at).values()), 0, atol=1e-12)


@pytest.mark.parametrize(
    "limit",
    [
        {"closing_m_s": [0.08, 0.10]},
        {"closing_m_s": [0.05, 0.07]},
        {"lateral_m_s": 1e-6},
        {"pitch_yaw_rate_deg_s": 1e-6},
        {"roll_rate_deg_s": 1e-6},
        {"lateral_m": 0.045},
        {"pitch_yaw_deg": 1.7},
        {"roll_deg": 0.9},
    ],
)
def test_nothing_is_caught_outside_any_one_limit(limit):
    record = solve(document(capture_limits=limit, truth={"settle_s": 5.0}))
    assert record.outcome == "not_captured" and not record.passed
    assert not any(record.telemetry["latched"])
    failed = [c.name for c in record.checks if not c.passed]
    assert len(failed) == 1 and failed[0].startswith("capture")


def test_too_fast_bounces_off_and_still_keeps_its_momentum():
    record = solve(document(control={"contact_speed_m_s": 0.3}))
    assert record.outcome == "not_captured"
    assert record.telemetry["range_m"][-1] > 1
    assert all(c.passed for c in record.checks if c.name.startswith("free"))


def test_a_latch_that_does_not_hold_is_caught(monkeypatch):
    honest = dk._model
    weak = 'active="false" solref="50 1" solimp="0.01 0.01 0.001"'
    monkeypatch.setattr(dk, "_model", lambda s: honest(s).replace('active="false"', weak))
    record = solve(document())
    assert record.outcome == "latch_slipped" and not record.passed
    checks = {c.name: c.passed for c in record.checks}
    assert not checks["latch: worst slip"] and not checks["latch: worst twist"]


def test_an_outside_push_after_contact_is_caught(monkeypatch):
    class Nudged:
        """A tenth of a newton and a newton metre that no thruster was asked for."""

        def __init__(self, *args, **kwargs):
            self._scene = Scene(*args, **kwargs)

        def __getattr__(self, name):
            return getattr(self._scene, name)

        def push(self, site, force, torque):
            nudge = [force[0], force[1] + 0.1, force[2]]
            self._scene.push(site, nudge, [torque[0], torque[1] + 1.0, torque[2]])

    monkeypatch.setattr(dk, "Scene", Nudged)
    failed = {c.name for c in solve(document()).checks if not c.passed}
    assert failed >= {
        "free: momentum drift",
        "free: angular momentum drift",
        "joined: turn rate against momentum",
        "joined: energy against momentum",
    }


def test_still_moving_is_not_docked():
    record = solve(document(truth={"settle_s": 2.0}))
    assert record.outcome == "still_moving" and not record.passed


def test_the_ring_stays_on_the_target_while_it_gives(docked):
    log = {k: np.array(v) for k, v in docked.telemetry.items()}
    after = log["time_s"] > docked.results["contact_time_s"]
    assert log["stroke_m"][after].max() > 0.05
    assert np.abs(log["range_m"][after]).max() < 0.02


def test_the_recorded_force_is_what_moves_the_craft(docked):
    """Contact and latch pull against each other; only their sum passes between the craft."""
    log = {k: np.array(v) for k, v in docked.telemetry.items()}
    held = log["time_s"] > docked.results["contact_time_s"] + 0.2  # past the knock of the ring
    t, force = log["time_s"][held], log["contact_force_n"][held]
    momentum = 20_000 * log["target_velocity_m_s"][held]
    gained = np.diff(momentum, axis=0) / np.diff(t)[:, None]
    # Where the ring knocks on its stop, the force jumps between rows and their average is wrong.
    clear = log["stroke_m"][held] > 1e-3
    clear = clear[1:] & clear[:-1]
    assert clear.sum() > 50
    np.testing.assert_allclose(-(force[1:] + force[:-1])[clear] / 2, gained[clear], atol=0.1)
    assert np.linalg.norm(gained, axis=1).max() > 100
    assert np.linalg.norm(force[-1]) < 0.5  # at rest but for turning together


def test_the_half_step_run_is_another_run(docked):
    assert {c.name: c.value for c in docked.checks}["half step: the join moves"] > 0


def test_closes_in_only_when_lined_up():
    flight = dk.Approach(dk.Scenario.model_validate(head_on()))
    forward = {}
    for name, own in (
        ("lined up", state(position=(-10, 0, 0))),
        ("off to the side", state(position=(-10, 3, 0))),
        ("pointing away", state(position=(-10, 0, 0), turn=(20, 0, 0))),
    ):
        force, _ = flight.command(own, state())
        forward[name] = force[0]
    assert forward["lined up"] > 0.05
    assert forward["off to the side"] == pytest.approx(0, abs=1e-9)
    assert forward["pointing away"] == pytest.approx(0, abs=1e-9)


def test_the_corridor_is_the_scenarios_to_set():
    """On its edge: just inside it closes in, just outside it waits."""
    d = head_on()
    d["control"]["corridor"] = dict(radius_m=0.2, slope=0.5)
    s = dk.Scenario.model_validate(d)
    port = -s.target.port_m
    away = 4.0
    x = port - away - s.chaser.port_m - s.mechanism.travel_m
    for off, closes in ((2.19, True), (2.21, False)):
        force, _ = dk.Approach(s).command(state(position=(x, 0, off)), state())
        assert (force[0] > 0.05) == closes


def test_a_ring_that_drives_itself_is_caught(monkeypatch):
    honest = dk._model
    monkeypatch.setattr(
        dk, "_model", lambda s: honest(s).replace('damping="6300.0"', 'damping="-300.0"')
    )
    checks = {c.name: c.passed for c in solve(document(truth={"settle_s": 20.0})).checks}
    assert not checks["free: energy gained"]


def test_a_craft_must_say_how_big_it_is_drawn():
    for craft in ("chaser", "target"):
        d = document()
        del d[craft]["visual"]
        with pytest.raises(ValidationError, match="visual"):
            solve(d)


def test_never_arriving_is_a_failure():
    record = solve(document(truth={"give_up_s": 5.0}))
    assert record.outcome == "never_met" and not record.passed


@pytest.mark.parametrize(
    "changes",
    [
        {"chaser": {"mass_kg": 40}},
        {"chaser": {"inertia_kg_m2": [17000, 500, 500]}},
        {"truth": {"step_us": 20_000}},
        {"mechanism": {"travel_m": 0}},
        {"chaser": {"visual": {"body_radius_m": 1.8, "body_length_m": 7.1}}},
    ],
)
def test_nonsense_is_refused(changes):
    with pytest.raises((ValidationError, ValueError)):
        solve(document(**changes))
