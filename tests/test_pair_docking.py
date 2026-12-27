"""Docking with a craft that sways, and then steering the two as one."""

import dataclasses
import math

import numpy as np
import pytest
from conftest import document as case
from conftest import fly_once
from pydantic import ValidationError
from scipy.spatial.transform import Rotation
from talaria_basilisk import RigidCraft
from talaria_contracts import ICRF, NS_PER_S, RigidTruth
from talaria_lab import proximity
from talaria_lab.problems import orbital_docking as od
from talaria_lab.problems import solve

# The chaser is weaker, so it turns the pair less and more gently.
CHASER = {
    "holder": "chaser", "bandwidth_rad_s": 0.06, "turn_deg": [0.4, -0.7, 1.1], "rate_deg_s": 0.04,
    "acceleration_deg_s2": 0.002, "after_s": 40,
}  # fmt: skip


def document(**changes):
    return case("pair_docking", **changes)


def scenario(**changes):
    return od.Scenario.model_validate(document(**changes))


def failed(record):
    return [c.name for c in record.checks if not c.passed]


def arrays(record):
    return {k: np.array(v) for k, v in record.telemetry.items()}


def turned(quaternions):
    return Rotation.from_quat(quaternions, scalar_first=True)


@pytest.fixture(autouse=True)
def _once(request, monkeypatch):
    fly_once(request, monkeypatch, od._Flown)


@pytest.fixture(scope="module")
def flown():
    return od._Flown(scenario())


@pytest.fixture(scope="module")
def docked():
    return solve(document())


@pytest.fixture(scope="module")
def chaser_steers():
    return solve(document(pair=CHASER))


def angle(pair, since):
    """The turn it is told to make, by the areas under a trapezium of speed."""
    ramp = pair.rate_deg_s / pair.acceleration_deg_s2
    lasts = np.linalg.norm(pair.turn_deg) / pair.rate_deg_s + ramp
    t = np.clip(since, 0, lasts)
    up = pair.acceleration_deg_s2 * np.minimum(t, ramp) ** 2 / 2
    down = pair.acceleration_deg_s2 * np.maximum(t - (lasts - ramp), 0) ** 2 / 2
    return up + pair.rate_deg_s * np.maximum(t - ramp, 0) - down, lasts


def tidal(s, level, arm):
    """How the planet's pull there differs from that at the centre, per kilogram. `level` takes the
    axes of `arm` and of the answer to LVLH axes."""
    n2 = s.orbit.mu_m3_s2 / s.orbit.radius_m**3
    return level.inv().apply(np.array([-1, -1, 2]) * n2 * level.apply(arm))


@pytest.mark.parametrize("holder", ["target", "chaser"])
def test_docks_turns_and_passes_every_check(holder, docked, chaser_steers):
    record = docked if holder == "target" else chaser_steers
    assert record.outcome == "docked" and record.passed, failed(record)
    log, r = arrays(record), record.results
    fires = {"chaser": log["thruster_share"], "target": log["target_thruster_share"]}
    t, contact, joined = log["time_s"], r["contact_time_s"], r["pair_resting_starts_s"]
    assert fires["chaser"][t < contact].any() and fires["target"][t < contact].any()
    for name, share in fires.items():  # nobody steers while the ring does its work
        assert not share[(t > contact + 0.6) & (t <= joined)].any()
        assert share[t > joined].any() == (name == holder)
    # It ends turned as told, among axes the test works out for itself.
    pair = record.scenario.pair
    told = Rotation.from_rotvec(pair.turn_deg, degrees=True)
    off = told.inv() * turned(log["target_quaternion"][-1])
    assert math.degrees(off.magnitude()) < 0.1
    names = record.backend["phases"]
    assert [names[int(k)] for k in np.unique(log["phase"])] == [
        "waiting", "closing", "coming_to_rest", "pair_resting", "pair_turning", "pair_steadying",
    ]  # fmt: skip
    for name in ("pair_turning", "pair_steadying"):
        first = t[log["phase"] == names.index(name)][0]
        assert first == pytest.approx(r[f"{name}_starts_s"], abs=0.6)
    assert t[-1] == pytest.approx(joined + pair.rest_s + angle(pair, 0)[1] + pair.after_s, abs=0.6)


def test_the_error_is_what_is_left_of_the_turn(docked):
    log = arrays(docked)
    t, joined = log["time_s"], docked.results["pair_resting_starts_s"]
    pair = docked.scenario.pair
    axis = np.array(pair.turn_deg) / np.linalg.norm(pair.turn_deg)
    turns = angle(pair, t - joined - pair.rest_s)[0]
    wanted = Rotation.from_rotvec(np.radians(turns)[:, None] * axis)
    after = t > docked.results["hooks_closed_s"] + 0.6
    off = np.degrees((wanted.inv() * turned(log["target_quaternion"])).magnitude())
    np.testing.assert_allclose(log["pair_error_deg"][after], off[after], atol=1e-4)
    assert off[after].max() > 0.05  # or this would show nothing
    assert not log["pair_error_deg"][~after][:-2].any()
    assert docked.results["worst_pair_error_deg"] == pytest.approx(off[after].max(), abs=0.02)


@pytest.mark.parametrize("holder", ["target", "chaser"])
def test_what_it_reports_of_the_joined_flight_is_what_the_rows_show(holder, docked, chaser_steers):
    record = docked if holder == "target" else chaser_steers
    log, r, s = arrays(record), record.results, record.scenario
    t = log["time_s"]
    spans = np.diff(t, prepend=0.0)
    assert r["end_pair_error_deg"] == pytest.approx(log["pair_error_deg"][-1], abs=1e-6)
    # How fast it still turns, from its last two attitudes. A pulse between them blurs it.
    last = turned(log["target_quaternion"][-2:])
    slowly = math.degrees((last[0].inv() * last[1]).magnitude()) / spans[-1]
    assert r["end_pair_rate_deg_s"] == pytest.approx(slowly, abs=2e-3)
    assert r["end_pair_rate_deg_s"] > 1e-5  # or zero would do
    pushes = {
        "chaser": (s.chaser.thrusters.thrust_n, log["thruster_share"]),
        "target": (s.target.thrusters.thrust_n, log["target_thruster_share"]),
    }
    used = {k: f * (share.sum(axis=1) * spans).cumsum() for k, (f, share) in pushes.items()}
    joined = t > r["pair_resting_starts_s"]
    since = used[holder][-1] - used[holder][~joined][-1]
    assert r["pair_impulse_n_s"] == pytest.approx(since, rel=0.01) and since > 0
    assert r["thruster_impulse_n_s"] == pytest.approx(used["chaser"][-1], rel=1e-3)
    speed = s.chaser.thrusters.isp_s * 9.80665
    np.testing.assert_allclose(log["propellant_used_kg"], used["chaser"] / speed, atol=1e-3)
    assert log["hooked"][-1] == 1 == log["latched"][-1]
    assert not log["hooked"][t < r["hooks_closed_s"]].any()


def whole(s, log):
    """The pair as solid parts on the target's axes: masses, places, inertias, all about its
    centre of mass. Summed as clouds of points, not by the code under test."""
    back = turned(log["target_quaternion"][-1]).inv()
    at = back.apply(log["chaser_position_m"][-1])
    turn = (back * turned(log["chaser_quaternion"][-1])).as_matrix()

    def cloud(mass, inertia, place):
        # Six points on the main axes have any solid's mass and inertia.
        size, axes = np.linalg.eigh(inertia)
        spread = size.sum() / 2 - size  # sum of m x^2 along each
        arms = axes.T * np.sqrt(3 * spread / mass)[:, None]
        return [(mass / 6, place + sign * arm) for arm in arms for sign in (1, -1)]

    points = cloud(s.chaser.mass_kg, turn @ np.diag(s.chaser.inertia_kg_m2) @ turn.T, at) + cloud(
        s.target.mass_kg, s.target.inertia, np.zeros(3)
    )
    kg = np.array([m for m, _ in points])
    r = np.array([p for _, p in points])
    centre = kg @ r / kg.sum()
    r = r - centre
    inertia = np.einsum("i,ij,ij->", kg, r, r) * np.eye(3) - np.einsum("i,ij,ik->jk", kg, r, r)
    return kg.sum(), centre, inertia, at, turn


@pytest.mark.parametrize("holder", ["target", "chaser"])
def test_one_solid_craft_given_the_same_pulses_turns_the_same_way(holder, flown):
    """The other plant has no hooks: the pair is one body in it, and no feedback hides an error."""
    s = scenario() if holder == "target" else scenario(pair=CHASER)
    f = flown if holder == "target" else od._Flown(s)
    log = {k: np.array(v) for k, v in f.log.items()}
    mass, centre, inertia, at, turn = whole(s, log)
    moments, main = np.linalg.eigh(inertia)
    main = main * np.linalg.det(main)
    window_s = s.chaser.thrusters.window_ms / 1000
    # From the last row before anything fires: a pulse bends the hooks for a moment, and then the
    # target's spin is not yet the pair's.
    k = int(np.flatnonzero(log["phase"] == 2)[-1])
    first = math.ceil(log["time_s"][k] / window_s - 1e-6)
    r, speed = s.orbit.radius_m, math.sqrt(s.orbit.mu_m3_s2 / s.orbit.radius_m)
    icrf = log["target_icrf_m"][k]
    round_s = math.atan2(icrf[1], icrf[0])
    axes = od.lvlh(
        r * np.array([math.cos(round_s), math.sin(round_s), 0]),
        speed * np.array([-math.sin(round_s), math.cos(round_s), 0]),
    )[0]
    began = Rotation.from_matrix(axes.T) * turned(log["target_quaternion"][k])
    spin = log["target_omega_rad_s"][k]
    craft = RigidCraft(
        RigidTruth(
            round(log["time_s"][k] * NS_PER_S), icrf,
            speed * np.array([-math.sin(round_s), math.cos(round_s), 0]),
            (began * Rotation.from_matrix(main)).as_quat(scalar_first=True),
            main.T @ spin, mass, ICRF,
        ),
        dry_mass_kg=1, inertia_kg_m2=moments, planet_mu_m3_s2=s.orbit.mu_m3_s2,
    )  # fmt: skip
    jets = s.target.thrusters if holder == "target" else s.chaser.thrusters
    n = len(s.chaser.thrusters.layout)
    wrenches = []
    for jet in jets.layout:
        push = -np.array(jet.exhaust) / np.linalg.norm(jet.exhaust) * jets.thrust_n
        place = np.array(jet.position_m)
        if holder == "chaser":
            push, place = turn @ push, at + turn @ place
        wrenches.append(np.concatenate([push, np.cross(place - centre, push)]))
    wrenches = np.array(wrenches).T
    craft.step(round(first * window_s * NS_PER_S), (0, 0, 0), (0, 0, 0))
    for ticks, _ in f.orders[first:]:
        mine = ticks[n:] if holder == "target" else ticks[:n]
        for tick in range(jets.ticks):
            wrench = wrenches @ od._on(mine, jets.ticks, tick)
            # Its two halves are pulled a little differently, which a point has no way to feel.
            body = od._attitude(craft.state) * Rotation.from_matrix(main).inv()
            state = craft.state
            level = Rotation.from_matrix(od.lvlh(state.position_m, state.velocity_m_s)[0]) * body
            for kg, arm in ((s.chaser.mass_kg, at - centre), (s.target.mass_kg, -centre)):
                wrench[3:] += np.cross(arm, kg * tidal(s, level, arm))
            craft.step(
                craft.state.time_ns + jets.tick_ms * 1_000_000,
                main.T @ wrench[:3], main.T @ wrench[3:],
            )  # fmt: skip
    end = od._attitude(craft.state) * Rotation.from_matrix(main).inv()
    off = math.degrees((end.inv() * od._attitude(f.target)).magnitude())
    assert off < 0.002


def test_what_the_hooks_carry_is_what_swings_the_other_craft(docked):
    """The chaser is dead weight here. What the hooks give it follows from how the pair turns."""
    s, log = scenario(), arrays(docked)
    mass, centre, _, at, turn = whole(s, log)
    own = turn @ np.diag(s.chaser.inertia_kg_m2) @ turn.T
    arm, port = at - centre, np.array(s.target.port_m) - at
    rows = np.flatnonzero(log["phase"] >= 4)[1:]
    t, spin = log["time_s"], log["target_omega_rad_s"]
    pushes, twists, spans = [], [], np.diff(t)[rows - 1][:, None]
    for k in rows:
        gathers = (spin[k] - spin[k - 1]) / (t[k] - t[k - 1])
        w = (spin[k] + spin[k - 1]) / 2
        swings = np.cross(gathers, arm) + np.cross(w, np.cross(w, arm))
        force = s.chaser.mass_kg * (swings - tidal(s, turned(log["target_quaternion"][k]), arm))
        pushes.append(force)
        twists.append(own @ gathers + np.cross(w, own @ w) - np.cross(port, force))
    force, moment = log["hook_force_n"][rows], log["hook_moment_n_m"][rows]
    # The hooks give a little, so a pulse can reach them in the next row. Compare running sums.
    for measured, worked in ((force, pushes), (moment, twists)):
        given, wanted = (np.cumsum(v * spans, axis=0) for v in (measured, np.array(worked)))
        most = np.abs(wanted).max(axis=0)
        # Each axis against its own size too: the twist is a hundredth of the bending.
        allowed = np.minimum(0.01 * most.max(), 0.02 * most)
        assert (np.abs(given - wanted).max(axis=0) < allowed).all()
    # A row is an average, so no row passes the peaks.
    r = docked.results
    assert np.abs(force[:, 0]).max() <= r["peak_hook_axial_n"]
    assert np.hypot(*force[:, 1:].T).max() <= r["peak_hook_shear_n"]
    assert np.abs(moment[:, 0]).max() <= r["peak_hook_torsion_n_m"]
    assert np.hypot(*moment[:, 1:].T).max() <= r["peak_hook_bending_n_m"]


def test_the_targets_thrusters_turn_it_as_they_fire(docked):
    """Before contact: how much its spin changed, against what each thruster was on for."""
    s, log = scenario(), arrays(docked)
    before = log["time_s"] < docked.results["contact_time_s"]
    spans = np.diff(log["time_s"], prepend=0.0)
    jets = s.target.thrusters
    fired_s = (log["target_thruster_share"] * spans[:, None]).cumsum(axis=0)
    np.testing.assert_allclose(
        log["target_propellant_used_kg"], fired_s.sum(axis=1) * 500 / (70 * 9.80665), atol=1e-4
    )
    k = int(np.flatnonzero(before)[-1])
    twist = np.zeros(3)
    for jet, seconds in zip(jets.layout, fired_s[k], strict=True):
        push = -np.array(jet.exhaust) / np.linalg.norm(jet.exhaust) * jets.thrust_n
        twist += seconds * np.cross(jet.position_m, push)
    spin = log["target_omega_rad_s"]
    assert np.linalg.norm(twist) > 100
    # The orbit's own turn also moves among the body's axes, but by less than the tolerance.
    np.testing.assert_allclose(s.target.inertia @ (spin[k] - spin[0]), twist, atol=10)


# A target that sways.


def test_it_starts_swaying_and_is_left_alone_inside_its_deadband():
    loose = {"attitude_hold": {"bandwidth_rad_s": 0.05, "deadband_deg": 1, "deadband_deg_s": 0.05}}
    f = od._Flown(scenario(target=loose, truth={"give_up_s": 20}))
    log = {k: np.array(v) for k, v in f.log.items()}
    assert not log["target_thruster_share"].any()
    sway = turned(log["target_quaternion"]).as_rotvec(degrees=True)
    seconds = log["time_s"][-1]
    np.testing.assert_allclose(sway[-1], np.array([0.01, 0.016, -0.013]) * seconds, rtol=0.05)


def test_beyond_a_deadband_only_the_excess_counts():
    out = proximity._beyond(np.array([0.3, -0.5, 0.1]), 0.2)
    np.testing.assert_allclose(out, [0.1, -0.3, 0.0], atol=1e-15)


def test_a_pilot_that_does_not_follow_the_port_trails_behind_it():
    """Feedback on speed holds it back from the moving port: it lags by twice the port's speed over
    the bandwidth."""
    rate = np.array([0.0, 0.05, -0.03])
    loose = {
        "attitude_hold": {"bandwidth_rad_s": 0.05, "deadband_deg": 9, "deadband_deg_s": 0.1},
        "start_rate_deg_s": rate.tolist(), "cross_inertia_kg_m2": [0, 0, 0],
    }  # fmt: skip
    lateral = {}
    for follows in (True, False):
        d = document(target=loose, truth={"give_up_s": 100}, flight={"follows_port": follows})
        d["flight"]["phases"][0]["duration_s"] = 100
        lateral[follows] = od._Flown(od.Scenario.model_validate(d)).log["lateral_m"][-1]
    # The craft trails as one: its reference is its own centre, further out than the port.
    out = np.array([14.0 + 2 + 4.784, 0.6, -0.9])
    trails = 2 / 0.1 * np.linalg.norm(np.cross(np.radians(rate), out)[1:])
    assert lateral[True] < 0.01
    assert lateral[False] == pytest.approx(trails, rel=0.1)


# The pilot of the pair.


def test_a_holder_that_is_not_told_does_too_little():
    record = solve(document(pair=CHASER | {"told": False}, gates={"pair_attitude_deg": 0.5}))
    assert record.outcome == "lost_attitude" and not record.passed
    assert failed(record) == ["pair: worst attitude error", "pair: turning at the end"]


def test_the_pair_is_steered_by_what_navigation_says(monkeypatch, docked):
    """Tell it that the target leans, once they are joined, and it ends leaning the other way."""
    joined_ns = docked.results["pair_resting_starts_s"] * NS_PER_S
    honest, lean = od.ideal_rigid_navigation, Rotation.from_rotvec([0, 0, 1], degrees=True)

    def leaning(truth):
        if truth.mass_kg < 5e4 or truth.time_ns < joined_ns:
            return honest(truth)
        q = (od._attitude(truth) * lean).as_quat(scalar_first=True)
        return honest(
            RigidTruth(
                truth.time_ns, truth.position_m, truth.velocity_m_s, q, truth.omega_rad_s,
                truth.mass_kg, ICRF,
            )
        )  # fmt: skip

    monkeypatch.setattr(od, "ideal_rigid_navigation", leaning)
    log = od._Flown(scenario()).log
    told = Rotation.from_rotvec(docked.scenario.pair.turn_deg, degrees=True)
    off = told.inv() * turned(log["target_quaternion"][-1])
    np.testing.assert_allclose(off.as_rotvec(degrees=True), [0, 0, -1], atol=0.12)


# Each check, against the fault it is there for.


def test_thrusters_left_out_of_the_books_are_caught(monkeypatch):
    honest = od._Flown.outside

    def forgets(f):
        on, f._on = f._on, None
        out = honest(f)
        f._on = on
        return out

    monkeypatch.setattr(od._Flown, "outside", forgets)
    assert "free: angular momentum against the tide" in failed(solve(document()))


@pytest.mark.parametrize("key", ["axial_n", "shear_n", "torsion_n_m", "bending_n_m"])
def test_hooks_that_carry_too_much_are_caught(key, flown, docked):
    peak = flown.hooks.peak[key]
    assert peak > 0
    # The limits change nothing in the flight, so the same one is judged each time.
    record = dataclasses.replace(docked, checks=[], results={})
    strict = scenario(gates={"hooks": {key: peak / 2}})
    od._judge_pair(record, strict, flown, flown, flown.pair, flown.hooks)
    assert failed(record) == [f"hooks: peak {key.split('_')[0]}"]


@pytest.mark.half_step
def test_a_pair_that_ends_elsewhere_with_half_the_step_is_caught(monkeypatch):
    honest = od._Flown

    def second_drifts(s, finer=1, repeat=None):
        out = honest(s, finer, repeat)
        if repeat:
            t = out.target
            q = (od._attitude(t) * Rotation.from_euler("y", 0.6, degrees=True)).as_quat(
                scalar_first=True
            )
            out.target = RigidTruth(
                t.time_ns, t.position_m, t.velocity_m_s, q, t.omega_rad_s, t.mass_kg, ICRF
            )
        return out

    monkeypatch.setattr(od, "_Flown", second_drifts)
    assert "half step: the pair ends turned" in failed(solve(document()))


@pytest.mark.parametrize(
    "section, wrong, complaint",
    [
        ("target", {"attitude_hold": {"bandwidth_rad_s": 1, "max_torque_n_m": 1}}, "held by"),
        ("pair", {"turn_deg": [0, 0, 0]}, "must turn"),
        ("pair", {"holder": "nobody"}, "holder"),
    ],
)
def test_nonsense_is_refused(section, wrong, complaint):
    with pytest.raises(ValidationError, match=complaint):
        scenario(**{section: wrong})


def test_craft_whose_thrusters_disagree_on_time_are_refused():
    d = document()
    d["target"]["thrusters"]["tick_ms"] = 42
    with pytest.raises(ValidationError, match="same window and tick"):
        od.Scenario.model_validate(d)
    del d["target"]["thrusters"]
    d["target"]["attitude_hold"] = {"bandwidth_rad_s": 0.05, "max_torque_n_m": 100}
    with pytest.raises(ValidationError, match="cannot steer"):
        od.Scenario.model_validate(d)


def test_a_run_repeats_itself_exactly(docked):
    assert solve(document()).telemetry_sha256 == docked.telemetry_sha256
    assert docked.results["contact_time_s"] * NS_PER_S % 3.5e6 == pytest.approx(0, abs=1)


def test_nothing_is_told_to_fire_between_touching_and_flying_as_a_pair(flown):
    """The hooks close within a window. What was left of its pulses would then have been fired."""
    window = flown._jets.window_ms / 1000
    first, last = math.ceil(flown.contact_s / window), math.ceil(flown.hooked_s / window)
    assert last - first > 10
    assert not np.any([ticks for ticks, _ in flown.orders[first:last]])
    assert np.any([ticks for ticks, _ in flown.orders[last:]])
