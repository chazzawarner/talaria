"""The ship and the tower: the air on it, its engines, its flight software and its catch, on a short
flight. The real flight that `starship_flight15` copies is compared at the end, each night."""

import math

import numpy as np
import pytest
import yaml
from conftest import ROOT, document, fly_once
from pydantic import ValidationError
from scipy.optimize import lsq_linear
from scipy.spatial.transform import Rotation
from talaria_basilisk import Scene
from talaria_contracts import EARTH_SITE_ENU, STANDARD_GRAVITY_M_S2, RigidNavigation
from talaria_lab import flip_flight, gimbal
from talaria_lab.air import Air, Shape, Surfaces
from talaria_lab.flip_flight import CAPTURE, FALL, FLIP, SHUT_DOWN, Plan, Point
from talaria_lab.gimbal import Cluster, _fits, direction, point
from talaria_lab.problems import pose, solve
from talaria_lab.problems import tower_catch as tc


def case(**changes):
    return document("tower_catch", **changes)


@pytest.fixture(autouse=True)
def _once(request, monkeypatch):
    fly_once(request, monkeypatch, tc._Catch)


@pytest.fixture(scope="module")
def caught():
    return solve(case())


@pytest.fixture(scope="module")
def log(caught):
    return {k: np.array(v) for k, v in caught.telemetry.items()}


def check(record, name):
    return next(c for c in record.checks if c.name.startswith(name))


def turned(log):
    return Rotation.from_quat(log["quaternion"], scalar_first=True)


SCENARIO = pose(case())[1]
SHAPE, CLUSTER = SCENARIO.ship.shape, SCENARIO.ship.engines
SURFACES = Surfaces(SHAPE, SCENARIO.ship.centre_of_mass_m)
BELOW = SCENARIO.ship.centre_of_mass_m - CLUSTER.pivot_height_m
AXES = np.array([SCENARIO.tower.along, np.cross([0, 0, 1], SCENARIO.tower.along), [0.0, 0.0, 1.0]])


# The air


def test_basilisk_and_the_lab_feel_the_same_air():
    """Two implementations, in any attitude, turning or not, with the flaps anywhere."""
    air = Air(density_kg_m3=1.2, scale_height_m=9000, wind_m_s=(3, -5, 1))
    rng = np.random.default_rng(4)
    for _ in range(20):
        q = Rotation.random(rng=rng)
        v, w = rng.normal(0, 60, 3), rng.normal(0, 0.3, 3)
        folds = rng.uniform(0, 1.4, 4)
        height = rng.uniform(0, 3000)
        xml = f"""<mujoco><worldbody><body name="ship" pos="0 0 {height}"
          quat="{" ".join(map(str, q.as_quat(scalar_first=True)))}"><freejoint/>
          <inertial pos="0 0 0" mass="1e5" diaginertia="1e7 1e7 1e6"/><site name="centre"/>
          </body></worldbody></mujoco>"""
        scene = Scene(xml, gravity_m_s2=(0, 0, 0), step_ns=1000, sites=["centre"])
        scene.fly_in("centre", *SURFACES.for_basilisk(air))
        scene.set_velocity("ship", v.tolist(), w.tolist())
        for k, fold in enumerate(folds):
            scene.set_plate(k, float(fold))
        own = SURFACES.load(
            air.density(height), q.inv().apply(v - np.array(air.wind_m_s)), w, folds
        )
        for one, other in zip(scene.air_load(), own, strict=True):
            np.testing.assert_allclose(one, other, rtol=1e-9, atol=1e-3)


def test_broadside_a_hull_is_a_cylinder_and_end_on_a_disc():
    bare = SHAPE.model_copy(
        update={
            k: getattr(SHAPE, k).model_copy(update={"area_m2": 1e-9}) for k in ("forward", "aft")
        }
    )
    still = np.zeros(3)
    hull = Surfaces(bare, 20.8)
    push = hull.load(1.2, np.array([50.0, 0, 0]), still, [0] * 4)[0]
    # The outline's area, by a rule of its own.
    z = np.linspace(0, SHAPE.length_m, 200_001)
    outline = 2 * np.trapezoid(SHAPE.radius_at(z), z)
    assert push[0] == pytest.approx(-0.6 * 0.6 * outline * 2500, rel=1e-3)
    section = math.pi * 4.5**2
    for v, drag in ((50.0, SHAPE.nose_drag), (-50.0, SHAPE.tail_drag)):
        push = hull.load(1.2, np.array([0, 0, v]), still, [0] * 4)[0]
        assert push[2] == pytest.approx(-math.copysign(0.6 * drag * section * 2500, v))


def test_a_folded_flap_pushes_less_and_each_turns_the_craft_its_own_way():
    fall = np.array([90.0, 0.0, 0.0])
    folds = np.full(4, 0.6)
    now = SURFACES.flaps(1.1, fall, np.zeros(3), folds)
    # Nose up is a turn about -y: forward flaps lift the nose, aft ones the tail.
    assert (now[:2, 1] < 0).all() and (now[2:, 1] > 0).all()
    np.testing.assert_allclose(now[::2, 0], -now[1::2, 0])  # and left against right
    more = SURFACES.flaps(1.1, fall, np.zeros(3), folds + 0.2)
    assert (np.abs(more[:, 1]) < np.abs(now[:, 1])).all()


def test_turning_is_resisted():
    fall = np.array([90.0, 0.0, 0.0])
    for axis in range(3):
        w = np.zeros(3)
        w[axis] = 0.2
        turn = [SURFACES.load(1.1, fall, s * w, [0.6] * 4)[1][axis] for s in (1, -1)]
        assert turn[0] < turn[1]


# The engines


@pytest.mark.parametrize("lit", [[0, 1, 2], [0, 1], [0]])
def test_the_engines_give_the_torque_asked_for(lit):
    """Added up again from where each engine is and which way it points."""
    rng = np.random.default_rng(1)
    for _ in range(50):
        wanted = rng.uniform(-1, 1, 3) * [3e6, 3e6, 5e4]
        throttle, swivels = point(CLUSTER, BELOW, lit, len(lit) * 1.5e6, wanted)
        given = np.zeros(3)
        for k in lit:
            at = np.array([*CLUSTER.positions_m[k], -BELOW])
            given += np.cross(at, throttle * CLUSTER.thrust_n * direction(swivels[k]))
        if len(lit) == 1:
            given, wanted = given[:2], wanted[:2]  # one engine cannot roll it
        # What is left is the cosine of a small swivel.
        np.testing.assert_allclose(given, wanted, atol=0.04 * 3e6)


def test_engines_never_swivel_too_far_and_give_up_roll_first():
    huge = np.array([0.0, 4e7, 3e6])
    _, swivels = point(CLUSTER, BELOW, [0, 1, 2], 3e6, huge)
    size = np.degrees([math.acos(direction(s)[2]) for s in swivels])
    np.testing.assert_allclose(size, CLUSTER.gimbal_deg, atol=1e-6)
    np.testing.assert_allclose(swivels, np.broadcast_to(swivels[0], (3, 2)), atol=0.06)


def test_an_engine_in_the_middle_does_not_stop_the_others_rolling_the_craft():
    row = CLUSTER.model_copy(update={"positions_m": ((0.0, 0.0), (1.0, 0.0), (-1.0, 0.0))})
    _, swivels = point(row, BELOW, [0, 1, 2], 3e6, np.array([0.0, 0.0, 1e5]))
    each = [direction(s) for s in swivels]
    throttle = 3e6 / 3
    turn = sum(
        np.cross([*p, 0.0], throttle * d)[2] for p, d in zip(row.positions_m, each, strict=True)
    )
    assert turn == pytest.approx(1e5, rel=1e-6)
    # Rounding hides it there: the middle engine is asked for a little, and not for nothing.
    more = np.array([[0.0, 0.0], [0.0, 5.0], [0.0, -5.0]])
    assert _fits(np.zeros((3, 2)), more, 10.0) == 1 and _fits(np.zeros((3, 2)), more, 2.5) == 0.5


def test_throttle_keeps_to_what_an_engine_can_do():
    assert point(CLUSTER, BELOW, [0], 1.0, np.zeros(3))[0] == CLUSTER.least_throttle
    assert point(CLUSTER, BELOW, [0], 1e9, np.zeros(3))[0] == 1
    assert point(CLUSTER, BELOW, [], 1e9, np.zeros(3))[0] == 0


# The flight software


def least_jerk(start, end, span, free=False):
    """The same flight as a big least-squares problem over jerk held for 1/200 of the time."""
    n = 200
    h = span / n
    left = span - (np.arange(n) + 1) * h
    # What a unit of jerk in each piece adds to the acceleration, speed and place at the end.
    rows = np.array([np.full(n, h), h * left + h**2 / 2,
                     h * left**2 / 2 + h**2 * left / 2 + h**3 / 6])  # fmt: skip
    x, v, a = start
    drift = np.array([a, v + a * span, x + v * span + a * span**2 / 2])
    gap = np.array(end[::-1]) - drift
    if free:
        rows, gap = rows[:2], gap[:2]
    jerk = rows.T @ np.linalg.solve(rows @ rows.T, gap)
    return jerk


@pytest.mark.parametrize("free", [False, True])
def test_a_plan_along_the_ground_has_the_least_jerk(free):
    """Against a numerical solution that knows nothing of polynomials."""
    here, v, a = np.array([-70.0, 3, 0]), np.array([33.0, -1, 0]), np.array([-7.0, 0.5, 0])
    span, to_v, to_a = 5.2, np.array([3.0, 0, 0]), np.array([-3.5, 0, 0])
    there = np.array([8.0, 0, 0])
    if free:
        there = here + (v + to_v) / 2 * span + (a - to_a) * span**2 / 12
    zero = np.zeros(3)
    plan = Plan(0.0, span, Point(here, v, a, zero), Point(there, to_v, to_a, zero))
    middles = (np.arange(200) + 0.5) * span / 200
    flown = np.array([plan.at(t).jerk_m_s3 for t in middles])
    for k in range(2):
        best = least_jerk((here[k], v[k], a[k]), (there[k], to_v[k], to_a[k]), span, free)
        np.testing.assert_allclose(flown[:, k], best, atol=2e-3 * np.abs(best).max())
    end = plan.at(span)
    np.testing.assert_allclose(end.position_m[:2], there[:2], atol=1e-9)
    np.testing.assert_allclose(end.velocity_m_s[:2], to_v[:2], atol=1e-9)
    np.testing.assert_allclose(end.acceleration_m_s2[:2], to_a[:2], atol=1e-9)


def test_a_plan_upward_is_the_least_effort_there_is():
    """D'Souza's law with a set time: least squared acceleration, found here by a solver."""
    n, span = 400, 6.3
    h = span / n
    left = span - (np.arange(n) + 0.5) * h
    a = np.array([np.full(n, h), h * left])
    z, v, to_z, to_v = 110.0, -31.5, 1.2, -1.2
    b = [to_v - v, to_z - z - v * span]
    weight = 1e4
    solved = lsq_linear(
        np.vstack([weight * a, np.eye(n)]), np.r_[weight * np.array(b), np.zeros(n)]
    )
    zero = np.zeros(3)
    plan = Plan(0.0, span, Point(np.array([0, 0, z]), np.array([0, 0, v]), zero, zero),
                Point(np.array([0, 0, to_z]), np.array([0, 0, to_v]), zero, zero))  # fmt: skip
    flown = [plan.at((k + 0.5) * h).acceleration_m_s2[2] for k in range(n)]
    np.testing.assert_allclose(flown, solved.x, atol=1e-2)


def test_the_point_it_steers_by_is_not_pushed_the_wrong_way():
    """Push the engines' end sideways for a moment. The centre of mass sets off that way, but what
    the flight software steers by must not: there, swinging the nose back cancels it."""
    ship, tower = SCENARIO.ship, SCENARIO.tower
    known = flip_flight.Known(
        ship.shape, SCENARIO.air, ship.engines, ship.centre_of_mass_m, ship.pins.height_m,
        ship.inertia_kg_m2, SCENARIO.initial.mass_kg, ship.roll_torque_n_m,
        tower.middle_m, tower.along, SCENARIO.gravity_m_s2,
    )  # fmt: skip
    computer = flip_flight.Computer(SCENARIO.flight, known)
    impulse = np.array([1e5, 0, 0])
    speed = impulse / SCENARIO.initial.mass_kg
    spin = np.cross([0, 0, -BELOW], impulse) / np.array(ship.inertia_kg_m2)
    nav = RigidNavigation(
        0, tower.middle_m, speed, np.array([1.0, 0, 0, 0]), spin, SCENARIO.initial.mass_kg,
        EARTH_SITE_ENU,
    )  # fmt: skip
    size = np.linalg.norm(speed)
    computer.phase = FLIP  # by its centre of mass, until the engines steer
    assert np.linalg.norm(computer._here(nav)[1]) == pytest.approx(size)
    computer.phase = CAPTURE
    assert np.linalg.norm(computer._here(nav)[1]) < 1e-9 * size


def test_flight_software_sees_only_navigation(monkeypatch):
    seen = []
    inner = flip_flight.Computer.command

    def spy(self, nav, pressed):
        seen.append((type(nav), type(pressed)))
        return inner(self, nav, pressed)

    monkeypatch.setattr(flip_flight.Computer, "command", spy)
    solve(case(truth={"give_up_s": 1.0}))
    assert set(seen) == {(RigidNavigation, tuple)}


def test_a_tower_believed_to_be_elsewhere_is_missed(monkeypatch):
    """The software flies to where it is told the arms are, and the arms do not come to it."""
    inner = tc.Known

    def wrong(*args):
        known = list(args)
        known[8] = known[8] + 5 * AXES[1]
        return inner(*known)

    monkeypatch.setattr(tc, "Known", wrong)
    record = solve(case())
    assert not record.passed and record.outcome != "caught"


# The whole flight


def test_it_is_caught_and_passes_every_check(caught):
    assert caught.outcome == "caught"
    assert caught.passed, [c for c in caught.checks if not c.passed]
    assert caught.telemetry["phase"][-1] == caught.backend["phases"].index(SHUT_DOWN)


def test_it_repeats_itself_exactly(caught):
    assert solve(case()).telemetry_sha256 == caught.telemetry_sha256


def test_every_phase_is_flown_in_turn(caught, log):
    names = caught.backend["phases"]
    assert names == [FALL, FLIP, "three_engines", "two_engines", CAPTURE, SHUT_DOWN]
    assert (np.diff(log["phase"]) >= 0).all()
    assert set(log["phase"].astype(int)) == set(range(6))
    lit = (log["throttle"] > 0).sum(1)
    for name, engines in ((FALL, 0), ("three_engines", 3), ("two_engines", 2), (CAPTURE, 1)):
        rows = np.flatnonzero(log["phase"] == names.index(name))[1:]
        assert set(lit[rows]) == {engines}


def test_the_motion_recorded_hangs_together(log):
    """Places, speeds, attitudes and turn rates, each against the slope of the other."""
    t = log["time_s"]
    dt = np.diff(t)[:, None]
    air = t[1:] < t[np.argmax(log["pin_contact"].any(1))]
    mean = (log["velocity_m_s"][1:] + log["velocity_m_s"][:-1]) / 2
    np.testing.assert_allclose(np.diff(log["position_m"], axis=0)[air], (mean * dt)[air], atol=2e-3)
    q = turned(log)
    rate = (q[:-1].inv() * q[1:]).as_rotvec() / dt
    mean = (log["omega_rad_s"][1:] + log["omega_rad_s"][:-1]) / 2
    np.testing.assert_allclose(rate[air], mean[air], atol=2e-3)


def test_what_is_plotted_follows_from_where_the_ship_is(log):
    ship, tower = SCENARIO.ship, SCENARIO.tower
    q = turned(log)
    nose = q.apply([0, 0, 1]) @ AXES.T
    np.testing.assert_allclose(log["pitch_deg"], np.degrees(np.arctan2(nose[:, 2], nose[:, 0])),
                               atol=1e-6)  # fmt: skip
    out = (ship.pins.inner_m + ship.pins.outer_m) / 2
    up = ship.pins.height_m - ship.centre_of_mass_m
    for k, side in enumerate((1, -1)):
        at = log["position_m"] + q.apply([0, side * out, up]) - tower.middle_m
        np.testing.assert_allclose(log["pins_m"].reshape(-1, 2, 3)[:, k], at @ AXES.T, atol=1e-6)
    above = log["position_m"][:, 2] + up - tower.rail_height_m
    np.testing.assert_allclose(log["above_arms_m"], above, atol=1e-6)
    v = log["velocity_m_s"]
    fast = np.linalg.norm(v, axis=1) > 1
    cosine = (q.apply([0, 0, 1]) * v).sum(1)[fast] / np.linalg.norm(v[fast], axis=1)
    np.testing.assert_allclose(log["angle_of_attack_deg"][fast], np.degrees(np.arccos(cosine)),
                               atol=1e-4)  # fmt: skip


def test_propellant_follows_from_the_throttle(log):
    np.testing.assert_allclose(log["thrust_n"], log["throttle"].sum(1) * CLUSTER.thrust_n, atol=0.1)
    # Throttle is recorded at the end of each stretch and held over 10 ms: both sums bracket it.
    spent = np.diff(log["time_s"]) * log["thrust_n"][1:]
    used = spent.sum() / (CLUSTER.isp_s * STANDARD_GRAVITY_M_S2)
    assert used == pytest.approx(log["mass_kg"][0] - log["mass_kg"][-1], rel=5e-3)


def test_engines_and_flaps_keep_to_their_limits(log):
    dt = np.diff(log["time_s"])
    lit = log["throttle"][log["throttle"] > 0]
    assert lit.min() >= CLUSTER.least_throttle and lit.max() <= 1
    swivel = log["gimbal_deg"].reshape(-1, 3, 2)
    a, b = np.radians(swivel).T
    assert np.degrees(np.arccos(np.cos(a) * np.cos(b))).max() <= CLUSTER.gimbal_deg + 0.02
    swing = np.linalg.norm(np.diff(swivel, axis=0), axis=2).max(1)
    assert (swing <= CLUSTER.gimbal_rate_deg_s * dt + 1e-6).all()
    fold = np.abs(np.diff(log["flap_deg"], axis=0)).max(1)
    assert (fold <= SHAPE.aft.rate_deg_s * dt + 1e-6).all()
    assert log["flap_deg"].min() >= 0 and log["flap_deg"].max() <= SHAPE.aft.folded_deg + 1e-6
    # Flaps do steer the fall, and gimbals the burn.
    assert np.ptp(log["flap_deg"][log["phase"] == 0], axis=0).max() > 5
    assert np.abs(swivel[log["phase"] == 1]).max() > 10


def test_cold_gas_rolls_it_only_on_one_engine(log):
    alone = (log["throttle"] > 0).sum(1) == 1
    assert np.abs(log["roll_torque_n_m"][~alone]).max() == 0
    assert 0 < np.abs(log["roll_torque_n_m"][alone]).max() <= SCENARIO.ship.roll_torque_n_m


def test_the_air_recorded_is_the_air_worked_out_again(log):
    q = turned(log)
    for k in range(1, len(log["time_s"]), 97):
        density = 1.225 * math.exp(-log["position_m"][k][2] / 10200)
        force, turn = SURFACES.load(
            density, q[k].inv().apply(log["velocity_m_s"][k]), log["omega_rad_s"][k],
            np.radians(log["flap_deg"][k]),
        )  # fmt: skip
        np.testing.assert_allclose(log["air_force_n"][k], q[k].apply(force), atol=1)
        np.testing.assert_allclose(log["air_torque_n_m"][k], turn, atol=20)


def test_the_arms_give_by_what_they_carry(caught, log):
    weight = log["mass_kg"][-1] * SCENARIO.gravity_m_s2
    held = log["arm_travel_m"][-1].sum() * SCENARIO.tower.stiffness_n_m
    assert held == pytest.approx(weight, rel=1e-3)
    each = weight / 2 / SCENARIO.tower.stiffness_n_m
    np.testing.assert_allclose(log["arm_travel_m"][-1], each, rtol=0.02)
    touched = np.argmax(log["arm_force_n"][:, 2] < 0)
    assert np.abs(log["arm_travel_m"][:touched]).max() < 1e-6
    assert log["time_s"][touched] == pytest.approx(caught.results["contact_time_s"], abs=0.021)
    assert log["pin_contact"][:touched].max() == 0 and log["pin_contact"][-1].all()


def test_catching_it_takes_the_impulse_that_newton_says(log):
    """From touch to rest, what the arms gave is what weight, engines and motion need."""
    start = np.argmax(log["arm_force_n"][:, 2] < 0) - 1
    stop = start + 100
    t = log["time_s"][start : stop + 1]
    assert np.diff(t).max() < 0.011
    body = turned(log)[start : stop + 1]
    push = [
        sum(
            r.apply(f * CLUSTER.thrust_n * direction(np.radians(g)))[2]
            for f, g in zip(fs, gs, strict=True)
        )
        for r, fs, gs in zip(
            body, log["throttle"][start:], log["gimbal_deg"].reshape(-1, 3, 2)[start:], strict=False
        )
    ]
    m = log["mass_kg"][start : stop + 1]
    net = np.array(push) + log["air_force_n"][start : stop + 1, 2] - m * SCENARIO.gravity_m_s2
    gained = m[-1] * log["velocity_m_s"][stop, 2] - m[0] * log["velocity_m_s"][start, 2]
    arms = -np.trapezoid(log["arm_force_n"][start : stop + 1, 2], t)
    assert arms == pytest.approx(gained - np.trapezoid(net, t), rel=0.02)


def test_it_stands_up_before_the_engine_stops(caught, log):
    """Let go while still leaning, it swings from its pins like a pendulum."""
    after = log["time_s"] - caught.results["contact_time_s"]
    lean = np.degrees(np.arccos(np.clip(turned(log).apply([0, 0, 1])[:, 2], -1, 1)))
    stop = np.argmax((after > 0) & (log["throttle"].sum(1) == 0))
    assert after[stop] <= SCENARIO.flight.capture.steady_s + 0.1  # its orders, then a row
    touched = caught.results["contact_lean_deg"]
    assert lean[stop] < touched / 2
    assert lean[stop:].max() < touched / 2


# Planted bugs: each check has to see the fault it is there for.


def test_an_engine_that_never_lights_is_not_caught():
    record = solve(case(truth={"dead_engines": [1]}))
    assert record.outcome == "missed_the_arms" and not record.passed
    assert not check(record, "flip: angle").passed


def test_half_as_much_again_of_air_is_not_a_steady_fall():
    assert not check(solve(case(truth={"thicker_air": 1.5})), "fall: air").passed


def test_an_empty_tank_ends_the_flight():
    dry = SCENARIO.initial.mass_kg - 9000
    record = solve(case(ship={"dry_mass_kg": dry}))
    assert record.outcome == "out_of_propellant" and not record.passed


def test_coming_down_too_fast_is_seen():
    s = case()
    s["flight"]["capture"]["descent_speed_m_s"] = 2.5
    s["flight"]["phases"][1]["velocity_m_s"] = [0, 0, -2.5]
    record = solve(s)
    assert not check(record, "contact: sink rate").passed


def test_a_turn_that_is_too_quick_is_seen():
    s = case()
    s["gates"]["flip_rate_deg_s"] = 30
    assert not check(solve(s), "flip: peak turn rate").passed


def test_arms_too_soft_to_hold_it_are_seen():
    record = solve(case(tower={"stiffness_n_m": 1.2e6}))
    assert not check(record, "arms: peak travel").passed
    assert record.outcome == "arms_bottomed_out"


def test_arms_too_stiff_knock_it():
    record = solve(case(tower={"stiffness_n_m": 5e8, "damping_n_s_m": 1e3}))
    assert not check(record, "arms: peak load").passed


def test_still_swinging_is_not_rest():
    record = solve(case(tower={"rocking_m": 0.0}))
    assert not check(record, "rest: speed").passed
    assert record.outcome == "not_at_rest"


@pytest.mark.parametrize(
    "name, along, across",
    [("contact: off the catch", 4, 0), ("contact: off the middle", 0, 0.3)],
)
def test_arms_not_where_they_are_believed_to_be_are_seen(monkeypatch, name, along, across):
    inner = tc.Known

    def wrong(*args):
        known = list(args)
        known[8] = known[8] + along * AXES[0] + across * AXES[1]
        return inner(*known)

    monkeypatch.setattr(tc, "Known", wrong)
    assert not check(solve(case()), name).passed


def test_a_ship_that_is_not_square_to_the_arms_is_seen(monkeypatch):
    inner = flip_flight.Computer._facing
    aside = Rotation.from_euler("z", 5, degrees=True)
    monkeypatch.setattr(flip_flight.Computer, "_facing", lambda c, nose: aside * inner(c, nose))
    twist = check(solve(case()), "contact: twist")
    assert not twist.passed and twist.value == pytest.approx(5, abs=1.5)


def test_standing_on_an_engine_far_to_one_side_is_seen_as_leaning():
    s = case()
    s["ship"]["engines"]["positions_m"] = [[1.0, 2.4], [1.0, -2.4], [-1.1, 0]]
    assert not check(solve(s), "contact: lean").passed


def test_drifting_at_the_touch_is_seen():
    s = case()
    s["flight"]["phases"][1]["velocity_m_s"] = [1.5, 0, -1.2]
    s["flight"]["phases"][1]["push_m_s2"] = [-2.5, 0]
    s["flight"]["phases"][1]["target_m"] = [0, 0, 0]
    record = solve(s)
    assert not check(record, "contact: drift").passed


def test_a_push_from_nowhere_is_caught_by_the_books(monkeypatch):
    inner = Scene.push

    class Pushed:
        def __init__(self, *args, **kwargs):
            self._scene = Scene(*args, **kwargs)

        def __getattr__(self, name):
            return getattr(self._scene, name)

        def push(self, site, force, torque):
            if site == "engine_0":
                force = [1.01 * f for f in force]
            inner(self._scene, site, force, torque)

    monkeypatch.setattr(tc, "Scene", Pushed)
    assert not check(solve(case()), "books").passed


def test_basilisk_feeling_another_air_is_caught(monkeypatch):
    inner = Surfaces.for_basilisk

    def thicker(self, air):
        flow, slices, plates = inner(self, air)
        return (flow[0] * 1.001, *flow[1:]), slices, plates

    monkeypatch.setattr(Surfaces, "for_basilisk", thicker)
    assert not check(solve(case()), "air: Basilisk's").passed


@pytest.mark.half_step
def test_an_answer_that_depends_on_the_step_is_caught(monkeypatch):
    class Coarse(tc._Catch):
        def __init__(self, s, finer=1, repeat=None):
            thicker = s.truth.model_copy(update={"thicker_air": 1 + 0.002 * (finer - 1)})
            super().__init__(s.model_copy(update={"truth": thicker}), finer, repeat)

    monkeypatch.setattr(tc, "_Catch", Coarse)
    assert not check(solve(case()), "half step").passed


def test_a_push_the_arms_do_not_give_is_not_weight(monkeypatch):
    """Rest is judged by what the arms carry: a ship held up by something else is not caught."""
    inner = tc._Catch._note

    def light(self, truth):
        inner(self, truth)
        self.log["arm_travel_m"][-1] = [0.99 * x for x in self.log["arm_travel_m"][-1]]

    monkeypatch.setattr(tc._Catch, "_note", light)
    assert not check(solve(case()), "rest: arms' springs").passed


def test_one_pin_off_the_arms_is_seen(monkeypatch):
    inner = tc._Catch._over_rails
    monkeypatch.setattr(tc._Catch, "_over_rails", lambda self, pins: [inner(self, pins)[0], False])
    record = solve(case())
    assert not check(record, "rest: pins off").passed and record.outcome == "not_at_rest"


# Against the real flight


def reading(seconds=26.0, count=14):
    """A display that shows the flight below, 1.1 s late and from another zero."""
    t = np.linspace(0, 30, 3001)
    height = np.where(t < 20, 1200 - 55 * t, 100 * np.exp(-(t - 20) / 2))
    before = np.linspace(seconds, 2, count)
    shown = np.interp(30 - before - 1.1, t, height) + 137
    return dict(time_s=t.tolist(), above_arms_m=height.tolist()), before, shown


def readings(before, shown):
    altitude = [list(p) for p in zip(before, shown, strict=True)]
    return dict(source="made up", first_engine_s=18.0, altitude=altitude)


def test_a_late_display_with_another_zero_is_lined_up():
    log, before, shown = reading()
    s = pose(case(reference=readings(before, shown)))[1]
    off, added, late = tc.against_reference(s, log, 30.0)
    assert np.abs(off).max() < 0.5
    assert added == pytest.approx(-137, abs=1) and late == pytest.approx(1.1, abs=0.03)


def test_a_faster_fall_does_not_line_up():
    log, before, shown = reading()
    s = pose(case(reference=readings(before, 137 + (shown - 137) * 0.9)))[1]
    off, _, _ = tc.against_reference(s, log, 30.0)
    assert np.sqrt(np.mean(off**2)) > 15


@pytest.mark.parametrize(
    "path, value, message",
    [
        (("flight", "flip", "ignition_height_m"), 5000, "above the height"),
        (("flight", "capture", "engines"), 4, "more than the ship's 3"),
        (("flight", "period_ms"), 15, "whole number of steps"),
        (("truth", "dead_engines"), [3], "not one of the ship's"),
        (("initial", "mass_kg"), 1000, "lighter than when dry"),
        (("tower", "rail_inner_m"), 6, "do not reach"),
        (("ship", "pins", "inner_m"), 6, "less than outer_m"),
        (("ship", "engines", "positions_m"), [[0, 1], [0, 1]], "share a place"),
        (
            ("ship",),
            case()["ship"]
            | {
                "visual": "starship",
                "engines": case()["ship"]["engines"]
                | {"positions_m": [[1, 0], [-1, 0], [0, 1], [0, -1]]},
            },
            "has 3 engines",
        ),
        (("flight", "phases"), [case()["flight"]["phases"][0]] * 2, "a name of its own"),
        (("flight", "phases"), [case()["flight"]["phases"][0] | {"name": "fall"}], "a name of its"),
        (("frame",), "moon_site_enu", "earth_site_enu"),
    ],
)
def test_nonsense_is_refused(path, value, message):
    d = case()
    at = d
    for key in path[:-1]:
        at = at.setdefault(key, {})
    at[path[-1]] = value
    with pytest.raises(ValidationError, match=message):
        pose(d)


def test_the_frame_is_registered():
    assert SCENARIO.frame == EARTH_SITE_ENU
    assert isinstance(SHAPE, Shape) and isinstance(CLUSTER, Cluster) and gimbal.Nozzles(CLUSTER)


@pytest.fixture(scope="module")
def flight15():
    return solve(yaml.safe_load((ROOT / "scenarios" / "starship_flight15.yaml").read_text()))


@pytest.mark.example
def test_it_falls_as_fast_as_the_real_ship(flight15):
    """The webcast's altitude from 1.95 km to 1.05 km, before anything was lit. The ship's mass was
    set from the burn, so this speed is a prediction."""
    before, height = np.array(flight15.scenario.reference.altitude).T
    falling = height >= 1050
    real = -np.polyfit(-before[falling], height[falling], 1)[0]
    assert real == pytest.approx(98, abs=2)
    assert flight15.results["fall_speed_m_s"] == pytest.approx(real, rel=0.03)


@pytest.mark.example
def test_engines_go_out_when_the_real_ones_did(flight15):
    """Seconds before the last went out. The first two follow from times that were set."""
    r = flight15.results
    end = r["shut_down_starts_s"]
    assert end - r["flip_starts_s"] == pytest.approx(18.56, abs=1)
    assert end - r["two_engines_starts_s"] == pytest.approx(7.60, abs=1)
    assert end - r["capture_starts_s"] == pytest.approx(1.28, abs=1)


@pytest.mark.example
@pytest.mark.parametrize("later_s, slower", [(2, 1), (-2, 1), (0, 1.1), (0, 0.9)])
def test_the_real_curve_tells_another_flight_apart(flight15, later_s, slower):
    """Its zero and delay are fitted, so it must still notice 2 s, or a tenth of the speed."""
    s = flight15.scenario
    readings = [(before * slower + later_s, height) for before, height in s.reference.altitude]
    other = s.model_copy(
        update=dict(reference=s.reference.model_copy(update=dict(altitude=readings)))
    )
    stopped = flight15.results["shut_down_starts_s"]
    off, _, _ = tc.against_reference(other, flight15.telemetry, stopped)
    assert np.sqrt(np.mean(off**2)) > s.gates.altitude_rms_m


@pytest.mark.example
def test_a_shorter_burn_is_caught_and_seen():
    """A lighter ship lit 117 m lower ends on the arms too, over 1 s sooner than the real one."""
    d = yaml.safe_load((ROOT / "scenarios" / "starship_flight15.yaml").read_text())
    d["ship"]["dry_mass_kg"], d["truth"]["settle_s"] = 130000, 2
    d["flight"]["flip"]["ignition_height_m"] = 800
    d["flight"]["phases"][0]["duration_s"] = 3.5
    record = solve(d)
    assert record.results["contact_time_s"] > 0
    assert not check(record, "real flight: time").passed


# Lift, drag and pitching moment of a ship like this one, read off Fig. 2 of Chen et al.,
# arXiv 2508.06520 (2025): a RANS solution, forward flaps spread, aft ones folded by 80 degrees. By
# cross-section, and for the moment also by 50 m, about 30 m from the nose. From 0 to 180 degrees.
CFD_DRAG = [0.28, 0.42, 0.92, 1.66, 2.9, 4.23, 5.3, 5.66, 5.2, 4.6, 4.55, 5.6, 3.76, 3.66, 2.3,
            1.67, 1.48, 1.02, 0.84]  # fmt: skip
CFD_LIFT = [0, 0.92, 2.05, 2.92, 3.9, 4.3, 3.9, 2.7, 1.25, 0.05, -1, -2.12, -1.35, -2.5, -1.35,
            -1.1, -1.4, -0.62, -0.13]  # fmt: skip


def coefficients(degrees):
    a = math.radians(degrees)
    v = 50 * np.array([math.sin(a), 0, math.cos(a)])
    folds = np.radians([0, 0, 80, 80])
    push = SURFACES.load(1.0, v, np.zeros(3), folds)[0] / (0.5 * 2500 * math.pi * 4.5**2)
    along = v / 50
    # Lift is reckoned towards the leeward side.
    up = np.array([-math.cos(a), 0, math.sin(a)])
    return -push @ along, push @ up


@pytest.mark.example
def test_the_air_near_broadside_is_what_a_flow_solver_gives():
    """Nothing here is fitted. Within 12% where the ship falls."""
    for degrees in (80, 90, 100):
        drag, _ = coefficients(degrees)
        assert drag == pytest.approx(CFD_DRAG[degrees // 10], rel=0.12), degrees


@pytest.mark.example
def test_the_air_in_mid_flip_is_too_weak():
    """What the method misses, written down: from 30 to 70 degrees it gives as little as half the
    solver's lift and drag. If this fails because the model got better, change docs/starship.md."""
    for degrees in range(30, 71, 10):
        ours, theirs = coefficients(degrees), (CFD_DRAG[degrees // 10], CFD_LIFT[degrees // 10])
        for one, other in zip(ours, theirs, strict=True):
            assert 0.45 < one / other < 0.95, degrees


@pytest.mark.example
def test_the_landing_does_not_hang_on_the_air_in_mid_flip(monkeypatch):
    """Double the part of the air's push that acts only at a slant, tell the flight software
    nothing, and the ship is still caught."""
    inner = Surfaces.for_basilisk

    def slanted(self, air):
        flow, slices, plates = inner(self, air)
        return flow, [[z, drag, 2 * growth] for z, drag, growth in slices], plates

    monkeypatch.setattr(Surfaces, "for_basilisk", slanted)
    record = solve(yaml.safe_load((ROOT / "scenarios" / "starship_flight15.yaml").read_text()))
    assert record.outcome == "caught"
    assert all(c.passed for c in record.checks if c.name.startswith(("contact", "rest", "arms")))
