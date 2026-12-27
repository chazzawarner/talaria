"""Catching a craft that tumbles and has nothing to hold on to.

What the arms do to the target is worked out here from where everything is, with the test's own
geometry, and not from what MuJoCo says of its contacts.
"""

import dataclasses
import math

import numpy as np
import pytest
from conftest import document as case
from conftest import fly_once
from pydantic import ValidationError
from scipy.integrate import solve_ivp
from scipy.spatial.transform import Rotation
from talaria_basilisk import RigidCraft
from talaria_contracts import ICRF, RigidNavigation, RigidTruth
from talaria_lab import arms, tumbling
from talaria_lab.problems import orbital_capture as oc
from talaria_lab.problems import solve

PAD_RADIUS = 0.04


def scenario(**changes):
    return oc.Scenario.model_validate(case("orbital_capture", **changes))


def failed(record):
    return [c.name for c in record.checks if not c.passed]


def turned(quaternions):
    return Rotation.from_quat(quaternions, scalar_first=True)


def twin(one, **changes):
    other = object.__new__(type(one))
    other.__dict__.update(one.__dict__ | changes)
    return other


@pytest.fixture(autouse=True)
def _once(request, monkeypatch):
    fly_once(request, monkeypatch, oc._Flown)


@pytest.fixture(scope="module")
def flown():
    return oc._Flown(scenario())


@pytest.fixture(scope="module")
def half(flown):
    """The second flight, at half the step. The first is made to lie about when it touched, to show
    that this one looks for itself."""
    return oc._Flown(flown.s, finer=2, repeat=twin(flown, touched_s=1.0))


@pytest.fixture(scope="module")
def caught(flown, half):
    return oc._report(flown.s, flown, half)


@pytest.fixture(scope="module")
def log(flown):
    return {k: np.array(v) for k, v in flown.log.items()}


@pytest.fixture(scope="module")
def box(flown, log):
    """The middle of the target's box from the chaser, how that is turned, both in the chaser's
    axes, and both craft's attitudes."""
    chaser, target = turned(log["chaser_quaternion"]), turned(log["target_quaternion"])
    middle = target.apply(-np.array(flown.s.target.centre_of_mass_m)) - log["chaser_position_m"]
    return chaser.inv().apply(middle), chaser.inv() * target


def test_it_is_caught_and_every_check_passes(caught, flown):
    assert caught.outcome == "captured" and caught.passed, failed(caught)
    assert len(caught.checks) == 21
    log = caught.telemetry
    t, phase = np.array(log["time_s"]), np.array(log["phase"])
    names = caught.backend["phases"]
    assert names == ["holding", "meeting", "closing_in", "enclosing", "gripping", "resting",
                     "stopping", "steadying"]  # fmt: skip
    assert list(np.unique(phase)) == list(range(8))
    for k, name in enumerate(names):
        if name != "resting":
            assert t[phase == k][0] == pytest.approx(caught.results[f"{name}_starts_s"], abs=2)
    c, stop = flown.s.closing, flown.s.stop
    began = caught.results["enclosing_starts_s"]
    resting = began + c.enclosing_s + c.gripping_s
    assert t[phase == 5][0] == pytest.approx(resting, abs=0.11)
    assert caught.results["gripping_starts_s"] == began + c.enclosing_s
    held = resting + c.settle_s
    assert caught.results["held_s"] == pytest.approx(held, abs=0.51)
    slows = caught.results["stopped_from_deg_s"] / stop.slowing_deg_s2
    assert t[-1] == pytest.approx(held + stop.rest_s + slows + stop.steady_s, abs=1.1)


# Before anything touches.


def test_the_target_tumbles_as_eulers_equations_say(flown, log):
    s = flown.s
    free = log["time_s"] < flown.touched_s - 0.1
    t, inertia = log["time_s"][free], s.target.inertia

    def tumble(_, state):
        q, w = state[:4], state[4:]
        x, y, z = w
        spin = np.array([[0, -x, -y, -z], [x, 0, z, -y], [y, -z, 0, x], [z, y, -x, 0]])
        return np.append(spin @ q / 2, np.linalg.solve(inertia, -np.cross(w, inertia @ w)))

    # Among axes that do not turn. LVLH turns about its own -y, once an orbit.
    rate = math.sqrt(s.orbit.mu_m3_s2 / s.orbit.radius_m**3)
    began = Rotation.from_rotvec(s.target.turned_deg, degrees=True).as_quat(scalar_first=True)
    start = np.append(began, np.radians(s.target.tumble_deg_s))
    out = solve_ivp(tumble, (0, t[-1]), start, t_eval=t, rtol=1e-10, atol=1e-12).y.T
    spin = log["target_omega_rad_s"][free]
    np.testing.assert_allclose(spin, out[:, 4:], atol=2e-6)
    assert np.ptp(spin, axis=0).min() > 3e-3  # each axis has something to show
    seen = Rotation.from_euler("y", (rate * t)[:, None]) * turned(out[:, :4])
    off = (seen.inv() * turned(log["target_quaternion"][free])).magnitude()
    assert np.degrees(off).max() < 1e-3
    # And it goes round the planet in a circle.
    r = s.orbit.radius_m
    circle = r * np.array([np.cos(rate * t), np.sin(rate * t), 0 * t]).T
    np.testing.assert_allclose(log["target_icrf_m"][free], circle, atol=1e-3)


def test_another_plant_given_the_same_pulses_takes_the_chaser_to_the_same_place(flown, log):
    """One rigid body with no arms, and no feedback to hide an error."""
    s, k = flown.s, int(np.flatnonzero(log["phase"] == 2)[-1])
    r, mu = s.orbit.radius_m, s.orbit.mu_m3_s2
    rate = math.sqrt(mu / r**3)
    axes = np.array([[0, 1, 0], [0, 0, -1], [-1, 0, 0]])  # LVLH's, one a row, at the start
    hold = np.array(s.flight.hold_m)
    # The hold is from the middle of the box, which the tumble carries round the centre of mass.
    lean = Rotation.from_rotvec(s.target.turned_deg, degrees=True)
    centre = -np.array(s.target.centre_of_mass_m)
    place = axes.T @ (hold + lean.apply(centre))
    turning = np.array([0, 0, rate])
    moves = axes.T @ lean.apply(np.cross(np.radians(s.target.tumble_deg_s), centre))
    moves = moves + np.cross(turning, axes.T @ hold)
    began = axes.T @ turned(log["chaser_quaternion"][0]).as_matrix()
    jets = s.chaser.thrusters
    craft = RigidCraft(
        RigidTruth(
            0, np.array([r, 0, 0]) + place, np.array([0, rate * r, 0]) + moves,
            Rotation.from_matrix(began).as_quat(scalar_first=True), began.T @ turning,
            s.chaser.mass_kg, ICRF,
        ),
        dry_mass_kg=1, inertia_kg_m2=s.chaser.inertia_kg_m2, planet_mu_m3_s2=mu,
    )  # fmt: skip
    push = np.array([-np.array(j.exhaust) / np.linalg.norm(j.exhaust) for j in jets.layout])
    push = push * jets.thrust_n
    twist = np.cross([j.position_m for j in jets.layout], push)
    ticks = round(log["time_s"][k] * 1000 / jets.tick_ms)
    for n in range(ticks):
        window, tick = divmod(n, jets.ticks)
        lasts = np.array(flown.orders[window])
        starts = (jets.ticks - lasts) // 2  # a pulse is fired in the middle of its window
        on = (tick >= starts) & (tick < starts + lasts)
        craft.step((n + 1) * jets.tick_ms * 1_000_000, on @ push, on @ twist)
    t = log["time_s"][k]
    now = Rotation.from_euler("y", rate * t).as_matrix() @ axes
    apart = now @ (
        craft.state.position_m - r * np.array([math.cos(rate * t), math.sin(rate * t), 0])
    )
    np.testing.assert_allclose(log["chaser_position_m"][k], apart, atol=2e-3)
    off = Rotation.from_matrix(now) * turned(craft.state.quaternion)
    assert math.degrees((off.inv() * turned(log["chaser_quaternion"][k])).magnitude()) < 0.05
    # The arms swing a little on their springs after each pulse, which one solid body cannot.
    np.testing.assert_allclose(log["chaser_omega_rad_s"][k], craft.state.omega_rad_s, atol=2e-4)
    assert np.linalg.norm(apart - log["chaser_position_m"][0]) > 1


def test_the_thrusters_do_what_was_ordered_and_burn_what_that_takes(flown, log):
    jets = flown.s.chaser.thrusters
    spans = np.diff(log["time_s"], prepend=0.0)
    fired_s = (log["thruster_share"] * spans[:, None]).cumsum(axis=0)
    ordered = np.array(flown.orders).cumsum(axis=0) * jets.tick_ms / 1000
    ends = np.arange(1, len(ordered) + 1) * jets.window_ms / 1000
    for row, t in enumerate(log["time_s"]):
        window = np.flatnonzero(np.abs(ends - t) < 1e-6)
        if len(window):
            np.testing.assert_allclose(fired_s[row], ordered[window[0]], atol=2e-5)
    burnt = fired_s.sum(axis=1) * jets.thrust_n / (jets.isp_s * 9.80665)
    np.testing.assert_allclose(log["propellant_used_kg"], burnt, atol=1e-6)
    # Let go of when the arms start, and taken up again when the target is held.
    t = log["time_s"]
    resumes = flown.held_s + flown.s.stop.rest_s
    free = (t > flown.triggered_s + 1e-6) & (t <= resumes)
    assert not log["thruster_share"][free].any()
    assert log["thruster_share"][t > resumes].any()


# What it says of how the two lie.


def test_the_gap_and_the_angles_are_those_of_the_two_places(flown, log, box):
    s, (middle, turn) = flown.s, box
    size = np.array(s.target.size_m)
    np.testing.assert_allclose(
        log["gap_m"], middle[:, 0] - s.chaser.deck_m - size[0] / 2, atol=1e-6
    )
    np.testing.assert_allclose(log["lateral_m"], np.hypot(*middle[:, 1:].T), atol=1e-6)
    met = turn * Rotation.from_euler("z", 180, degrees=True)
    np.testing.assert_allclose(log["misaligned_deg"], np.degrees(met.magnitude()), atol=1e-4)
    assert log["lateral_m"].max() > 0.02
    assert log["misaligned_deg"].max() > 5


def test_the_speeds_are_how_fast_those_change(flown, log, box):
    """Added up over the rows. Contact is too quick for that, so until it, and after it settles."""
    t, (middle, turn) = log["time_s"], box
    apart = log["chaser_position_m"]
    for rows in (t < flown.touched_s, t > flown.held_s):
        dt = np.diff(t[rows])
        assert dt.max() < 2.1
        middling = np.sqrt(dt**2).max()
        travel = np.diff(middle[rows], axis=0) / dt[:, None]
        for key, moved in (
            ("closing_m_s", -travel[:, 0]), ("lateral_m_s", np.hypot(*travel[:, 1:].T))
        ):  # fmt: skip
            mean = (log[key][rows][1:] + log[key][rows][:-1]) / 2
            np.testing.assert_allclose(mean, moved, atol=4e-3 * middling)
        spins = (turn[rows][:-1].inv() * turn[rows][1:]).magnitude() / dt
        mean = (log["mismatch_deg_s"][rows][1:] + log["mismatch_deg_s"][rows][:-1]) / 2
        np.testing.assert_allclose(mean, np.degrees(spins), atol=0.4)
        moves = np.diff(apart[rows], axis=0) / dt[:, None]
        v = log["chaser_velocity_m_s"][rows]
        np.testing.assert_allclose((v[1:] + v[:-1]) / 2, moves, atol=4e-3)
        spins = turned(log["chaser_quaternion"][rows])
        spins = np.degrees((spins[:-1].inv() * spins[1:]).magnitude()) / dt
        mean = (log["turning_deg_s"][rows][1:] + log["turning_deg_s"][rows][:-1]) / 2
        np.testing.assert_allclose(mean, spins, atol=0.15)


# The arms.


def elbows(s, bends_deg, middle, turn):
    """Every joint and tip of every arm, in the axes of the target's box."""
    out, k = [], 0
    for arm in s.chaser.arms:
        for around in arm.around_deg:
            at, angle = np.array([arm.forward_m, arm.outward_m]), 0.0
            points = [at]
            for link in arm.links:
                angle += math.radians(bends_deg[k])
                k += 1
                at = at + link.length_m * np.array([math.cos(angle), math.sin(angle)])
                points.append(at)
            a = math.radians(around)
            inward = np.array([[x, y * math.cos(a), y * math.sin(a)] for x, y in points])
            out.append(turn.inv().apply(inward - middle))
    return out


def clearance(s, points):
    """How far a flat bar's end is from the box. Its wide side is taken as a line of points."""
    outside = np.abs(points) - np.array(s.target.size_m) / 2
    return np.linalg.norm(np.maximum(outside, 0), axis=-1)


def near(s, joints, around_deg, links, turn):
    """The gap between an arm and the box."""
    a = math.radians(around_deg)
    across = turn.inv().apply(np.array([0, -math.sin(a), math.cos(a)]))
    gaps = []
    for one, two, link in zip(joints[:-1], joints[1:], links, strict=True):
        edge = (link.width_m - link.thick_m) / 2
        along = np.linspace(one, two, 200)
        for side in (1, -1):
            gaps.append(clearance(s, along + side * edge * across).min() - link.thick_m / 2)
    return min(gaps)


def each_arm(s):
    return [(arm, around) for arm in s.chaser.arms for around in arm.around_deg]


def test_an_arm_presses_just_when_it_reaches_the_box(flown, log, box):
    s, (middle, turn) = flown.s, box
    pressed = np.zeros(4, int)
    for k in np.flatnonzero(log["phase"] >= 3)[::4]:
        joints = elbows(s, log["arm_deg"][k], middle[k], turn[k])
        for i, (arm, around) in enumerate(each_arm(s)):
            gap = near(s, joints[i], around, arm.links, turn[k])
            if gap > 2e-3:
                assert log["arm_load_n"][k][i] < 1
            if log["phase"][k] >= 6:
                assert abs(gap) < 1e-3 and log["arm_load_n"][k][i] > 1
                pressed[i] += 1
        # The pads' four tops, against the near face.
        pads = np.array(
            [[s.chaser.deck_m - PAD_RADIUS, y, z] for y in (0.2, -0.2) for z in (0.2, -0.2)]
        )
        gap = clearance(s, turn[k].inv().apply(pads - middle[k])).min() - PAD_RADIUS
        if gap > 2e-3:
            assert log["deck_load_n"][k] < 1
        if log["phase"][k] >= 6:
            assert abs(gap) < 1e-3 and log["deck_load_n"][k] > 1
    assert pressed.min() > 3


def test_it_is_caged_once_both_hooks_are_behind_it(flown, log, box):
    s, (middle, turn) = flown.s, box
    half = np.array(s.target.size_m) / 2
    behind = []
    for k in range(len(middle)):
        tips = [j[-1] for j in elbows(s, log["arm_deg"][k], middle[k], turn[k])[:2]]
        behind.append(all(t[0] < -half[0] and (np.abs(t[1:]) < half[1:]).all() for t in tips))
    first = log["time_s"][np.flatnonzero(behind)[0]]
    assert flown.caged_s == pytest.approx(first, abs=0.11)
    np.testing.assert_array_equal(log["caged"], log["time_s"] >= flown.caged_s)
    np.testing.assert_array_equal(log["held"], log["time_s"] >= flown.held_s - 1e-6)


def test_the_arms_follow_a_smooth_order_from_open_to_caged(flown, log):
    s, t = flown.s, log["time_s"] - flown.triggered_s
    links = [link for arm, _ in each_arm(s) for link in arm.links]
    opened, caged = (
        np.array([getattr(link, k) for link in links]) for k in ("open_deg", "caged_deg")
    )
    before = t <= 0
    np.testing.assert_allclose(log["arm_deg"][before], np.tile(opened, (before.sum(), 1)), atol=0.1)
    # Each is a spring and a damper, so it trails its order by their ratio.
    k = np.flatnonzero((t > 0.8 * s.closing.enclosing_s) & (t < 0.95 * s.closing.enclosing_s))
    late = np.array([link.damping_n_m_s_rad / link.stiffness_n_m_rad for link in links])
    share = np.clip((t[k][:, None] - late) / s.closing.enclosing_s, 0, 1)
    told = opened + (caged - opened) * share**2 * (3 - 2 * share)
    np.testing.assert_allclose(log["arm_deg"][k], told, atol=1.5)


def test_what_grips_the_target_is_what_moves_it(flown, log):
    """How far it strays from the circle that it was on, against its push, added up twice."""
    s = flown.s
    rows = np.flatnonzero(log["phase"] >= 3)
    t = log["time_s"][rows]
    rate = math.sqrt(s.orbit.mu_m3_s2 / s.orbit.radius_m**3)
    r = s.orbit.radius_m
    circle = r * np.array([np.cos(rate * t), np.sin(rate * t), 0 * t]).T
    strays = log["target_icrf_m"][rows] - circle
    level = np.array([[0, 1, 0], [0, 0, -1], [-1, 0, 0]])
    turn = turned(log["target_quaternion"][rows]).as_matrix()
    push = []
    for k in range(len(rows)):
        axes = Rotation.from_euler("y", rate * t[k]).as_matrix() @ level
        # A row's push is a mean since the row before, so turn it as it lay between the two.
        push.append(axes.T @ (turn[max(k - 1, 0)] + turn[k]) / 2 @ log["grip_force_n"][rows[k]])
    dt = np.diff(t)[:, None]
    speed = (np.array(push)[1:] / s.target.mass_kg * dt).cumsum(axis=0)
    speed = np.vstack([np.zeros(3), speed])
    given = (speed[1:] + speed[:-1]) / 2
    seen = np.diff(strays, axis=0) / dt
    # While a knock lands a row cannot say when in its tenth of a second. Afterwards it is all in.
    quiet = np.linalg.norm(log["grip_force_n"][rows], axis=1)[1:] < 1
    knocked = np.linalg.norm(log["grip_force_n"][rows], axis=1).max()
    assert knocked > 5
    quiet &= t[1:] > flown.touched_s
    off, size = np.abs(given - seen)[quiet].max(axis=0), np.abs(seen[quiet]).max(axis=0)
    assert size.min() > 5e-3 and quiet.sum() > 30
    assert (off < 0.02 * size.max()).all() and (off < 0.1 * size).all()


def test_a_blocker_presses_as_hard_as_its_motor_can(flown, log, box):
    """One joint, one torque, one lever. Friction can take or lend its share."""
    s, (middle, turn) = flown.s, box
    k = len(middle) - 1
    joints = elbows(s, log["arm_deg"][k], middle[k], turn[k])
    for i, bend in ((2, 6), (3, 7)):
        link = each_arm(s)[i][0].links[0]
        torque = link.stiffness_n_m_rad * math.radians(log["arm_deg"][k][bend] - link.closed_deg)
        torque = min(torque, link.torque_n_m)
        tip = joints[i][-1] - joints[i][0]
        side = int(np.argmax(np.abs(tip * [0, 1, 1])))  # it comes in towards this face
        along = abs(tip[0])
        inward = abs(tip[side]) + link.thick_m / 2
        mu = s.chaser.friction
        assert (
            torque / (along + mu * inward)
            < log["arm_load_n"][k][i]
            < torque / (along - mu * inward)
        )


def test_a_hook_pulls_as_hard_as_its_elbow_can(flown, log, box):
    """The elbow's torque, over how far out the hook's end lies. Friction there acts along it."""
    s, (middle, turn) = flown.s, box
    k = len(middle) - 1
    joints = elbows(s, log["arm_deg"][k], middle[k], turn[k])
    for i, bend in ((0, 1), (1, 4)):
        link = each_arm(s)[i][0].links[1]
        torque = link.stiffness_n_m_rad * math.radians(log["arm_deg"][k][bend] - link.closed_deg)
        assert torque > link.torque_n_m  # so its motor gives all it can
        reach = joints[i][3] - joints[i][1]
        out, along = math.hypot(*reach[1:]), abs(reach[0]) + link.thick_m / 2
        rubs = s.chaser.friction * along
        load = log["arm_load_n"][k][i]
        assert link.torque_n_m / (out + rubs) < load < link.torque_n_m / (out - rubs)


def test_the_deck_bears_what_the_hooks_pull(flown, log):
    """Nothing speeds up at the end: what presses in must press out. Friction may lend a share."""
    k = log["time_s"] > flown.stopper.starts["steadying"] + 5
    loads = log["arm_load_n"][k].mean(axis=0)
    deck, pull = log["deck_load_n"][k].mean(), loads[:2].sum()
    assert abs(deck - pull) < flown.s.chaser.friction * loads.sum() + 0.1 * pull
    assert deck > 5


def test_peaks_and_slips_are_those_of_the_rows(caught, flown, log):
    r = caught.results
    loads = np.column_stack([log["arm_load_n"], log["deck_load_n"]])
    # A row is a mean of the five that the peak is taken over.
    assert loads.max() <= r["peak_load_n"] + 1e-6 and r["peak_load_n"] <= 5 * loads.max()
    first = log["time_s"][np.flatnonzero(loads.sum(axis=1))[0]]
    assert first - 0.1001 < r["touched_s"] <= first
    held = np.flatnonzero(log["held"])
    # The target's centre of mass, in the chaser's axes.
    at = turned(log["chaser_quaternion"][held]).inv().apply(-log["chaser_position_m"][held])
    slid = np.linalg.norm(at - at[0], axis=1).max()
    assert 0.5 * r["slipped_m"] < slid < r["slipped_m"] + 1e-6
    assert r["end_turning_deg_s"] == log["turning_deg_s"][-1] or r[
        "end_turning_deg_s"
    ] == pytest.approx(log["turning_deg_s"][-1], abs=1e-6)
    jets = flown.s.chaser.thrusters
    spans = np.diff(log["time_s"], prepend=0.0)
    given = log["thruster_share"].sum(axis=1) * spans * jets.thrust_n
    assert r["thruster_impulse_n_s"] == pytest.approx(given.sum(), rel=1e-4)
    after = given[log["time_s"] > flown.triggered_s].sum()
    assert r["pair_impulse_n_s"] == pytest.approx(after, rel=1e-4) and after > 1
    assert r["worst_pair_error_deg"] == pytest.approx(log["pair_error_deg"].max(), abs=0.05)
    assert r["propellant_used_kg"] == pytest.approx(log["propellant_used_kg"][-1], abs=1e-6)


def test_what_is_left_between_the_two_is_taken_when_they_are_held(flown, log):
    sideways = np.hypot(log["closing_m_s"], log["lateral_m_s"])
    for key, value in ((sideways, flown.held_speed_m_s),
                       (log["mismatch_deg_s"], flown.held_rate_deg_s)):  # fmt: skip
        assert value == pytest.approx(np.interp(flown.held_s, log["time_s"], key), rel=0.05)
        assert value > 0


def test_a_tip_beside_the_target_is_not_behind_it(flown):
    """The box is set further out, so that the hooks close on its sides."""
    out = turned(flown.target.quaternion).apply([-0.3, 0, 0])
    beside = dataclasses.replace(flown.target, position_m=flown.target.position_m + out)
    assert flown.unhooked() == 0
    assert twin(flown, target=beside).unhooked() == 2


def test_the_pair_slows_evenly_about_one_line(flown, log):
    """Its error is what is left of a turn that the test works out for itself."""
    s, t = flown.s, log["time_s"]
    rows = np.flatnonzero(t >= flown.stopper.starts["stopping"] - 1e-6)
    chaser = turned(log["chaser_quaternion"])
    held = rows[0] - 1  # nothing has fired since it was held
    # How it turned, among LVLH axes, which themselves turn once an orbit about their own -y.
    rate = math.sqrt(s.orbit.mu_m3_s2 / s.orbit.radius_m**3)
    turns = chaser[held].apply(log["chaser_omega_rad_s"][held]) + [0, rate, 0]
    fast = np.linalg.norm(turns)
    slowing = math.radians(s.stop.slowing_deg_s2)
    lasts = fast / slowing
    assert flown.stopper.lasts_s == pytest.approx(lasts, rel=0.02)
    began = flown.held_s + s.stop.rest_s
    since = np.clip(t[rows] - began, 0, lasts)
    angle = fast * (began - t[held] + since) - slowing * since**2 / 2
    wanted = Rotation.from_rotvec(np.outer(angle, turns / fast)) * chaser[held]
    off = np.degrees((wanted.inv() * chaser[rows]).magnitude())
    np.testing.assert_allclose(log["pair_error_deg"][rows], off, atol=0.3)
    assert off.max() > 0.5
    assert not log["pair_error_deg"][log["held"] == 0].any()


# The flight software.

INERTIA = np.array([[6.0, 0.4, -0.3], [0.4, 9.0, 0.5], [-0.3, 0.5, 7.5]])


def test_small_turns_and_half_turns():
    one, two = Rotation.random(2, rng=3)
    np.testing.assert_allclose(tumbling.turn_by(one.as_rotvec()), one.as_matrix(), atol=1e-14)
    between = tumbling.turn_between(one.as_matrix(), two.as_matrix())
    np.testing.assert_allclose(between, (one.inv() * two).as_rotvec(), atol=1e-12)
    half = Rotation.from_rotvec(math.pi * np.array([0.6, 0, -0.8]))
    way = tumbling.turn_between(one.as_matrix(), (one * half).as_matrix())
    np.testing.assert_allclose(np.abs(way), math.pi * np.array([0.6, 0, 0.8]), atol=1e-6)
    a, b = one.as_matrix()[0], two.as_matrix()[0]
    least = Rotation.from_matrix(tumbling.least_turn(a, b))
    np.testing.assert_allclose(least.apply(a), b, atol=1e-14)
    assert least.magnitude() == pytest.approx(math.acos(a @ b))


def test_it_foresees_a_tumble(monkeypatch):
    turn, spin = Rotation.random(rng=5), np.array([0.05, -0.12, 0.08])

    def tumble(_, state):
        turning = Rotation.from_quat(state[:4]).as_matrix() @ state[4:]
        x, y, z, w = state[:4]
        a, b, c = turning
        q = np.array([w * a + b * z - c * y, w * b + c * x - a * z, w * c + a * y - b * x,
                      -a * x - b * y - c * z]) / 2  # fmt: skip
        gathers = np.linalg.solve(INERTIA, -np.cross(state[4:], INERTIA @ state[4:]))
        return np.append(q, gathers)

    start = np.append(turn.as_quat(), spin)
    end = solve_ivp(tumble, (0, 60), start, rtol=1e-11, atol=1e-12).y[:, -1]
    off = []
    for step_s in (tumbling.PLAN_STEP_S, tumbling.PLAN_STEP_S / 2):
        monkeypatch.setattr(tumbling, "PLAN_STEP_S", step_s)
        got, rate = tumbling.foresee(turn.as_matrix(), spin, INERTIA, 60)
        np.testing.assert_allclose(rate, end[4:], atol=1e-6)
        off.append((Rotation.from_quat(end[:4]).inv() * Rotation.from_matrix(got)).magnitude())
    # Far less than a flight can feel, and gone as the fourth power of the step.
    assert off[0] < 1e-4 and off[0] / off[1] == pytest.approx(16, rel=0.2)


def follower(s, client=INERTIA):
    own = tumbling.Body(s.chaser.mass_kg, np.diag(s.chaser.inertia_kg_m2))
    return tumbling.Follower(
        s.flight, s.chaser.thrusters, own, tumbling.Body(100, client), 0.5, 0.4, s.orbit.mu_m3_s2
    )


def test_a_place_beside_a_tumbling_client_moves_as_the_client_carries_it(monkeypatch):
    monkeypatch.setattr(tumbling, "PLAN_STEP_S", 0.05)  # so that differences show only motion
    f, spin = follower(scenario()), np.array([0.05, -0.12, 0.08])
    turn, h = Rotation.random(rng=5).as_matrix(), 1e-2

    def beside(t):
        at = tumbling.foresee(turn, spin, INERTIA, t) if t else (turn, spin)
        return f._beside(*at, (0.7 - 0.05 * t - 0.01 * t**2 / 2, -0.05 - 0.01 * t, -0.01))

    before, now, after = beside(1 - h), beside(1), beside(1 + h)
    r = Rotation.from_matrix
    assert np.linalg.norm(now.position) == pytest.approx(0.5 + 0.4 + 0.7 - 0.055)
    np.testing.assert_allclose(now.velocity, (after.position - before.position) / 2 / h, atol=1e-5)
    np.testing.assert_allclose(
        now.acceleration, (after.velocity - before.velocity) / 2 / h, atol=1e-5
    )
    turning = (r(after.turn) * r(before.turn).inv()).as_rotvec() / 2 / h
    np.testing.assert_allclose(now.rate, turning, atol=1e-5)
    np.testing.assert_allclose(now.gathers, (after.rate - before.rate) / 2 / h, atol=1e-5)
    # Nose to nose, z axes the same way.
    np.testing.assert_allclose(now.turn[:, 0], -now.position / np.linalg.norm(now.position))
    client = tumbling.foresee(turn, spin, INERTIA, 1)[0]
    np.testing.assert_allclose(now.turn[:, 2], client[:, 2], atol=1e-12)


def test_standing_still_beside_the_client_takes_what_hills_equations_say():
    """Nothing to stay behind it, a push down to stay above it, one outwards to stay beside it."""
    s = scenario(flight={"hold_m": [-300, 200, -500]})
    f, asked = follower(s), []

    class Ask:
        def ticks(self, impulse, _):
            asked.append(impulse)

    f._allocate = Ask()
    r, mu = s.orbit.radius_m, s.orbit.mu_m3_s2
    n, (at, facing) = math.sqrt(mu / r**3), f.begin()
    axes = np.array([[0, 1, 0], [0, 0, -1], [-1, 0, 0]])
    place, turning, level = axes.T @ at, np.array([0, 0, n]), np.array([1.0, 0, 0, 0])
    here, speed = np.array([r, 0, 0]), np.array([0, n * r, 0])
    # Placed as it should be in the middle of the window, which is what it steers for.
    early = s.chaser.thrusters.window_ms / 2000
    quaternion = Rotation.from_matrix(axes.T @ facing).as_quat(scalar_first=True)
    own = RigidTruth(
        0,
        here + place,
        speed + np.cross(turning, place),
        quaternion,
        facing.T @ axes @ turning,
        600,
        ICRF,
    )
    client = RigidTruth(0, here, speed, level, np.zeros(3), 100, ICRF)
    f.command(*(oc.ideal_rigid_navigation(x) for x in (own, client)))
    push = facing @ asked[0] / (600 * 2 * early)
    down = 3 * n**2 * at[2]  # above is towards -z
    assert np.linalg.norm(push - [0, n**2 * at[1], -down]) < 0.02 * abs(down)


def test_the_way_there_joins_the_hold_to_the_tumble_and_looks_at_the_client():
    f, spin = follower(scenario()), np.array([0.05, -0.12, 0.08])
    turn = Rotation.from_euler("zy", [100, 20], degrees=True).as_matrix()
    zero = np.zeros(3)
    at, facing = f.begin()
    start = tumbling.Wanted(at, np.array([0, 0.01, 0]), zero, facing, np.array([0, 0.02, 0]), zero)
    # The nose must keep to the client, so the hold turns as its own motion has it.
    nose = facing[:, 0]
    swings = np.cross(at, start.velocity) / (at @ at)
    start = dataclasses.replace(start, rate=swings + 0.02 * nose)
    end = f._beside(turn, spin, (0.7, 0, 0))
    path = tumbling.Path(100, 140, start, end)
    for want, t in ((start, 100), (end, 140)):
        got = path.at(t)
        for key in ("position", "velocity", "acceleration", "turn", "rate"):
            np.testing.assert_allclose(
                getattr(got, key), getattr(want, key), atol=1e-9, err_msg=key
            )
    np.testing.assert_allclose(path.at(140).gathers, end.gathers, atol=1e-9)
    h, r = 1e-3, Rotation.from_matrix
    for t in (107.3, 122.2, 139.1):
        a, now, b = path.at(t - h), path.at(t), path.at(t + h)
        np.testing.assert_allclose(now.velocity, (b.position - a.position) / 2 / h, atol=1e-6)
        np.testing.assert_allclose(now.acceleration, (b.velocity - a.velocity) / 2 / h, atol=1e-6)
        turning = (r(b.turn) * r(a.turn).inv()).as_rotvec() / 2 / h
        np.testing.assert_allclose(now.rate, turning, atol=1e-5)
        np.testing.assert_allclose(now.gathers, (b.rate - a.rate) / 2 / h, atol=1e-5)
        np.testing.assert_allclose(np.cross(now.turn[:, 0], now.position), 0, atol=1e-9)
    t = np.linspace(100, 140, 2001)
    asked = np.array([np.linalg.norm(path.at(x).acceleration) for x in t])
    near = min(np.linalg.norm(path.at(x).position) for x in t)
    total, most, nearest = path.pushing()
    assert total == pytest.approx(np.trapezoid(asked, t), rel=0.01)
    assert most == pytest.approx(asked.max(), rel=0.01) and nearest == pytest.approx(near, abs=0.01)


def test_the_way_in_is_the_gentlest_that_keeps_to_its_limits(flown):
    s, f = flown.s, flown.follower
    c = s.flight.meeting
    lasts = f.starts["closing_in"] - f.starts["meeting"]
    assert c.earliest_s <= lasts <= c.latest_s
    # From how the client stood when the path was chosen, the cost of every time allowed.
    t = f.starts["meeting"]
    turn, spin = tumbling.foresee(
        np.eye(3) @ Rotation.from_rotvec(s.target.turned_deg, degrees=True).as_matrix(),
        np.radians(s.target.tumble_deg_s), np.diag(s.believed.inertia_kg_m2), t,
    )  # fmt: skip
    zero = np.zeros(3)
    at, facing = f.begin()
    start = tumbling.Wanted(at, zero, zero, facing, zero, zero)
    costs = {}
    for later in np.arange(c.earliest_s, c.latest_s + 1e-9, 2):
        end = f._beside(*tumbling.foresee(turn, spin, np.diag(s.believed.inertia_kg_m2), later),
                        (s.flight.final_m, 0, 0))  # fmt: skip
        total, most, near = tumbling.Path(0, later, start, end).pushing()
        if most <= c.acceleration_m_s2 and near >= c.keep_out_m:
            costs[later] = total
    assert len(costs) > 1
    assert costs[lasts] < 1.05 * min(costs.values())


def test_a_short_way_in_is_looked_at_between_its_ends():
    """It starts and ends at rest 10 m and 2 m off, and passes the client between."""
    zero, facing = np.zeros(3), np.eye(3)
    ends = [
        tumbling.Wanted(np.array([0.0, 0, z]), zero, zero, facing, zero, zero) for z in (10, -2)
    ]
    _, most, near = tumbling.Path(0, 0.5, *ends).pushing()
    # A quintic from rest to rest pushes hardest a fifth of the way in: 10 / sqrt 3 times d / t^2.
    assert most == pytest.approx(10 / math.sqrt(3) * 12 / 0.5**2, rel=1e-9)
    assert near < 1e-6


def test_coming_too_near_on_the_way_is_caught(flown, half):
    """Whatever the path said: it is planned anew on the way, and this is what was flown."""
    name = "meeting: inside its keep-out sphere by"
    fine = next(c for c in oc._report(flown.s, flown, half).checks if c.name == name)
    assert fine.passed
    places = [list(p) for p in flown.log["chaser_position_m"]]
    k = flown.log["phase"].index(1) + 1
    keep_out = flown.s.flight.meeting.keep_out_m
    # The sphere is about the middle of the box, and the log is from the centre of mass.
    offset = np.array(flown.s.target.centre_of_mass_m)
    assert np.linalg.norm(offset) > 0.01
    middle = turned(flown.log["target_quaternion"][k]).apply(-offset)
    places[k] = list(middle + [0.0, 0.0, keep_out - 0.25])
    near = twin(flown, log=flown.log | {"chaser_position_m": places})
    bad = next(c for c in oc._report(flown.s, near, half).checks if c.name == name)
    assert not bad.passed and bad.value == pytest.approx(0.25)


def test_no_way_in_takes_longer_than_the_latest_allowed():
    s = scenario()
    window = s.chaser.thrusters.window_ms / 1000
    latest = 40 * window + 0.2 * window  # rounding up would pass it
    meeting = case("orbital_capture")["flight"]["meeting"]
    meeting |= {"earliest_s": latest, "latest_s": latest}
    f = follower(scenario(flight={"meeting": meeting | {"acceleration_m_s2": 1e3}}))
    at, facing = f.begin()
    start = tumbling.Wanted(at, np.zeros(3), np.zeros(3), facing, np.zeros(3), np.zeros(3))
    client = RigidNavigation(
        0, np.zeros(3), np.zeros(3), np.array([0.0, 0, 0, 1]), np.zeros(3), 100.0, ICRF
    )
    assert f._plan(0.0, start, client) is None
    f._config = scenario(flight={"meeting": meeting | {
        "acceleration_m_s2": 1e3, "latest_s": latest + window}}).flight  # fmt: skip
    path = f._plan(0.0, start, client)
    assert path is not None and latest < path.end_s <= latest + window


def test_the_pair_is_steered_with_the_inertia_of_both(flown):
    """Summed here as clouds of points."""
    own, client = flown.chaser, flown.middle()
    s = flown.s
    points, kg = [], []
    for craft, mass, moments in (
        (own, s.chaser.mass_kg, s.chaser.inertia_kg_m2),
        (client, s.believed.mass_kg, s.believed.inertia_kg_m2),
    ):
        spread = sum(moments) / 2 - np.array(moments)
        for axis in range(3):
            for sign in (1, -1):
                arm = np.zeros(3)
                arm[axis] = sign * math.sqrt(3 * spread[axis] / mass)
                points.append(
                    turned(craft.quaternion).apply(arm) + craft.position_m - own.position_m
                )
                kg.append(mass / 6)
    kg, r = np.array(kg), turned(own.quaternion).inv().apply(points)
    r = r - kg @ r / kg.sum()
    whole = np.einsum("i,ij,ij->", kg, r, r) * np.eye(3) - np.einsum("i,ij,ik->jk", kg, r, r)
    nav = [oc.ideal_rigid_navigation(x) for x in (own, client)]
    np.testing.assert_allclose(flown.stopper.inertia(*nav), whole, atol=1e-6 * whole.max())


def test_a_motor_moves_its_joint_no_harder_than_it_can():
    s = scenario()
    grip = arms.Gripper(s.chaser.arms, s.closing, late_s=1.0)
    links = grip.links
    open_rad = np.radians([link.open_deg for link in links])
    np.testing.assert_allclose(grip.rests(5.0, open_rad), open_rad)
    grip.began_s = 10.0
    assert grip.done_s == 10 + 3 + 4 + 4
    # The first arm hears of it a second late.
    moved = grip.rests(11.0, open_rad) - open_rad
    assert not moved[:3].any() and moved[3:].all()
    # Held where it is, each motor pushes until it can push no more.
    pushes = grip.torques(grip.rests(30.0, open_rad)) - grip.torques(open_rad)
    most = [link.torque_n_m for link in links]
    wanted = [link.stiffness_n_m_rad * math.radians(link.closed_deg - link.open_deg)
              for link in links]  # fmt: skip
    np.testing.assert_allclose(pushes, np.clip(wanted, np.negative(most), most), atol=1e-9)
    # Let go of, they end where they are told to.
    near = np.radians([link.closed_deg for link in links])
    np.testing.assert_allclose(grip.rests(30.0, near), near)


def test_it_sees_only_what_navigation_says(monkeypatch):
    """Tell it that the target is 4 cm further along the target's own z, and it lines up there."""
    honest = oc.ideal_rigid_navigation

    def shifted(truth):
        if truth.mass_kg > 500:
            return honest(truth)
        off = turned(truth.quaternion).apply([0, 0, 0.04])
        return honest(dataclasses.replace(truth, position_m=truth.position_m + off))

    monkeypatch.setattr(oc, "ideal_rigid_navigation", shifted)
    f = oc._Flown(scenario(truth={"give_up_s": 46}))
    assert f.at_trigger["lateral_m"] == pytest.approx(0.04, abs=5e-3)


def test_it_does_not_close_on_a_target_that_is_off_to_the_side():
    f = oc._Flown(scenario(flight={"envelope_m": 1e-4}, truth={"give_up_s": 46}))
    assert f.log["gap_m"][-1] < f.s.flight.trigger_m
    assert f.grip.began_s is None and f.log["arm_deg"][-1][0] == pytest.approx(20, abs=0.1)


def test_a_way_there_that_leads_through_the_client_is_refused():
    turn, spin = Rotation.identity(), np.zeros(3)  # its face is on the far side from the hold
    paths = []
    for keep_out_m in (0.1, 1.3):
        d = case("orbital_capture", flight={"hold_m": [-4, 0.5, 0]})
        d["flight"]["meeting"] |= {"keep_out_m": keep_out_m, "latest_s": 100}
        f = follower(oc.Scenario.model_validate(d))
        zero, (at, facing) = np.zeros(3), f.begin()
        client = oc.ideal_rigid_navigation(
            RigidTruth(0, zero, zero, turn.as_quat(scalar_first=True), spin, 100, ICRF)
        )
        paths.append(f._plan(0, tumbling.Wanted(at, zero, zero, facing, zero, zero), client))
    through, none = paths
    t = np.linspace(0, through.end_s, 500)
    assert min(np.linalg.norm(through.at(x).position) for x in t) < 1.3
    assert none is None


def test_the_pair_is_told_to_turn_as_its_attitude_is_told_to_change(flown):
    """The LVLH axes turn once an orbit, and what it is told has to turn with them."""
    own, stopper, orbit = flown.chaser, flown.stopper, flown.s.orbit
    rate = math.sqrt(orbit.mu_m3_s2 / orbit.radius_m**3)
    middle, dt = stopper.starts["stopping"] + stopper.lasts_s / 2, 0.01

    def wanted(since):
        way = Rotation.from_euler("z", rate * since)
        r = way.apply([orbit.radius_m, 0, 0])
        there = dataclasses.replace(own, position_m=r, velocity_m_s=np.cross([0, 0, rate], r))
        return stopper.wanted(middle + since, oc.ideal_rigid_navigation(there))

    before, now, after = (wanted(x) for x in (-dt, 0.0, dt))
    turns = Rotation.from_matrix(after.turn @ before.turn.T).as_rotvec() / (2 * dt)
    np.testing.assert_allclose(now.rate, turns, atol=1e-3 * rate)
    # But for the turning of the axes, which is a hundred times slower.
    slows = (after.rate - before.rate) / (2 * dt)
    np.testing.assert_allclose(now.gathers, slows, atol=0.02 * np.linalg.norm(slows))


def test_the_pair_is_pushed_as_hard_as_the_inertia_of_both_needs(flown):
    """How much more torque it asks for when it turns a little faster than it should."""
    own, client = (oc.ideal_rigid_navigation(x) for x in (flown.chaser, flown.middle()))
    asked = []

    class Ask:
        def ticks(self, _, twist):
            asked.append(twist)

    stopper, w = twin(flown.stopper, _allocate=Ask()), flown.s.stop.bandwidth_rad_s
    window_s, faster = flown.s.chaser.thrusters.window_ms / 1000, np.array([2e-4, -3e-4, 1e-4])
    for more in (0, 1):
        spin = own.omega_rad_s + more * faster
        stopper.command(dataclasses.replace(own, omega_rad_s=spin), client)
    # It steers for the middle of the window, by when the excess has turned it further.
    gain = 2 * w + w**2 * window_s / 2
    wanted = -window_s * gain * stopper.inertia(own, client) @ faster
    np.testing.assert_allclose(asked[1] - asked[0], wanted, rtol=0.03)


# Ways to fail.


def test_a_way_in_that_asks_too_much_is_not_flown():
    weak = case("orbital_capture")["flight"]["meeting"] | {"acceleration_m_s2": 1e-4}
    record = solve(case("orbital_capture", flight={"meeting": weak}))
    assert record.outcome == "no_way_in" and not record.passed
    assert failed(record) == ["guidance: phases never reached"]


def test_it_says_when_time_runs_out():
    record = solve(case("orbital_capture", truth={"give_up_s": 5}))
    assert record.outcome == "never_met" and record.checks[0].value == 1


def test_a_hook_that_never_moves_leaves_the_target_uncaged():
    record = solve(case("orbital_capture", truth={"first_arm_late_s": 50, "parted_s": 0.5}))
    assert record.outcome == "held_askew" and not record.passed
    assert "cage: touched too soon by" in failed(record)
    assert "caged_s" not in record.results
    # The other one is behind it.
    hooks = next(c for c in record.checks if c.name == "cage: hooks not behind the target")
    assert hooks.value == 1 and not hooks.passed


def test_it_can_go_on_steering_until_it_touches(flown):
    f = oc._Flown(scenario(flight={"steers_while_enclosing": True}, truth={"give_up_s": 51}))
    log = {k: np.array(v) for k, v in f.log.items()}
    t = log["time_s"]
    assert f.triggered_s == flown.triggered_s and math.isfinite(f.touched_s)
    window = f.s.chaser.thrusters.window_ms / 1000
    assert log["thruster_share"][(t > f.triggered_s) & (t < f.touched_s)].any()
    assert not log["thruster_share"][t > f.touched_s + window].any()
    # So the box is nearer the middle when it is touched.
    k = int(np.flatnonzero(t <= f.touched_s)[-1])
    drifted = np.interp(f.touched_s, flown.log["time_s"], flown.log["lateral_m"])
    assert log["lateral_m"][k] < drifted / 2


# Each check, against the fault it is there for.


@pytest.mark.parametrize(
    "gate, check",
    [
        ("lateral_m", "trigger: off the way in"),
        ("misaligned_deg", "trigger: misaligned"),
        ("lateral_m_s", "trigger: sideways speed"),
        ("mismatch_deg_s", "trigger: turning unmatched"),
        ("peak_load_n", "arms: peak load"),
        ("pair_attitude_deg", "pair: worst attitude error"),
    ],
)
def test_each_limit_is_held_against_its_own_value(gate, check, flown, caught):
    value = next(c.value for c in caught.checks if c.name == check)
    assert value > 0
    for share, complaints in ((0.9, [check]), (1.1, [])):
        strict = scenario(gates={gate: value * share})
        assert failed(oc._report(strict, flown, flown)) == complaints


@pytest.mark.parametrize(
    "changes, check, outcome",
    [
        ({"caged_s": 1e3}, "cage: touched too soon by", "captured"),
        ({"unhooked_at_end": 1}, "cage: hooks not behind the target", "captured"),
        ({"held_speed_m_s": 2e-3}, "held: speed left between the two", "not_held"),
        ({"held_rate_deg_s": 0.2}, "held: turning left between the two", "not_held"),
        ({"pair_rate_deg_s": lambda: 0.06}, "pair: turning at the end", "lost_attitude"),
        ({"touched_s": 50.0}, "half step: first touch comes sooner or later", "captured"),
    ],
)
def test_a_fault_is_caught_by_the_check_for_it(changes, check, outcome, flown, monkeypatch):
    for key, value in changes.items():
        monkeypatch.setitem(flown.__dict__, key, value)
    second = twin(flown, touched_s=50.06) if "touched_s" in changes else flown
    record = oc._report(flown.s, flown, second)
    assert failed(record) == [check]
    assert record.outcome == outcome


@pytest.mark.parametrize(
    "slip, check",
    [({"slip_m": 6e-3}, "grip: worst slip"), ({"slip_deg": 0.6}, "grip: worst twist")],
)
def test_a_target_that_slips_is_caught(slip, check, flown, monkeypatch):
    for key, value in slip.items():
        monkeypatch.setattr(flown.held, key, value)
    record = oc._report(flown.s, flown, flown)
    assert failed(record) == [check] and record.outcome == "slipped"


def test_a_second_flight_that_ends_elsewhere_is_caught(flown):
    lean = Rotation.from_euler("y", 0.6, degrees=True)

    def leaning(truth, off=0.0):
        q = (turned(truth.quaternion) * lean).as_quat(scalar_first=True)
        return dataclasses.replace(truth, quaternion=q, position_m=truth.position_m + off)

    target = twin(flown, target=leaning(flown.target, 6e-3))
    assert failed(oc._report(flown.s, flown, target)) == [
        "half step: the target is held elsewhere", "half step: the target is held turned",
    ]  # fmt: skip
    both = twin(flown, chaser=leaning(flown.chaser))
    assert "half step: the pair ends turned" in failed(oc._report(flown.s, flown, both))


@pytest.mark.parametrize("forgotten", ["tide", "thrusters", "arms"])
def test_books_that_leave_something_out_do_not_close(forgotten, monkeypatch):
    honest = oc._Flown.outside

    def forgets(f):
        kept = f._on, f._masses, f.s
        if forgotten == "thrusters":
            f._on = np.zeros_like(f._on)
        elif forgotten == "arms":
            f._masses = f._masses[:2]
        else:
            f._masses = []
        out = honest(f)
        f._on, f._masses, f.s = kept
        return out

    monkeypatch.setattr(oc._Flown, "outside", forgets)
    # Only as far as a second of steering after the trigger.
    f = oc._Flown(scenario(flight={"steers_while_enclosing": True}, truth={"give_up_s": 47.5}))
    broken = failed(oc._report(f.s, f, None))
    assert broken[-1] == "free: angular momentum against the tide"
    if forgotten != "arms":
        assert "free: momentum against the tide" in broken


@pytest.mark.parametrize(
    "section, wrong, complaint",
    [
        ("target", {"inertia_kg_m2": [1, 1, 9]}, "no solid body"),
        ("target", {"centre_of_mass_m": [0, 0.4, 0]}, "outside"),
        ("truth", {"contact_step_us": 3000}, "uneven"),
        ("truth", {"step_ms": 15}, "whole number"),
        ("flight", {"hold_m": [-1, 0, 0]}, "inside keep_out"),
        ("flight", {"trigger_m": 0.6}, "further out"),
        ("believed", {"mass_kg": -1}, "greater than"),
    ],
)
def test_nonsense_is_refused(section, wrong, complaint):
    with pytest.raises(ValidationError, match=complaint):
        scenario(**{section: wrong})


def test_arms_heavier_than_their_craft_are_refused():
    with pytest.raises(ValueError, match="too heavy"):
        oc._Flown(scenario(chaser={"mass_kg": 25}))


def test_a_run_repeats_itself_exactly(flown):
    short = {"truth": {"give_up_s": 50}}
    one, two = (oc._Flown(scenario(**short)) for _ in range(2))
    assert one.log == two.log
    n = len(one.log["time_s"]) - 1
    assert one.log["gap_m"][:n] == flown.log["gap_m"][:n]


def test_the_second_flight_is_flown_at_half_the_step(flown, half, monkeypatch):
    step_s = flown.s.truth.contact_step_us / 1e6
    assert half.touched_s / (step_s / 2) == pytest.approx(round(half.touched_s / (step_s / 2)))
    assert half.touched_s == pytest.approx(flown.touched_s, abs=0.02)
    # Close, and yet not the same sums.
    assert (half.target.quaternion != flown.target.quaternion).any()
    asked = []

    def fly(s, finer=1, repeat=None):
        asked.append((finer, repeat))
        return flown

    monkeypatch.setattr(oc, "_Flown", fly)
    oc.execute(flown.s)
    assert asked == [(1, None), (2, flown)]


def test_momentum_is_held_against_what_the_two_exchange(caught, flown, log):
    """Two that circle each other have speed between them, though neither sees the other move."""
    k = int(np.flatnonzero(log["time_s"] == flown.triggered_s)[0])
    rate = math.sqrt(flown.s.orbit.mu_m3_s2 / flown.s.orbit.radius_m**3)
    apart = log["chaser_velocity_m_s"][k] + np.cross([0, -rate, 0], log["chaser_position_m"][k])
    exchanged = 600 * 95 / 695 * np.linalg.norm(apart) + caught.results["pair_impulse_n_s"]
    limits = {c.name: c.limit for c in caught.checks}
    assert limits["free: momentum against the tide"] == pytest.approx(1e-6 * exchanged, rel=1e-3)
    assert np.linalg.norm(apart) > 1.2 * log["closing_m_s"][k]


def test_the_nearest_and_the_hardest_of_a_curve_are_found_exactly():
    rng = np.random.default_rng(4)
    for _ in range(50):
        lasts = rng.uniform(0.5, 60)
        start, end = (
            (rng.normal(size=3) * 5, rng.normal(size=3) * 5 / lasts, rng.normal(size=3) / lasts**2)
            for _ in range(2)
        )
        way = tumbling.Quintic(start, end, lasts)
        places, pushes = way.sample(np.linspace(0, lasts, 20_001))
        near, most = way.extremes()
        looked = np.linalg.norm(places, axis=1).min(), np.linalg.norm(pushes, axis=1).max()
        assert near <= looked[0] + 1e-9 and most >= looked[1] * (1 - 1e-9)
        assert near == pytest.approx(looked[0], abs=1e-2) and most == pytest.approx(
            looked[1], rel=1e-5
        )
