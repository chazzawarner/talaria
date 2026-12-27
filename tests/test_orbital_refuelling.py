"""Refuelling in orbit, against sums done apart, and with faults put in on purpose."""

import math

import numpy as np
import pytest
from conftest import document as case
from conftest import fly_once
from pydantic import ValidationError
from scipy.spatial.transform import Rotation
from talaria_basilisk import Scene
from talaria_contracts import RigidTruth
from talaria_lab.problems import orbital_refuelling as ref
from talaria_lab.problems import solve
from talaria_lab.tanks import FACING, StackOrders, StackPilot, joined
from talaria_lab.thrusters import Allocator

DRY_KG, APART_M, JET_N, JET_KG_S = 154_000, 9.7, 2500, 2500 / (70 * 9.80665)
SPOTS_KG_M = np.array([1141, 423]) * np.pi * 4.5**2  # of depth, oxygen and methane
BOTTOMS_M = np.array([6.0, 21.5])
SHARES = np.array([3.6, 1.0]) / 4.6


def document(**changes):
    return case("orbital_refuelling", **changes)


def scenario(**changes):
    return ref.Scenario.model_validate(document(**changes))


def failed(record):
    return [c.name for c in record.checks if not c.passed]


def arrays(record):
    return {k: np.array(v) for k, v in record.telemetry.items()}


def turns(log, ship):
    return Rotation.from_quat(log[f"{ship}_quaternion"], scalar_first=True)


@pytest.fixture(autouse=True)
def _once(request, monkeypatch):
    fly_once(request, monkeypatch, ref._Flown)


@pytest.fixture(scope="module")
def filled():
    # The probes are aimed a little to one side, and the ships are free to drift for a while, so
    # that nothing that is recorded is nought only because all is well.
    return solve(document(flight={"aim_error_m": [0.05, 0.03]}))


@pytest.fixture(scope="module")
def log(filled):
    return arrays(filled)


@pytest.fixture(scope="module")
def at(filled, log):
    """Rows of the record by when they are."""

    def rows(start, end=None, after=0.0, before=0.0):
        t, r = log["time_s"], filled.results
        begin = r.get(start, 0.0) + after
        finish = (r[end] if end else t[-1]) - before
        return (t >= begin - 1e-6) & (t <= finish + 1e-6)

    return rows


def test_it_fills_the_target_and_passes_every_check(filled):
    assert filled.outcome == "refuelled" and filled.passed, failed(filled)
    assert filled.results["moved_kg"] == pytest.approx(2000, abs=0.01)


def test_the_ships_end_side_by_side_with_their_noses_the_same_way(log):
    target, chaser = turns(log, "target"), turns(log, "chaser")
    apart = target.inv().apply(log["chaser_position_m"])[-1]
    # Where it was aimed: 5 cm and 3 cm off, along the target's y and z.
    np.testing.assert_allclose(apart, [APART_M, 0.05, 0.03], atol=0.01)
    np.testing.assert_allclose(chaser.apply([0, 0, 1])[-1], target.apply([0, 0, 1])[-1], atol=1e-3)
    # The target lies with its ports to the planet and its nose along the orbit.
    np.testing.assert_allclose(target.apply([1, 0, 0])[-1], [0, 0, 1], atol=5e-3)
    np.testing.assert_allclose(target.apply([0, 0, 1])[-1], [1, 0, 0], atol=5e-3)


def test_what_is_shown_of_the_meeting_follows_from_where_the_ships_are(log):
    target, chaser = turns(log, "target"), turns(log, "chaser")
    face = log["chaser_position_m"] + chaser.apply([APART_M / 2, 0, 0])
    gap = target.inv().apply(face) - [APART_M / 2, 0, 0]
    np.testing.assert_allclose(log["range_m"], gap[:, 0], atol=1e-5)
    np.testing.assert_allclose(log["lateral_m"], np.hypot(gap[:, 1], gap[:, 2]), atol=1e-5)
    turned = np.degrees((target.inv() * chaser * FACING.inv()).magnitude())
    np.testing.assert_allclose(log["misaligned_deg"], turned, atol=1e-4)
    assert turned.max() > 1e-3 and log["lateral_m"].max() > 0.05
    off = np.degrees((target * ref.TARGET_ATTITUDE.inv()).magnitude())
    np.testing.assert_allclose(log["attitude_error_deg"], off, atol=1e-4)
    assert off.max() > 0.03


def test_speeds_are_how_fast_places_change(log):
    t = log["time_s"]
    gone = np.diff(log["chaser_position_m"], axis=0)
    mean = (log["chaser_velocity_m_s"][1:] + log["chaser_velocity_m_s"][:-1]) / 2
    np.testing.assert_allclose(gone, mean * np.diff(t)[:, None], atol=2e-3)
    np.testing.assert_allclose(
        gone.sum(axis=0), (mean * np.diff(t)[:, None]).sum(axis=0), atol=5e-3
    )
    nearing = (log["closing_m_s"][1:] + log["closing_m_s"][:-1]) / 2 * np.diff(t)
    np.testing.assert_allclose(-np.diff(log["range_m"]), nearing, atol=2e-3)
    assert log["closing_m_s"].max() > 0.045


def test_turn_rates_are_how_fast_attitudes_change(log):
    """Those are among axes that turn once an orbit, about minus their y."""
    t, rate = log["time_s"], math.sqrt(3.986004418e14 / 6.728e6**3)
    for ship in ("chaser", "target"):
        turn = turns(log, ship)
        turned = (turn[:-1].inv() * turn[1:]).as_rotvec()
        seen = log[f"{ship}_omega_rad_s"] + turn.inv().apply([0, rate, 0])
        mean = (seen[1:] + seen[:-1]) / 2
        np.testing.assert_allclose(turned, mean * np.diff(t)[:, None], atol=1e-4)
        np.testing.assert_allclose(
            np.linalg.norm(log[f"{ship}_omega_rad_s"], axis=1), rate, rtol=0.3
        )


def test_the_target_goes_round_the_planet(log):
    t, icrf = log["time_s"], log["target_icrf_m"]
    angle = np.arctan2(icrf[:, 1], icrf[:, 0])
    rate = math.sqrt(3.986004418e14 / 6.728e6**3)
    np.testing.assert_allclose(np.linalg.norm(icrf, axis=1), 6.728e6, atol=5)
    np.testing.assert_allclose(angle, rate * t, atol=3e-6)


def test_the_push_along_the_orbit_is_what_the_thrusters_that_fired_give(filled, log, at):
    """How fast the pair's middle gathers speed, from where it is, against pulses times thrust."""
    t, icrf = log["time_s"], log["target_icrf_m"]
    rate = math.sqrt(3.986004418e14 / 6.728e6**3)
    along = 6.728e6 * (np.arctan2(icrf[:, 1], icrf[:, 0]) - rate * t)
    middle = turns(log, "chaser").apply(log["balance_m"]) + log["chaser_position_m"]
    rows = at("transferring_starts_s", "finishing_starts_s")
    fit = np.polyfit(t[rows], (along + middle[:, 0])[rows], 2)
    ships = scenario().ship.thrusters
    pushed = 0.0
    spans = np.diff(t, prepend=0.0)
    for ship in ("chaser", "target"):
        pushed += (log[f"{ship}_thruster_share"] @ ships.wrenches[2] * spans)[rows][1:].sum()
    lasts = t[rows][-1] - t[rows][0]
    kg = 2 * DRY_KG + 60_000
    assert 2 * fit[0] == pytest.approx(pushed / lasts / kg, rel=0.03)
    assert 2 * fit[0] == pytest.approx(0.0098, rel=0.03)


def test_every_kilogram_is_somewhere(filled, log, at):
    """Fired time is propellant burnt, and flow over time is propellant moved."""
    t = log["time_s"]
    spans = np.diff(t, prepend=0.0)
    for k, (ship, sign) in enumerate((("chaser", -1), ("target", 1))):
        burnt = (log[f"{ship}_thruster_share"].sum(axis=1) * spans).cumsum() * JET_KG_S
        np.testing.assert_allclose(log["propellant_used_kg"][:, k], burnt, atol=1e-3)
        assert burnt[-1] > 10
        start = np.array([40_000, 20_000][k]) * SHARES
        now = start - burnt[:, None] * SHARES + sign * crossed(t, filled.results)[:, None] * SHARES
        np.testing.assert_allclose(log[f"{ship}_propellant_kg"], now, atol=0.01)


def crossed(t, results):
    """2 s to open, 8 s at 200 kg/s, 2 s to close."""
    s = np.clip(t - results["transferring_starts_s"], 0, 12)
    return np.where(s < 2, 50 * s**2, np.where(s < 10, 200 * s - 200, 2000 - 50 * (12 - s) ** 2))


def test_the_valves_open_and_close_as_told(filled, log):
    since = log["time_s"] - filled.results["transferring_starts_s"]
    wanted = np.interp(since, [0, 2, 10, 12], [0, 200, 200, 0])
    np.testing.assert_allclose(log["flow_kg_s"], wanted[:, None] * SHARES, atol=1e-3)
    assert log["flow_kg_s"].max() > 150


def test_liquid_lies_at_the_bottom_at_its_depth_once_pushed(log, at):
    rows = at("transferring_starts_s", "finishing_starts_s")
    for ship in ("chaser", "target"):
        deep = log[f"{ship}_propellant_kg"] / SPOTS_KG_M
        np.testing.assert_allclose(
            log[f"{ship}_liquid_m"][rows], (BOTTOMS_M + deep / 2)[rows], atol=0.03
        )
        assert (
            log[f"{ship}_liquid_m"][0, 0] > (BOTTOMS_M + deep / 2)[0, 0] + 0.2
        )  # but not at first


def test_the_balance_is_where_the_masses_put_it(filled, log):
    """By hand from the layers' heights: the probes' own place counts in the ship's dry figures."""
    kg = {
        s: np.column_stack([log[f"{s}_propellant_kg"], np.full(len(log["phase"]), DRY_KG)])
        for s in ref.SHIPS
    }
    high = {
        s: np.column_stack([log[f"{s}_liquid_m"] - 20.8, np.zeros(len(log["phase"]))])
        for s in ref.SHIPS
    }
    total = sum(k.sum(axis=1) for k in kg.values())
    own = (kg["chaser"] * high["chaser"]).sum(axis=1)[:, None] * [0, 0, 1]
    target, chaser = turns(log, "target"), turns(log, "chaser")
    aside = chaser.inv().apply(-log["chaser_position_m"]) * kg["target"].sum(axis=1)[:, None]
    up = (kg["target"] * high["target"]).sum(axis=1)[:, None] * (chaser.inv() * target).apply(
        [0, 0, 1]
    )
    np.testing.assert_allclose(log["balance_m"], (own + aside + up) / total[:, None], atol=2e-3)


def test_the_probes_give_and_come_back(filled, log, at):
    """They wait at the docking plane, and are pushed in by the target at first contact."""
    s = scenario()
    middle = np.array([APART_M / 2, 0, (34.5 + 2.55) / 2 - 20.8])
    before = log["time_s"] < filled.results["contact_time_s"] - 0.1
    np.testing.assert_allclose(
        log["probes_m"][before], np.tile(middle, (before.sum(), 1)), atol=1e-3
    )
    held = at("contact_time_s", after=0.2)
    # Latched, the frame stays where it met the target, so it moves as the target does.
    target, chaser = turns(log, "target"), turns(log, "chaser")
    turn = chaser.inv() * target
    here = turn.apply([APART_M / 2, 0, middle[2]]) - chaser.inv().apply(log["chaser_position_m"])
    moved = here - log["probes_m"]
    np.testing.assert_allclose(moved[held], np.tile(moved[held][-1], (held.sum(), 1)), atol=2e-3)
    assert np.ptp(log["probes_m"][:, 0]) == pytest.approx(filled.results["peak_stroke_m"], abs=2e-3)
    assert np.ptp(log["probes_m"][:, 0]) > 0.02 and s.mechanism.travel_m > 0.2
    lean = (turn * FACING.inv()).as_rotvec(degrees=True)
    slip = (log["probes_tilt_deg"] - lean)[held]
    np.testing.assert_allclose(slip, np.tile(slip[-1], (held.sum(), 1)), atol=2.5e-3)
    assert np.ptp(lean[held], axis=0).max() > 5e-3


def test_the_springs_behind_the_probes_give_the_force_between_the_ships(filled, log, at):
    """k x + c v from the frame's place, once its own small mass has settled into the motion."""
    m = scenario().mechanism
    rows = np.flatnonzero(at("contact_time_s", "locked_s", after=0.5, before=11))
    t, x = log["time_s"], log["probes_m"][:, 0] - APART_M / 2
    speed = np.gradient(x, t)
    wanted = m.stiffness_n_m * x + m.damping_n_s_m * speed
    wanted[1:] = (wanted[1:] + wanted[:-1]) / 2  # the record holds means since the last row
    np.testing.assert_allclose(log["joint_force_n"][rows, 0], wanted[rows], atol=150)
    assert abs(wanted[rows]).max() > 1000


def test_once_locked_the_force_between_them_is_what_moves_the_target(monkeypatch):
    """With only the chaser pushing, on both its engines that face aft, all the time."""
    pushing = StackOrders((0,) * 8 + (25, 0, 0, 25), (0,) * 12, False)
    monkeypatch.setattr(StackPilot, "command", lambda *_: pushing)
    record = solve(document())
    late = np.array(record.telemetry["time_s"]) > record.results["finishing_starts_s"]
    forces = np.array(record.telemetry["joint_force_n"])[late]
    push = 2 * 2500 * 0.985
    # Pushed off centre, the pair also turns, and the target on the far side lags for it.
    ship = scenario().ship
    parts = []
    for kg, x in ((40_000, 0.0), (20_000, APART_M)):
        mass, centre, inertia = ship.settled(kg)
        parts.append((mass, centre + [x, 0, 0], inertia))
    whole, centre, inertia = joined(parts)
    mass, at_target, _ = parts[1]
    turning = push * centre[0] / inertia[1, 1]
    gathers = push / whole - turning * (at_target - centre)[0]
    assert forces[:, 2].mean() == pytest.approx(-mass * gathers, rel=0.02)


def test_marks_and_phases_change_when_they_should(filled, log):
    t, r = log["time_s"], filled.results
    names = filled.backend["phases"]
    assert names == ["waiting", "closing", "coming_to_rest", *ref.STAGES]
    marks = [r[f"{n}_starts_s"] for n in names if n != "coming_to_rest"]
    marks.insert(2, r["contact_time_s"])
    marks[0] = -1
    past = t[:, None] - np.array(marks)
    clear = np.abs(past).min(axis=1) > 0.03  # a stage begins between one row and the next
    np.testing.assert_array_equal(log["phase"][clear], (past[clear] > 0).sum(axis=1) - 1)
    assert log["phase"][-1] == 6
    clear = np.abs(t - r["contact_time_s"]) > 0.03
    np.testing.assert_array_equal(log["latched"][clear], (t > r["contact_time_s"])[clear])
    clear = np.abs(t - r["locked_s"]) > 0.03
    np.testing.assert_array_equal(log["locked"][clear], (t > r["locked_s"])[clear])
    # Between the two nothing fires.
    coasting = (t > r["contact_time_s"] + 0.03) & (t < r["locked_s"] + 0.03)
    for ship in ref.SHIPS:
        assert not log[f"{ship}_thruster_share"][coasting].any()


def test_the_model_weighs_what_was_asked_for():
    s = scenario()
    level = Rotation.identity()
    places = {"target": (np.zeros(3), level), "chaser": (np.array([30.0, 0, 0]), FACING)}
    scene = Scene(ref._model(s, places), gravity_m_s2=(0, 0, 0), step_ns=1000, sites=[])
    assert scene.totals().mass_kg == pytest.approx(2 * DRY_KG + 60_000)
    for body, load in (("chaser", s.chaser), ("target", s.target)):
        kg = load.propellant_kg * SHARES
        deep = kg / SPOTS_KG_M
        tops = np.array([21.5, 32.9])
        high = BOTTOMS_M + deep / 2 + load.afloat * (tops - BOTTOMS_M - deep) - 20.8
        inertia = np.diag([4.15e7, 4.15e7, 3.2e6])
        inertia += np.diag([1, 1, 0]) * (kg * (3 * 4.5**2 + deep**2) / 12 + kg * high**2).sum()
        inertia[2, 2] += (kg * 4.5**2 / 2).sum()
        turn = Rotation.from_quat(scene.body(body).quaternion, scalar_first=True)
        for axis in np.eye(3):
            place = np.array(scene.body(body).position_m)
            scene.set_velocity(body, (0, 0, 0), axis)
            t = scene.totals()
            swept = turn.apply(np.cross(axis, [0, 0, (kg * high).sum()]))
            np.testing.assert_allclose(t.momentum_n_s, swept, atol=1e-6)
            about = t.angular_momentum_n_m_s - np.cross(place, t.momentum_n_s)
            np.testing.assert_allclose(about, turn.apply(inertia @ axis), rtol=1e-9, atol=1e-3)
        scene.set_velocity(body, (0, 0, 0), (0, 0, 0))


# Each check, against the fault it is there for.


def caught(monkeypatch, name, fake, **changes):
    monkeypatch.setattr(ref, name, fake)
    return solve(document(**changes))


def test_valves_opened_over_falling_liquid_draw_gas():
    record = solve(document(chaser={"afloat": 0.5}, stack={"settle_s": 3}))
    assert record.outcome == "drew_gas" and not record.passed
    # Ten seconds and a half of flow, all of it missed: the liquid has 7 m to fall.
    assert "transfer: valves open with an outlet uncovered" in failed(record)
    assert record.results["moved_kg"] < 1


def test_a_port_believed_to_be_elsewhere_is_missed():
    record = solve(document(flight={"aim_error_m": [0.25, 0]}))
    assert record.outcome == "not_captured"
    assert failed(record) == ["corridor: angle off the axis", "capture: lateral offset"]
    assert not any(record.telemetry["latched"]) and not any(record.telemetry["locked"])


def test_locks_wait_for_the_ships_to_be_still():
    slack = {"damping_n_s_m": 500, "tilt_damping_n_m_s_rad": 1e5}
    record = solve(document(mechanism=slack))
    assert record.outcome == "not_locked" and not any(record.telemetry["locked"])


def test_valves_that_never_open_leave_it_short(monkeypatch):
    honest = StackPilot.command

    def shut(pilot, own, other):
        orders = honest(pilot, own, other)
        return StackOrders(orders.chaser, orders.target, False)

    monkeypatch.setattr(StackPilot, "command", shut)
    record = solve(document())
    assert record.outcome == "fell_short"
    assert failed(record) == ["transfer: moved, off the plan"]


def test_a_pilot_that_thinks_the_balance_stays_put_is_caught(monkeypatch):
    monkeypatch.setattr(Allocator, "balance_about", lambda *_: None)
    record = solve(document(gates={"attitude_deg": 0.3}, stack={"settle_s": 40}))
    assert record.outcome == "lost_attitude"
    assert "joined: worst attitude error" in failed(record)


def test_flight_software_sees_only_navigation(monkeypatch):
    """Gauges that read 20 t too little in the tanker put the balance elsewhere."""
    honest = ref.ideal_rigid_navigation

    def light(truth):
        less = 20_000 if truth.mass_kg > 190_000 else 0
        return honest(RigidTruth(
            truth.time_ns, truth.position_m, truth.velocity_m_s, truth.quaternion,
            truth.omega_rad_s, truth.mass_kg - less, truth.frame,
        ))  # fmt: skip

    told = solve(document()).telemetry["target_thruster_share"][-60:]
    monkeypatch.setattr(ref, "ideal_rigid_navigation", light)
    assert solve(document()).telemetry["target_thruster_share"][-60:] != told


def shim(**methods):
    """A scene with some of its calls replaced."""

    class Shim:
        def __init__(self, scene):
            self._scene = scene

        def __getattr__(self, name):
            if name in methods:
                return lambda *a: methods[name](self._scene, *a)
            return getattr(self._scene, name)

    class Shimmed:
        @staticmethod
        def in_orbit(*args, **kwargs):
            return Shim(Scene.in_orbit(*args, **kwargs))

    return Shimmed


def test_propellant_lost_on_the_way_is_caught(monkeypatch):
    def leaks(scene, body, rate):
        scene.burn(body, rate + (0.01 if body == "chaser_oxygen" else 0))

    assert "free: mass that is not accounted for" in failed(
        caught(monkeypatch, "Scene", shim(burn=leaks))
    )


def test_a_push_from_nowhere_is_caught(monkeypatch):
    def strong(scene, site, force, torque):
        scene.push(site, [1.0001 * f for f in force], torque)

    assert "free: momentum against what acted" in failed(
        caught(monkeypatch, "Scene", shim(push=strong))
    )


def test_a_turn_from_nowhere_is_caught(monkeypatch):
    def strong(scene, site, force, torque):
        scene.push(site, force, [1.0001 * q for q in torque])

    assert failed(caught(monkeypatch, "Scene", shim(push=strong))) == [
        "free: angular momentum against what acted"
    ]


@pytest.mark.parametrize("missing", ["pipe", "planet"])
def test_books_that_leave_something_out_do_not_balance(monkeypatch, missing):
    if missing == "pipe":
        monkeypatch.setattr(ref._Valve, "flow_kg_s", property(lambda _: 0.0))
    else:
        honest = ref._Flown.outside
        monkeypatch.setattr(ref._Flown, "outside", lambda f: honest(f)[:-1])
    assert "free: momentum against what acted" in failed(solve(document()))


def test_a_lock_that_gives_is_caught(monkeypatch):
    honest = ref._model
    strong = 'name="locks" body1="chaser" body2="target" active="false" solref="0.04 1"'
    weak = strong.replace("0.04 1", "50 1") + ' solimp="0.01 0.01 0.001"'
    latch = 'name="latch" body1="probes" body2="target" active="false" solref="0.04 1"'
    gone = latch.replace("0.04 1", "50 1") + ' solimp="0.01 0.01 0.001"'
    soft = caught(
        monkeypatch, "_model", lambda *a: honest(*a).replace(strong, weak).replace(latch, gone)
    )
    assert soft.outcome != "refuelled" and "latch: worst slip" in failed(soft)


def test_loads_and_reach_beyond_the_mechanism_are_caught():
    record = solve(document(mechanism={"peak_load_n": 1000}))
    assert failed(record) == ["probes: peak load", "locks: peak load"]
    assert "probes: peak stroke" in failed(solve(document(mechanism={"travel_m": 0.03})))


@pytest.mark.half_step
def test_steps_too_long_are_caught(monkeypatch):
    honest = ref._Flown

    def second_drifts(s, finer=1, repeat=None):
        out = honest(s, finer, repeat)
        if repeat:
            out.contact_s += 0.06
            out.target = out.chaser
            out.start_kg["target_oxygen"] += 5
        return out

    assert failed(caught(monkeypatch, "_Flown", second_drifts)) == [
        "half step: contact comes sooner or later",
        "half step: the pair ends turned",
        "half step: more or less is moved",
    ]


@pytest.mark.parametrize(
    "section, wrong, complaint",
    [
        ("chaser", {"propellant_kg": 1500}, "less propellant than it is to give"),
        ("target", {"propellant_kg": 1.5e6}, "does not fit"),
        ("ship", {"port_m": 4.4}, "outside the tanks"),
        ("truth", {"step_ms": 15}, "whole number of steps"),
        ("stack", {"rest_s": 0.01}, "must each last a thruster window"),
        ("stack", {"settle_s": 0.01}, "must each last a thruster window"),
    ],
)
def test_nonsense_is_refused(section, wrong, complaint):
    with pytest.raises(ValidationError, match=complaint):
        scenario(**{section: wrong})


def test_a_stage_may_last_exactly_one_window():
    """1.001 s is 1000.9999999999999 ms in floating point."""
    ship = {"thrusters": case("orbital_refuelling")["ship"]["thrusters"]}
    ship["thrusters"] |= {"window_ms": 1001, "tick_ms": 1}
    s = scenario(ship=ship, truth={"step_ms": 1}, stack={"rest_s": 1.001, "settle_s": 1.001})
    assert s.stack.rest_s == 1.001


def test_probes_too_heavy_for_the_ship_are_refused():
    with pytest.raises(ValueError, match="too heavy"):
        ref._hull(scenario(mechanism={"mass_kg": 200_000}))


def test_a_run_repeats_itself_exactly(filled):
    again = solve(document(flight={"aim_error_m": [0.05, 0.03]}))
    assert again.telemetry_sha256 == filled.telemetry_sha256
