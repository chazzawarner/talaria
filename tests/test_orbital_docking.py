"""Docking in orbit, against another plant, sums done apart, and faults put in on purpose."""

import math
from types import SimpleNamespace

import numpy as np
import pytest
from conftest import document as case
from conftest import fly_once
from pydantic import ValidationError
from scipy.spatial.transform import Rotation
from talaria_basilisk import RigidCraft, Scene
from talaria_contracts import ICRF, NS_PER_S, RigidTruth
from talaria_lab import proximity
from talaria_lab.problems import orbital_docking as od
from talaria_lab.problems import solve


def document(**changes):
    return case("orbital_docking", **changes)


def scenario(**changes):
    return od.Scenario.model_validate(document(**changes))


def failed(record):
    return [c.name for c in record.checks if not c.passed]


@pytest.fixture(autouse=True)
def _once(request, monkeypatch):
    fly_once(request, monkeypatch, od._Flown)


@pytest.fixture(scope="module")
def docked():
    return solve(document())


def test_docks_and_passes_every_check(docked):
    assert docked.outcome == "docked" and docked.passed
    assert docked.results["contact_closing_m_s"] == pytest.approx(0.08, abs=0.003)
    log = {k: np.array(v) for k, v in docked.telemetry.items()}
    after = log["time_s"] > docked.results["contact_time_s"] + 0.01
    assert not log["thruster_share"][after].any() and log["thruster_share"][~after].any()
    assert log["latched"][after].all() and not log["latched"][~after][:-1].any()
    # The chaser ends nose to nose with the port, and the ring is back where it began.
    # Struck 2 m from its centre, the target has tipped a little, so look along its own axes.
    turn = Rotation.from_quat(log["target_quaternion"][-1], scalar_first=True)
    at = turn.inv().apply(log["chaser_position_m"][-1])
    np.testing.assert_allclose(at, [23.8, 0, 2], atol=0.005)
    assert log["range_m"][-1] < 0.01 and log["hooked"][-1] == 1


def test_speeds_and_turn_rates_are_how_fast_places_and_attitudes_change(docked):
    log = {k: np.array(v) for k, v in docked.telemetry.items()}
    dt, v = np.diff(log["time_s"])[:, None], log["chaser_velocity_m_s"]
    gone = np.diff(log["chaser_position_m"], axis=0)
    # A pulse, or the blow at contact, can come at either end of a row.
    np.testing.assert_allclose(gone, (v[1:] + v[:-1]) / 2 * dt, atol=5e-3)
    assert np.abs(gone).max() > 0.03
    # Attitudes are among axes that turn once an orbit, about minus their y.
    turn = Rotation.from_quat(log["chaser_quaternion"], scalar_first=True)
    rate = math.sqrt(3.986004418e14 / 6.787e6**3)
    seen = log["chaser_omega_rad_s"] + turn.inv().apply([0, rate, 0])
    turned = (turn[:-1].inv() * turn[1:]).as_rotvec()
    np.testing.assert_allclose(turned, (seen[1:] + seen[:-1]) / 2 * dt, atol=1e-4)


def test_once_latched_the_ring_stays_put_in_the_port(docked):
    s, log = docked.scenario, {k: np.array(v) for k, v in docked.telemetry.items()}
    held = log["latched"] == 1
    chaser, target = (
        Rotation.from_quat(log[f"{name}_quaternion"][held], scalar_first=True)
        for name in ("chaser", "target")
    )
    ring = log["chaser_position_m"][held] + chaser.apply(log["ring_m"][held])
    at = target.inv().apply(ring) - s.target.port_m
    # Caught a little to one side, there it stays, but for a hair's give in the latch.
    np.testing.assert_allclose(at, at[:1].repeat(len(at), 0), atol=5e-4)
    aside = docked.results["contact_lateral_m"]
    np.testing.assert_allclose([at[0, 0], np.hypot(*at[0, 1:])], [od.PLATE_M, aside], atol=5e-4)
    tilt = Rotation.from_rotvec(log["ring_tilt_deg"][held], degrees=True)
    against = np.degrees((target.inv() * chaser * tilt * od.FACING_BACK.inv()).as_rotvec())
    # Contact twists the latch by a hundredth of a degree, and so does the ring as it is drawn back
    # onto its stop. Look between the two.
    since = log["time_s"] - docked.results["contact_time_s"]
    quiet = (since > 3) & (since < s.mechanism.retracted_s)
    against = against[quiet[held]]
    assert len(against) > 100
    np.testing.assert_allclose(against, against[-1:].repeat(len(against), 0), atol=2e-3)
    assert np.abs(log["ring_tilt_deg"]).max() > 8e-3  # or that would show nothing
    # The stroke is how far it has been pushed back from where it stands ready.
    out = s.chaser.port_m + s.mechanism.travel_m - od.PLATE_M
    np.testing.assert_allclose(log["stroke_m"], out - log["ring_m"][:, 0], atol=1e-5)
    assert log["stroke_m"].max() > 0.29


def test_until_it_is_drawn_back_the_ring_is_pushed_by_its_spring_and_damper(docked):
    m, log = docked.scenario.mechanism, {k: np.array(v) for k, v in docked.telemetry.items()}
    since = log["time_s"] - docked.results["contact_time_s"]
    rows = (since > 0.5) & (since < m.settle_s - 0.5)
    asked = m.stiffness_n_m * log["stroke_m"] + m.damping_n_s_m * log["closing_m_s"]
    size = np.linalg.norm(log["contact_force_n"], axis=1)
    # The ring's own mass takes a little of it.
    np.testing.assert_allclose(size[rows], np.abs(asked[rows]), atol=0.02 * size[rows].max())
    assert size[rows].max() > 300


def test_the_whole_moves_on_as_one_craft(docked):
    """The two ran into each other at a known speed; what they do afterwards is plain momentum."""
    m1, m2 = 12519, 419725
    v = docked.results["contact_closing_m_s"]
    log = {
        k: np.array(docked.telemetry[k]) for k in ("time_s", "target_icrf_m", "chaser_position_m")
    }
    t, icrf = log["time_s"], log["target_icrf_m"]
    s = scenario()
    rate = math.sqrt(s.orbit.mu_m3_s2 / s.orbit.radius_m**3)
    # Along the orbit, how far the centre of the pair is from where the target would have been.
    along = s.orbit.radius_m * (np.arctan2(icrf[:, 1], icrf[:, 0]) - rate * t)
    centre = along + m1 / (m1 + m2) * log["chaser_position_m"][:, 0]
    after = (t > docked.results["contact_time_s"]) & (t < docked.results["contact_time_s"] + 30)
    slope = np.polyfit(t[after], centre[after], 1)[0]
    # The push also bends the orbit, but over half a minute that changes little.
    assert slope == pytest.approx(-m1 * v / (m1 + m2), rel=0.02)


def test_the_model_has_the_masses_and_inertia_asked_for():
    s = scenario()
    level = Rotation.identity()
    places = {"target": (np.zeros(3), level), "chaser": (np.array([30.0, 0, 0]), od.FACING_BACK)}
    scene = Scene(od._model(s, places), gravity_m_s2=(0, 0, 0), step_ns=1000, sites=[])
    assert scene.totals().mass_kg == pytest.approx(s.chaser.mass_kg + s.target.mass_kg)
    for body, inertia in (
        ("chaser", np.diag(s.chaser.inertia_kg_m2)),
        ("target", s.target.inertia),
    ):
        turn = Rotation.from_quat(scene.body(body).quaternion, scalar_first=True)
        for axis in np.eye(3):
            scene.set_velocity(body, (0, 0, 0), axis)
            t = scene.totals()
            np.testing.assert_allclose(t.momentum_n_s, 0, atol=1e-9)
            np.testing.assert_allclose(
                t.angular_momentum_n_m_s, turn.apply(inertia @ axis), rtol=1e-9, atol=1e-4
            )
        scene.set_velocity(body, (0, 0, 0), (0, 0, 0))


def replay_apart(flown, until_s):
    """The same pulses given blindly to two spacecraft that know nothing of each other."""
    s = flown.s
    rate = math.sqrt(s.orbit.mu_m3_s2 / s.orbit.radius_m**3)
    r, v = np.array([s.orbit.radius_m, 0, 0]), np.array([0, rate * s.orbit.radius_m, 0])
    axes, turning = od.lvlh(r, v)
    log, crafts = flown.log, []
    for body, craft, place in (
        ("chaser", s.chaser, np.array(log["chaser_position_m"][0])),
        ("target", s.target, np.zeros(3)),
    ):
        turn = Rotation.from_matrix(axes.T) * Rotation.from_quat(
            log[f"{body}_quaternion"][0], scalar_first=True
        )
        here = axes.T @ place
        start = RigidTruth(
            0, r + here, v + np.cross(turning, here), turn.as_quat(scalar_first=True),
            turn.inv().apply(turning), craft.mass_kg, ICRF,
        )  # fmt: skip
        crafts.append(
            RigidCraft(
                start, dry_mass_kg=1, inertia_kg_m2=craft.inertia_kg_m2,
                planet_mu_m3_s2=s.orbit.mu_m3_s2,
            )
        )  # fmt: skip
    chaser, target = crafts
    jets = s.chaser.thrusters
    for ticks, torque in flown.orders[: round(until_s * 1000 / jets.window_ms)]:
        for tick in range(jets.ticks):
            on = od._on(ticks, jets.ticks, tick)
            wrench = jets.wrenches @ on
            until = chaser.state.time_ns + jets.tick_ms * 1_000_000
            chaser.step(until, wrench[:3], wrench[3:])
            target.step(until, (0, 0, 0), torque)
    axes, _ = od.lvlh(target.state.position_m, target.state.velocity_m_s)
    return axes @ (chaser.state.position_m - target.state.position_m), chaser.state, target.state


PLAIN = {"cross_inertia_kg_m2": [0, 0, 0]}  # the other plant wants the main axes


def test_two_separate_spacecraft_given_the_same_pulses_go_the_same_way():
    flown = od._Flown(scenario(target=PLAIN))
    at, _, _ = replay_apart(flown, 25.0)
    k = flown.log["time_s"].index(25.0)
    # The ring hangs on springs in one and is part of a solid craft in the other.
    np.testing.assert_allclose(at, flown.log["chaser_position_m"][k], atol=1e-4)


def test_that_comparison_sees_a_thruster_pointing_the_wrong_way(monkeypatch):
    flown = od._Flown(scenario(target=PLAIN))
    k = flown.log["time_s"].index(25.0)
    honest = od._on
    monkeypatch.setattr(od, "_on", lambda *a: honest(*a)[::-1])
    at, _, _ = replay_apart(flown, 25.0)
    assert np.abs(at - flown.log["chaser_position_m"][k]).max() > 0.01


def test_it_crosses_from_below_to_in_front():
    flight = case("orbital_docking")["flight"]
    phases = [
        {"name": "below", "kind": "hold", "to_m": [0, 0, 40], "duration_s": 5},
        {"name": "crossing", "kind": "transfer", "to_m": [15, 0, 0], "duration_s": 200},
        {"name": "in_front", "kind": "hold", "to_m": [15, 0, 0], "duration_s": 60},
        *flight["phases"][1:],
    ]
    d = document(flight={"phases": phases}, truth={"give_up_s": 266}, gates={"keep_out_m": 20})
    record = solve(d)
    assert record.outcome == "never_met" and failed(record) == []
    d["gates"]["keep_out_m"] = 60
    assert failed(solve(d)) == ["keep-out sphere: entered too soon by"]


def test_a_port_believed_to_be_elsewhere_is_missed():
    record = solve(document(flight={"aim_error_m": [0.15, 0]}))
    assert record.outcome == "not_captured" and not record.passed
    assert failed(record) == ["capture: lateral offset"]
    assert not any(record.telemetry["latched"]) and not any(record.telemetry["hooked"])
    assert record.telemetry["closing_m_s"][-1] < 0  # on its way out again


def test_what_is_plotted_follows_from_where_the_craft_are():
    """Range, offset, angle and propellant, worked out again from the other signals."""
    s = scenario(flight={"aim_error_m": [0.15, 0]})
    log = {k: np.array(v) for k, v in solve(s.model_dump(by_alias=True)).telemetry.items()}
    chaser = Rotation.from_quat(log["chaser_quaternion"], scalar_first=True)
    target = Rotation.from_quat(log["target_quaternion"], scalar_first=True)
    nose = log["chaser_position_m"] + chaser.apply([s.chaser.port_m, 0, 0])
    gap = target.inv().apply(nose) - s.target.port_m
    np.testing.assert_allclose(log["range_m"], np.linalg.norm(gap, axis=1), atol=1e-5)
    np.testing.assert_allclose(log["lateral_m"], np.hypot(gap[:, 1], gap[:, 2]), atol=1e-5)
    assert log["lateral_m"].max() > 0.1  # or this would show nothing
    turned = np.degrees((target.inv() * chaser * od.FACING_BACK.inv()).magnitude())
    np.testing.assert_allclose(log["misaligned_deg"], turned, atol=1e-3)
    spans = np.diff(log["time_s"], prepend=0.0)
    fired_s = (log["thruster_share"].sum(axis=1) * spans).cumsum()
    np.testing.assert_allclose(
        log["propellant_used_kg"], fired_s * 400 / (300 * 9.80665), atol=1e-4
    )


def test_too_fast_is_not_caught():
    phases = case("orbital_docking")["flight"]["phases"]
    phases[1]["speed_m_s"] = 0.15
    record = solve(document(flight={"phases": phases, "acceleration_m_s2": 0.03}))
    assert record.outcome == "not_captured"
    assert failed(record) == ["capture: closing speed from 0.075 m/s"]


def test_flight_software_sees_only_navigation(monkeypatch):
    """Move what navigation says of the chaser, and the craft moves the other way."""
    honest = od.ideal_rigid_navigation

    def shifted(truth):
        if truth.mass_kg > 1e5:
            return honest(truth)
        moved = RigidTruth(
            truth.time_ns, truth.position_m + [0, 0, 0.05], truth.velocity_m_s, truth.quaternion,
            truth.omega_rad_s, truth.mass_kg, ICRF,
        )  # fmt: skip
        return honest(moved)

    monkeypatch.setattr(od, "ideal_rigid_navigation", shifted)
    phases = case("orbital_docking")["flight"]["phases"]
    phases[0]["duration_s"] = 60
    record = solve(document(flight={"phases": phases}, truth={"give_up_s": 60}))
    # ICRF's z is up out of the orbit's plane, and LVLH's y points the other way.
    assert record.telemetry["chaser_position_m"][-1][1] == pytest.approx(0.05, abs=0.01)


# Each check, against the fault it is there for.


def caught(monkeypatch, name, fake, **changes):
    monkeypatch.setattr(od, name, fake)
    return solve(document(**changes))


def test_a_latch_that_gives_is_caught(monkeypatch):
    honest = od._model
    weak = 'body1="ring" body2="target" active="false" solref="50 1" solimp="0.01 0.01 0.001"'
    strong = 'body1="ring" body2="target" active="false"'
    record = caught(monkeypatch, "_model", lambda *a: honest(*a).replace(strong, weak))
    assert record.outcome == "latch_slipped"
    assert "latch: worst slip" in failed(record)


def test_a_push_from_nowhere_is_caught(monkeypatch):
    honest = Scene.drive

    class Leaky:
        """A ring motor whose reaction is lost: it pushes on the chaser from outside."""

        @staticmethod
        def in_orbit(*args, **kwargs):
            return Shim(Scene.in_orbit(*args, **kwargs))

    class Shim:
        def __init__(self, scene):
            self._scene = scene

        def __getattr__(self, name):
            return getattr(self._scene, name)

        def drive(self, joint, effort):
            honest(self._scene, joint, effort)
            self._scene.push("thrusters", (effort * 1e-3, 0, 0), (0, 0, 0))

    record = caught(monkeypatch, "Scene", Leaky)
    assert "free: momentum against the tide" in failed(record)


def test_a_planet_left_out_of_the_books_is_caught(monkeypatch):
    honest = od._Flown.outside
    monkeypatch.setattr(od._Flown, "outside", lambda f: (np.zeros(3), honest(f)[1]))
    assert "free: momentum against the tide" in failed(solve(document()))


def test_a_ring_too_weak_for_its_load_and_reach_is_caught():
    soft = {"stiffness_n_m": 50, "damping_n_s_m": 100}
    assert "ring: peak stroke" in failed(solve(document(mechanism=soft)))
    assert failed(solve(document(mechanism={"peak_load_n": 300}))) == ["ring: peak load"]


@pytest.mark.half_step
def test_steps_too_long_for_the_ring_are_caught(monkeypatch):
    """The second flight is meant to show the first one's steps were short enough."""
    honest = od._Flown

    def second_drifts(s, finer=1, repeat=None):
        out = honest(s, finer, repeat)
        if repeat:
            out.contact_s += 0.06
        return out

    record = caught(monkeypatch, "_Flown", second_drifts)
    assert failed(record) == ["half step: contact comes sooner or later"]


def test_a_hold_that_is_not_kept_is_caught(monkeypatch):
    """A pilot that forgets the tide sags away from its place, 200 m below the orbit."""
    monkeypatch.setattr(proximity, "tide", lambda r, v, n: np.zeros(3))
    d = document(flight={"bandwidth_rad_s": 0.02}, truth={"give_up_s": 151})
    d["flight"]["phases"][0]["duration_s"] = 150
    d["target"]["port_m"] = [20, 0, 200]
    assert "hold: waiting ends off its place" in failed(solve(d))


def test_the_real_flight_is_compared_at_its_own_times():
    readings = [[200, 22.0], [100, 12.0], [70, 9.0], [0, 0.0]]
    far, near = document()["flight"]["phases"], document()["flight"]["phases"]
    far[0]["to_m"], near[0]["to_m"] = [20, 0, 0], [9.9, 0, 0]
    s = scenario(reference={"source": "made up", "range": readings}, flight={"phases": far})
    log = {"time_s": [0.0, 200.0, 250.0], "range_m": [20.0, 0.0, 0.0]}  # 0.1 m/s, contact at 200
    np.testing.assert_allclose(od.against_reference(s, log, 200.0), [-2, -2, -2, 0], atol=1e-9)
    away = np.array(log["range_m"])
    assert od.last_ten_metres_s(np.array(log["time_s"]), away, 200.0) == pytest.approx(100)
    with pytest.raises(ValidationError, match="beyond 10 m"):
        scenario(reference={"source": "", "range": readings[::-1]}, flight={"phases": far})
    with pytest.raises(ValidationError, match="start beyond 10 m"):
        scenario(
            reference={"source": "", "range": readings},
            flight={"phases": [near[0] | {"to_m": [9.9, 2, 0]}, *near[1:]], "aim_error_m": [-2, 0]},
        )
    with pytest.raises(ValidationError, match="start beyond 10 m"):
        scenario(reference={"source": "", "range": readings}, flight={"phases": near})


@pytest.mark.parametrize(
    "section, wrong, complaint",
    [
        ("target", {"cross_inertia_kg_m2": [2e8, 0, 0]}, "no solid body"),
        ("mechanism", {"retracted_s": 10}, "later than settle_s"),
        ("truth", {"step_ms": 15}, "whole number of steps"),
    ],
)
def test_nonsense_is_refused(section, wrong, complaint):
    with pytest.raises(ValidationError, match=complaint):
        scenario(**{section: wrong})


def test_a_run_repeats_itself_exactly(docked):
    assert solve(document()).telemetry_sha256 == docked.telemetry_sha256
    assert docked.results["contact_time_s"] * NS_PER_S % 5e6 == pytest.approx(0, abs=1)


@pytest.mark.parametrize("degrees", [0, 1e-4, 0.5, 90, 179])
def test_a_grip_sees_how_far_one_craft_slides_and_turns_against_the_other(degrees):
    first = Rotation.from_rotvec([20, -30, 40], degrees=True)
    joint = Rotation.from_rotvec([5, 60, -10], degrees=True)
    twist = Rotation.from_rotvec(degrees * np.array([0.6, 0, -0.8]), degrees=True)

    def pose(turn, at):
        return SimpleNamespace(quaternion=turn.as_quat(scalar_first=True), position_m=at)

    bodies = {"one": pose(first * joint, first.apply([3, 1, 0])), "other": pose(first, np.zeros(3))}
    grip = od._Grip(SimpleNamespace(body=bodies.__getitem__), "one", "other")
    # Both are then carried off together, which is no slip.
    moved, there = Rotation.from_rotvec([-70, 10, 25], degrees=True), np.array([7.0, -8, 9])
    bodies["one"] = pose(moved * twist * joint, there + moved.apply([3, 1, 0.02]))
    bodies["other"] = pose(moved, there)
    grip.watch()
    assert grip.slip_deg == pytest.approx(degrees, abs=1e-9)
    assert grip.slip_m == pytest.approx(0.02)
