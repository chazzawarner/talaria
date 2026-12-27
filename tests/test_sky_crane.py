"""The sky crane: its engines, its flight software, its bridles and its landing, on a short and
uneven flight. The real landing that `perseverance` copies is compared at the end, each night."""

import math
from types import SimpleNamespace

import numpy as np
import pytest
import yaml
from conftest import ROOT, document, fly_once
from pydantic import ValidationError
from scipy.spatial.transform import Rotation
from talaria_basilisk import Scene
from talaria_contracts import MARS_LOCAL_ENU, STANDARD_GRAVITY_M_S2, RigidNavigation
from talaria_lab import crane_flight as cf
from talaria_lab.flip_flight import Plan, Point
from talaria_lab.problems import pose, solve
from talaria_lab.problems import sky_crane as sc

G = 3.715


def case(**changes):
    return document("sky_crane", **changes)


@pytest.fixture(autouse=True)
def _once(request, monkeypatch):
    fly_once(request, monkeypatch, sc._Landing)


@pytest.fixture(scope="module")
def landed():
    return solve(case())


@pytest.fixture(scope="module")
def log(landed):
    return {k: np.array(v) for k, v in landed.telemetry.items()}


def check(record, name):
    return next(c for c in record.checks if c.name.startswith(name))


def turned(log, craft=""):
    return Rotation.from_quat(log[f"{craft}quaternion"], scalar_first=True)


SCENARIO = pose(case())[1]
FLIGHT, STAGE, ROVER = SCENARIO.flight, SCENARIO.stage, SCENARIO.rover
ENGINES = STAGE.engines
FOUR = [0, 2, 4, 6]


def phase(log, name):
    return np.flatnonzero(log["phase"] == cf.NAMES.index(name))


def given(each):
    """Lift and torque of these thrusts, added up engine by engine."""
    push, turn = np.zeros(3), np.zeros(3)
    for e, thrust in zip(ENGINES.layout, each, strict=True):
        force = -np.array(e.exhaust) / math.dist(e.exhaust, (0, 0, 0)) * thrust
        push += force
        turn += np.cross(e.position_m, force)
    return push, turn


# The engines


@pytest.mark.parametrize("used", [ENGINES.all, ENGINES.lowering])
def test_engines_give_the_lift_and_the_torque_asked_for(used):
    centre = np.array([0.03, -0.05, -0.6])
    share = cf.Share(ENGINES, used, centre)
    rng = np.random.default_rng(2)
    for _ in range(20):
        lift, torque = len(used) * rng.uniform(1300, 1700), rng.uniform(-300, 300, 3)
        each = share(lift, torque)
        push, turn = given(np.where(np.isin(range(8), used), each, 0.0))
        np.testing.assert_allclose(turn - np.cross(centre, push), torque, atol=1e-6)
        assert push[2] == pytest.approx(lift)
        assert all(each[k] == ENGINES.idle_n for k in range(8) if k not in used)


def test_engines_keep_within_their_reach_and_give_up_lift_before_torque():
    share = cf.Share(ENGINES, ENGINES.lowering, np.zeros(3))
    torque = np.array([400.0, -300.0, 100.0])
    for lift in (0.0, 5e4):
        each = share(lift, torque)
        assert each[FOUR].min() >= ENGINES.least_n and each[FOUR].max() <= ENGINES.most_n
        _, turn = given(np.where(np.isin(range(8), FOUR), each, 0.0))
        np.testing.assert_allclose(turn, torque, atol=0.01)


def test_an_engine_throttled_down_burns_more_for_what_it_gives():
    # 1350 N lies half way between two entries: 220.5 s and 222.3 s.
    thrust = np.array([1350.0, 30, 0, 0, 0, 0, 0, 0])
    by_hand = 1350 / (221.4 * STANDARD_GRAVITY_M_S2) + 30 / (150 * STANDARD_GRAVITY_M_S2)
    assert ENGINES.flow_kg_s(thrust) == pytest.approx(by_hand)


def test_thrust_follows_its_order_at_a_limited_rate_and_stops_at_once():
    t = sc.Throttles(ENGINES, extra_n=50.0)
    told = np.array([1000.0, 30, 1000, 30, 1000, 30, 0, 30])
    t.follow(told, 0.01)
    np.testing.assert_allclose(t.thrust_n, [170, 30, 170, 30, 170, 30, 0, 30])
    t.follow(told, 1.0)  # the extra comes from engines in use only
    np.testing.assert_allclose(t.thrust_n, [1050, 30, 1050, 30, 1050, 30, 0, 30])
    t.follow(np.zeros(8), 1e-6)
    assert not t.thrust_n.any()


@pytest.mark.parametrize(
    "change",
    [
        {"idle_n": 400},
        {"impulse": [[300, 205], [150, 190]]},
        {"layout": [e.model_dump() | {"exhaust": (0, 0, -1)} for e in ENGINES.layout]},
    ],
)
def test_engines_that_could_not_work_are_refused(change):
    with pytest.raises(ValidationError):
        cf.Engines.model_validate(ENGINES.model_dump() | change)


# The flight software


def known(**changes):
    mass, middle, inertia = sc.joined(sc.stowed_parts(ROVER))
    told = dict(
        engines=ENGINES, inertia_kg_m2=np.diag(STAGE.inertia_kg_m2), inertia_mass_kg=STAGE.mass_kg,
        rover_mass_kg=mass, rover_inertia_kg_m2=inertia,
        rover_at_m=middle - STAGE.height_m * cf.UP, gravity_m_s2=G,
    )  # fmt: skip
    return cf.Known(**told | changes)


def seen(time_s=0.0, at=(0, 0, 8), v=(0, 0, -0.75), q=None, w=(0, 0, 0), mass=1000.0):
    q = facing_ahead() if q is None else q
    return RigidNavigation(
        round(time_s * 1e9), np.array(at, float), np.array(v, float), q, np.array(w, float), mass,
        MARS_LOCAL_ENU,
    )  # fmt: skip


def facing_ahead():
    return Rotation.from_euler("Z", 90 - FLIGHT.heading_deg, degrees=True).as_quat(
        scalar_first=True
    )


def rates(attitude, t, h=1e-4):
    """Turn rate from the attitudes a moment either side, in the craft's axes."""
    a, b = (Rotation.from_quat(attitude(x), scalar_first=True) for x in (t - h, t + h))
    return (a.inv() * b).as_rotvec() / (2 * h)


def test_a_turn_starts_and_ends_at_rest_and_its_rates_are_those_of_its_attitude():
    one = Rotation.from_rotvec([0.2, -0.1, 0.4]).as_quat(scalar_first=True)
    other = Rotation.from_rotvec([-0.5, 0.6, 0.1]).as_quat(scalar_first=True)
    turn = cf.Turn(5.0, 1.6, one, other)
    for t, q in ((5.0, one), (6.6, other), (9.0, other)):
        assert abs(turn.at(t)[0] @ q) == pytest.approx(1)
        np.testing.assert_allclose(turn.at(t)[1:], 0, atol=1e-12)
    for t in (5.3, 5.8, 6.4):
        _, rate, gathers = turn.at(t)
        np.testing.assert_allclose(rate, rates(lambda x: turn.at(x)[0], t), atol=1e-6)
        slope = (turn.at(t + 1e-5)[1] - turn.at(t - 1e-5)[1]) / 2e-5
        np.testing.assert_allclose(gathers, slope, atol=1e-6)


def test_the_planned_turn_rate_is_how_fast_the_planned_attitude_turns():
    computer = cf.Computer(FLIGHT, known())
    zero = np.zeros(3)
    start = Point(np.array([-90.0, 60, 400]), np.array([9.0, -4, -50]), np.array([0.5, 1, 0]), zero)
    plan = Plan(0.0, 9.0, start, Point(100 * cf.UP, -20 * cf.UP, zero, zero))

    def attitude(t):
        return computer._facing(plan.at(t).acceleration_m_s2 + G * cf.UP)

    for t in (1.0, 4.0, 7.5):
        rate = computer._turning(plan.at(t), attitude(t))
        assert np.linalg.norm(rate) > 0.02
        np.testing.assert_allclose(rate, rates(attitude, t), atol=1e-6)


def test_the_front_faces_the_heading_however_far_it_leans():
    computer = cf.Computer(FLIGHT, known())
    for up in ([0, 0, 1.0], [0.4, -0.7, 1.0], [-0.6, 0.1, 0.8]):
        axes = Rotation.from_quat(computer._facing(np.array(up)), scalar_first=True).as_matrix()
        np.testing.assert_allclose(axes[:, 2], np.array(up) / np.linalg.norm(up), atol=1e-12)
        h = math.radians(200)
        ahead = np.array([math.sin(h), math.cos(h), 0])
        assert axes[:, 0] @ ahead > 0
        assert axes[:, 1] @ ahead == pytest.approx(0, abs=1e-12)


def watching(phase_name="ready", **changes):
    watch = FLIGHT.watch.model_copy(update=changes)
    computer = cf.Computer(FLIGHT.model_copy(update={"watch": watch}), known())
    computer.phase, computer.starts = phase_name, {phase_name: 0.0}
    return computer


@pytest.mark.parametrize(
    "kilograms, down",
    [
        ([700] * 64, True),
        ([1299] * 64, True),
        ([1301] * 64, False),  # settled, but still carrying
        ([700] * 63, False),  # light, but not for long enough
        ([2600] * 16 + [500] * 48, False),  # light on average, but not settled: 909 kg about
        ([2300] * 16 + [500] * 48, True),  # 779 kg about the mean
        ([1900] * 30 + [700] * 64, True),  # what was before the window does not count
    ],
)
def test_the_ground_is_felt_when_thrust_is_low_and_has_settled(kilograms, down):
    computer = watching()
    for kg in kilograms:
        lift = kg * G
        each = np.zeros(8)
        each[FOUR] = lift / sum(ENGINES.pushes[k, 2] for k in FOUR)
        computer._told(each, seen())
    assert computer._down == down
    computer._advance(1.0, seen(1.0))
    assert computer.phase == ("stop" if down else "ready")


def test_the_watch_starts_when_it_is_told_to():
    for starts, before in (("ready", "deploy"), ("deploy", "throttle_down")):
        computer = watching(before, starts=starts)
        computer._told(np.full(8, 100.0), seen())
        assert not computer._seen
        computer.phase = starts
        computer._told(np.full(8, 100.0), seen())
        assert len(computer._seen) == 1


def test_a_phase_ends_at_the_period_nearest_its_time():
    period = FLIGHT.period_us / 1e6
    for periods, ends in ((10.4, 10), (10.6, 11)):
        flight = FLIGHT.model_copy(update={"free_fall_s": periods * period})
        computer = cf.Computer(flight, known())
        k = 0
        while computer.phase == cf.FREE_FALL:
            computer._advance(k * period, seen(k * period))
            k += 1
        assert k - 1 == ends


def in_phase(name, nav, **changes):
    """A computer that has just entered this phase, seeing this."""
    computer = cf.Computer(FLIGHT, known(**changes))
    computer._enter(name, nav.time_ns / 1e9, nav)
    return computer


def test_askew_it_turns_what_it_carries_back_at_the_rate_of_its_gain():
    """Torque about the middle of stage and rover together, on the inertia of both: by hand."""
    off = np.array([0.02, -0.03, 0.04])  # small, about each axis
    level = Rotation.from_quat(facing_ahead(), scalar_first=True)
    q = (level * Rotation.from_rotvec(-off)).as_quat(scalar_first=True)
    kg, rover = 1000.0, 1025.0
    nav = seen(at=(0, 0, 20), v=(0, 0, -0.75), q=q, mass=kg)
    each = np.array(in_phase("throttle_down", nav).command(nav).thrust_n)
    each[[1, 3, 5, 7]] = 0
    push, turn = given(each)
    drop = known().rover_at_m
    turn = turn - np.cross(drop * rover / (kg + rover), push)
    # Each body's own inertia, and the two as points either side of the middle.
    x, y, z = drop
    apart = np.array([[y * y + z * z, -x * y, -x * z], [-x * y, x * x + z * z, -y * z],
                      [-x * z, -y * z, x * x + y * y]])  # fmt: skip
    whole = np.diag(STAGE.inertia_kg_m2) * kg / STAGE.mass_kg + known().rover_inertia_kg_m2
    whole = whole + kg * rover / (kg + rover) * apart
    np.testing.assert_allclose(turn, whole @ off * FLIGHT.alone.attitude**2, rtol=0.03, atol=3)


@pytest.mark.parametrize(
    "name, carries, sinks",
    [("deploy", 1025, 0.75), ("ready", 1025, 0.75), ("stop", 0, 0), ("hover", 0, 0)],
)
def test_it_lifts_the_rover_until_it_is_down(name, carries, sinks):
    nav = seen(v=(0, 0, -sinks))
    before = "stop" if name == "hover" else "throttle_down"
    computer = in_phase(before, nav)
    if name in ("ready", "deploy", "stop"):
        computer._enter(name, 0.0, nav)
    computer.phase = name
    computer.starts[name] = 0.0
    idle = 4 * ENGINES.idle_n * ENGINES.pushes[1, 2] / G  # what the other four give
    holds = computer.command(nav).effective_mass_kg
    assert holds == pytest.approx(nav.mass_kg + carries + idle)


def test_flying_away_it_gives_the_thrust_it_was_told_to():
    nav = seen(v=(0, 0, 0))
    each = np.array(in_phase("burn", nav).command(nav).thrust_n)
    # Leaning has only begun, so torque is nothing and the four are even.
    np.testing.assert_allclose(each[FOUR], FLIGHT.fly_away.thrust_n, rtol=1e-3)


def test_it_never_asks_to_lean_further_than_it_may():
    nav = seen(at=(300, -200, 20), v=(20, 0, -10))
    computer = in_phase("constant_velocity", nav)
    computer.command(seen(0.5, at=(600, -900, 20), v=(20, 0, -10)))
    up = Rotation.from_quat(computer.aim.quaternion, scalar_first=True).apply([0, 0, 1])
    assert math.degrees(math.acos(up[2])) == pytest.approx(FLIGHT.max_lean_deg)


def test_it_sees_only_navigation(monkeypatch):
    kinds = []
    inner = cf.Computer.command

    def spy(self, *args):
        kinds.append(tuple(type(a) for a in args))
        return inner(self, *args)

    monkeypatch.setattr(cf.Computer, "command", spy)
    solve(case(truth={"give_up_s": 1.0}))
    assert set(kinds) == {(RigidNavigation,)}


# The whole flight


def test_it_lands_and_passes_every_check(landed):
    assert landed.outcome == "landed"
    assert landed.passed, [c for c in landed.checks if not c.passed]


def test_every_phase_is_flown_in_turn_and_for_its_time(landed, log):
    assert (np.diff(log["phase"]) >= 0).all()
    assert set(log["phase"].astype(int)) == set(range(len(cf.NAMES)))
    r, fly = landed.results, FLIGHT.fly_away
    starts = [r[f"{name}_starts_s"] for name in cf.NAMES]
    lasts = dict(zip(cf.NAMES, np.diff(starts), strict=False))
    for name, span in dict(
        free_fall=0.25, warm_up=0.125, turn=0.75, approach=6, throttle_down=1, deploy=4,
        stop=fly.stop_s, hover=fly.hover_s, burn=fly.burn_s,
    ).items():  # fmt: skip
        assert lasts[name] == pytest.approx(span, abs=1e-9), name
    slowing = log["position_m"][phase(log, "constant_deceleration")[0], 2]
    assert slowing == pytest.approx(11 + (10**2 - 0.75**2) / (2 * 5.42), abs=0.7)  # within a row


def test_the_motion_recorded_hangs_together(log):
    """Places, speeds, attitudes and turn rates of both craft, each against the slope of the other,
    away from the moments when something lets go or lands."""
    t = log["time_s"]
    quiet = (t < 11) | ((t > 15.5) & (t < 17)) | (t > 19.5)
    # While thrust climbs to what a new phase asks for, speed does not change evenly.
    new = np.convolve(np.diff(log["phase"]) != 0, [1, 1, 1, 1])[: len(t) - 1] > 0
    quiet = quiet[1:] & quiet[:-1] & ~new
    dt = np.diff(t)[quiet, None]
    for craft in ("", "rover_"):
        v, w = log[f"{craft}velocity_m_s"], log[f"{craft}omega_rad_s"]
        moved = np.diff(log[f"{craft}position_m"], axis=0)[quiet]
        np.testing.assert_allclose(moved, ((v[1:] + v[:-1]) / 2)[quiet] * dt, atol=1e-3)
        q = turned(log, craft)
        by = (q[:-1].inv() * q[1:]).as_rotvec()[quiet]
        np.testing.assert_allclose(by, ((w[1:] + w[:-1]) / 2)[quiet] * dt, atol=1.5e-3)


def test_the_rover_stays_where_it_is_latched_until_it_is_let_go(log):
    joined = log["time_s"] < 11
    apart = turned(log).inv().apply(log["rover_position_m"] - log["position_m"])[joined]
    np.testing.assert_allclose(apart, [[0, 0, 0.85 - 1.9]] * joined.sum(), atol=5e-3)
    np.testing.assert_allclose(log["leg_deg"][joined], 0, atol=0.5)
    assert not log["bridles_cut"][joined].any() and not log["wheels_down"][joined].any()


def test_angles_follow_from_the_attitudes(log):
    for name, craft in (("lean_deg", ""), ("rover_tilt_deg", "rover_")):
        up = turned(log, craft).apply([0, 0, 1])[:, 2]
        np.testing.assert_allclose(log[name], np.degrees(np.arccos(up)), atol=1e-4)
    # At the end of its burn the stage is told to lean 40 degrees towards 320, front towards 200.
    k = phase(log, "burn")[-1]
    b, h, lean = (math.radians(x) for x in (320, 200, 40))
    z = [math.sin(lean) * math.sin(b), math.sin(lean) * math.cos(b), math.cos(lean)]
    y = np.cross(z, [math.sin(h), math.cos(h), 0])
    y /= np.linalg.norm(y)
    told = Rotation.from_matrix(np.array([np.cross(y, z), y, z]).T)
    off = (told.inv() * turned(log)[k]).magnitude()
    assert log["attitude_error_deg"][k] == pytest.approx(math.degrees(off), abs=1e-3)
    early = phase(log, "burn")[1]
    assert 0 < log["attitude_error_deg"][early] < 10
    assert not log["attitude_error_deg"][phase(log, "coast")].any()


def test_thrust_follows_from_the_orders_and_propellant_from_the_thrust(log):
    settled = phase(log, "ready")[25]  # orders have stopped drifting after the lowering
    order, thrust = log["order_n"][settled], log["thrust_n"][settled]
    np.testing.assert_allclose(thrust[FOUR], order[FOUR] + 95, atol=1)
    assert (np.delete(thrust, FOUR) == 30).all() and (np.delete(order, FOUR) == 30).all()
    assert not log["thrust_n"][phase(log, "free_fall")].any()
    assert not log["thrust_n"][phase(log, "coast")[2:]].any()
    flow = np.array([ENGINES.flow_kg_s(f) for f in log["thrust_n"]])
    t = log["time_s"]
    spent = -np.diff(log["mass_kg"])
    np.testing.assert_allclose(spent.sum(), np.trapezoid(flow, t), rtol=0.01)
    k = phase(log, "ready")[5:20]
    np.testing.assert_allclose(spent[k], flow[k] * np.diff(t)[k], rtol=0.01)


def test_the_mass_held_up_is_the_lift_ordered_over_gravity(log):
    for name in ("approach", "ready", "burn"):
        for k in phase(log, name)[[2, -1]]:
            lift = turned(log)[k].apply(given(log["order_n"][k])[0])[2]
            assert log["effective_mass_kg"][k] == pytest.approx(lift / G, rel=1e-6)
    hung = log["effective_mass_kg"][phase(log, "ready")[10]]
    mass = log["mass_kg"][phase(log, "ready")[10]] + 1025
    # 95 N more than each of four engines was told to give.
    lift = 4 * 95 * ENGINES.pushes[0, 2] / G
    assert hung == pytest.approx(mass - lift, abs=15)


def test_while_it_hangs_each_bridle_carries_what_keeps_the_rover_still(log):
    """Three pulls, from three equations: what holds a rover up, and does not turn it."""
    t = log["time_s"]
    late = (t > 16) & (t < 17.3)
    rover, body = turned(log, "rover_"), np.array([0, 0, 0.85])
    mean = log["bridle_pull_n"][late].mean(axis=0)
    solved = []
    for k in np.flatnonzero(late):
        eyes = log["rover_position_m"][k] + rover[k].apply(np.array(ROVER.eyes_m) - body)
        ways = log["position_m"][k] - eyes
        ways /= np.linalg.norm(ways, axis=1)[:, None]
        middle = log["rover_position_m"][k] + rover[k].apply(hanging_middle() - body)
        turns = np.cross(eyes - middle, ways)
        rows = np.vstack([ways.T, turns.T])
        solved.append(np.linalg.lstsq(rows, [0, 0, 1025 * G, 0, 0, 0], rcond=None)[0])
        # And it hangs straight below.
        off = log["position_m"][k] - middle
        swing = math.degrees(math.atan2(math.hypot(*off[:2]), off[2]))
        assert log["swing_deg"][k] == pytest.approx(swing, abs=0.02)
    np.testing.assert_allclose(mean, np.mean(solved, axis=0), rtol=0.02)
    assert np.ptp(mean) > 50  # so that swapping two would show


def hanging_middle():
    """The rover's centre of mass with its legs down, from a list of its parts."""
    g = ROVER.legs
    r, x = g.wheel_radius_m, g.wheels_ahead_m
    pivot, bogie = np.array(g.pivot_m), np.array(g.bogie_m)
    wheels = [np.array([a, r]) for a in x]
    parts = [
        (g.rocker_kg, pivot),
        (g.front_kg, (pivot + wheels[0]) / 2),
        (g.rear_kg, (pivot + bogie) / 2),
        (g.bogie_kg, (wheels[1] + wheels[2]) / 2), *((g.wheel_kg, w) for w in wheels),
    ]  # fmt: skip
    legs = 2 * sum(m * at for m, at in parts)
    whole = (legs + 825 * np.array([0, 0.85])) / 1025
    return np.array([whole[0], 0, whole[1]])


def test_bridles_are_paid_out_as_asked_and_are_slack_once_down(log):
    t = log["time_s"]
    up, down = 1.9, 1.9 + 3.5
    eyes = np.array(ROVER.eyes_m)
    for k in range(3):
        across = math.hypot(*eyes[k, :2])
        ends = math.hypot(across, up - 1.1), math.hypot(across, down - 1.1)
        assert log["bridle_out_m"][0, k] == pytest.approx(ends[0])
        assert log["bridle_out_m"][-1, k] == pytest.approx(ends[1])
        # Half way: 0.3 s gathering speed and 0.5 s losing it, of 3.5 s.
        out = np.interp(11.03125 + 1.5, t, log["bridle_out_m"][:, k])
        rate = (ends[1] - ends[0]) / (3.5 - 0.4)
        assert out == pytest.approx(ends[0] + rate * (1.5 - 0.15), abs=2e-3)
    cut = log["bridles_cut"] > 0
    assert cut.any() and not log["bridle_pull_n"][cut].any()
    assert (log["swing_deg"][cut] == 0).all()


def clearances(log, k):
    """Each wheel's height over the slope, from the joints' angles and the rover's attitude."""
    at = dict(zip(sc.JOINTS, log["leg_deg"][k], strict=True))
    g, up = ROVER.legs, SCENARIO.ground.up
    pivot, bogie = np.array(g.pivot_m), np.array(g.bogie_m)
    front, middle, rear = (np.array([x, g.wheel_radius_m]) for x in g.wheels_ahead_m)
    rover, body = turned(log, "rover_")[k], log["rover_position_m"][k]
    lean = abs(rover.apply([0, 1, 0]) @ up)
    rim = math.sqrt(1 - lean**2) * g.wheel_radius_m + lean * g.wheel_width_m / 2

    def turn(deg, v):  # nose down is positive
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        return np.array([c * v[0] + s * v[1], c * v[1] - s * v[0]])

    out = {}
    for side, sign in (("left", 1), ("right", -1)):
        rocker = at[f"rocker_{side}"]
        behind = rocker + at[f"rear_{side}"] + 35
        hinge = pivot + turn(behind, bogie - pivot)
        level = behind + at[f"bogie_{side}"] - 35
        for name, (x, z) in {
            "front": pivot + turn(rocker + at[f"front_{side}"] - 35, front - pivot),
            "middle": hinge + turn(level, middle - bogie),
            "rear": hinge + turn(level, rear - bogie),
        }.items():
            wheel = body + rover.apply([x, sign * g.wheels_out_m, z - ROVER.body_height_m])
            out[f"wheel_{name}_{side}"] = wheel @ up - rim
    return out


def test_its_legs_come_down_and_stand_on_the_slope(log):
    assert log["wheels_down"][-1].all()
    assert max(map(abs, clearances(log, -1).values())) < 3e-3
    at = dict(zip(sc.JOINTS, log["leg_deg"][-1], strict=True))
    np.testing.assert_allclose([at["front_left"], at["front_right"]], 35, atol=1.5)


def test_the_wheels_said_to_be_down_are_the_ones_that_touch(log):
    """It lands one wheel at a time, so that a wheel or a joint under another's name shows."""
    some = np.flatnonzero((log["wheels_down"].sum(axis=1) % 6 > 0) & (log["time_s"] < 18))
    assert len(some) > 10
    for k in some:
        gaps = clearances(log, k)
        for name, down in zip(sc.WHEELS, log["wheels_down"][k], strict=True):
            if down:
                # At 0.7 m/s it sinks in by up to 14 mm before a contact of 20 ms stops it.
                assert -0.015 < gaps[name] < 3e-3, (k, name)
    first = log["wheels_down"][some[0]].astype(bool)
    assert min(gaps_of(log, some[0], ~first)) > 0.02


def gaps_of(log, k, which):
    return [clearances(log, k)[n] for n, w in zip(sc.WHEELS, which, strict=True) if w]


def test_what_it_reports_can_be_read_off_the_record(landed, log):
    r, t = landed.results, log["time_s"]
    k = np.searchsorted(t, r["touch_time_s"]) - 1  # near the ground there is a row each period
    v = log["rover_velocity_m_s"][k]
    assert log["wheels_down"][k + 1].any() and not log["wheels_down"][: k + 1].any()
    assert r["touch_sink_m_s"] == pytest.approx(-v[2], abs=0.02)
    assert r["touch_drift_m_s"] == pytest.approx(math.hypot(v[0], v[1]), abs=0.01)
    assert r["touch_tilt_deg"] == pytest.approx(log["rover_tilt_deg"][k], abs=0.1)
    assert r["touch_stage_height_m"] == pytest.approx(log["position_m"][k, 2], abs=0.02)
    assert r["sensed_after_s"] == pytest.approx(t[phase(log, "stop")[0]] - r["touch_time_s"])
    assert r["cut_s"] == pytest.approx(r["hover_starts_s"])
    cut = phase(log, "hover")[0]
    moved = np.linalg.norm(log["rover_position_m"][-1] - log["rover_position_m"][cut])
    assert r["rover_dragged_m"] == pytest.approx(moved, abs=1e-6)
    assert r["left_in_bridles_n"] == pytest.approx(log["bridle_pull_n"][cut - 1].sum(), abs=20)
    flew = log["position_m"][-1] - log["rover_position_m"][-1]
    assert r["flew_m"] == pytest.approx(math.hypot(*flew[:2]))
    steady = np.isin(log["phase"], range(cf.NAMES.index("constant_deceleration"), 9))
    box = np.ptp(log["position_m"][steady][:, :2], axis=0).max()
    assert r["box_m"] == pytest.approx(box, abs=0.01)  # it sways 0.1 m/s, a row is 0.06 s
    hangs = phase(log, "ready")
    hangs = hangs[t[hangs] < r["touch_time_s"]]
    assert r["worst_swing_deg"] == pytest.approx(log["swing_deg"][hangs].max(), abs=0.1)
    assert r["propellant_left_kg"] == pytest.approx(log["mass_kg"][-1] - 688.2)
    for one, two in zip(cf.NAMES, cf.NAMES[1:], strict=False):
        starts = [np.interp(r[f"{n}_starts_s"], t, log["mass_kg"]) for n in (one, two)]
        assert r[f"{one}_used_kg"] == pytest.approx(starts[0] - starts[1])
    peak = log["bridle_pull_n"].sum(axis=1).max()
    assert 0.9 * peak < r["peak_bridle_load_n"] < 1.25 * peak


def test_let_go_the_stage_flies_as_a_thrown_stone(landed, log):
    coast = phase(log, "coast")[1:]
    t = log["time_s"][coast] - log["time_s"][coast[0]]
    at, v = log["position_m"][coast[0]], log["velocity_m_s"][coast[0]]
    fell = at + v * t[:, None] - 0.5 * G * np.array([0, 0, 1]) * t[:, None] ** 2
    np.testing.assert_allclose(log["position_m"][coast], fell, atol=1e-3)
    # It ends when its middle is half its height over the ground there: 3 m, and 0.95.
    sinks = -v[2] + G * t[-1]
    assert 0 < 3.95 - log["position_m"][-1, 2] < sinks / 64


def test_how_it_touches_is_read_from_the_rover_just_before():
    run = SimpleNamespace(legs_down=[True] * 4, _tilt_deg=lambda x: sc._Landing._tilt_deg(None, x))
    tilted = [Rotation.from_euler("x", a, degrees=True).as_quat(scalar_first=True) for a in (9, 5)]
    stage = seen(at=(1, 2, 8), v=(9, 9, 9), q=tilted[0])
    rover = seen(at=(1, 2, 0.9), v=(0.3, -0.4, -0.7), q=tilted[1])
    sc._Landing._touched(run, stage, rover, 12.5)
    told = dict(time_s=12.5, sink_m_s=0.7, drift_m_s=0.5, tilt_deg=5, stage_height_m=8)
    assert run.touch == pytest.approx(told)
    assert run.legs_at_touch
    run.legs_down[2] = False
    sc._Landing._touched(run, stage, rover, 12.5)
    assert not run.legs_at_touch


def test_the_box_is_as_wide_as_the_stage_strays_each_way_while_it_slows_and_lowers():
    run = SimpleNamespace(
        box_m=np.array([[np.inf] * 2, [-np.inf] * 2]), touch=None, worst_swing_deg=0.0,
        computer=SimpleNamespace(phase=""), swing_deg=lambda: 0.0,
    )  # fmt: skip
    places = {
        "constant_velocity": (50, 50), "constant_deceleration": (0.1, -0.4),
        "throttle_down": (-0.2, 0.1), "deploy": (0.0, 0.3), "ready": (0.05, 0.6), "stop": (70, 70),
    }  # fmt: skip
    for name, (east, north) in places.items():
        run.computer.phase, run.stage = name, seen(at=(east, north, 9))
        sc._Landing._watch(run)
    np.testing.assert_allclose(run.box_m, [[-0.2, -0.4], [0.1, 0.6]])


# What goes wrong


def test_a_watch_too_eager_takes_letting_go_for_touching_down():
    flight = case()["flight"]
    watch = flight["watch"] | {"starts": "deploy", "window_s": 0.25, "mean_kg": 1650}
    record = solve(case(flight={"watch": watch}))
    assert record.outcome == "dropped_the_rover" and not record.passed
    assert check(record, "let go: wheels off the ground").value == 6
    k = phase({k: np.array(v) for k, v in record.telemetry.items()}, "hover")[0]
    held = sum(record.telemetry["bridle_pull_n"][k - 1])
    assert check(record, "let go: load left").value == pytest.approx(held, rel=0.1) and held > 1000
    assert not check(record, "touch: sink rate").passed
    assert record.results["cut_s"] < record.results["touch_time_s"]


def test_a_rover_on_too_steep_a_slope_does_not_stand():
    """It tips right over. It rocks as it is let go, on a wheel or two or none, which differs
    between computers, and with none it counts as dropped. So the outcome is tested below."""
    record = solve(case(ground={"slope_deg": 36, "friction": 0.4}, gates={"tilt_deg": 20}))
    assert not record.passed and record.telemetry["rover_tilt_deg"][-1] > 60


def test_a_rover_that_leans_more_than_it_may_has_tipped_over():
    record = solve(case(ground={"slope_deg": 12, "friction": 1.0}, gates={"tilt_deg": 5}))
    assert check(record, "let go: wheels off the ground").value == 0
    assert record.outcome == "tipped_over" and not record.passed


def test_a_rover_slides_where_the_slope_is_steeper_than_friction_holds():
    record = solve(case(ground={"slope_deg": 20, "friction": 0.3}, gates={"box_m": 1.0}))
    assert record.outcome == "not_at_rest"
    for name in ("rover: moved after", "rover: speed at rest"):
        assert not check(record, name).passed
    end = record.telemetry["rover_velocity_m_s"][-1]
    assert check(record, "rover: speed at rest").value == pytest.approx(math.hypot(*end))


def test_a_stage_without_propellant_does_not_fly_on():
    record = solve(case(stage={"propellant_kg": 20.0}))
    assert record.outcome == "out_of_propellant" and not record.passed
    left = record.telemetry["mass_kg"][-1] - record.scenario.stage.dry_mass_kg
    assert left < 0.1  # so the last row is of the end, and not of up to a few periods before


def test_a_flight_cut_short_says_how_far_it_got(landed):
    before = solve(case(truth={"give_up_s": 0.28125}))
    assert before.outcome == "never_let_go"
    assert before.telemetry["time_s"][-1] == pytest.approx(0.28125, abs=0.016)
    after = solve(case(truth={"give_up_s": landed.results["cut_s"] + 0.5}))
    assert after.outcome == "still_flying" and not after.passed


SHORT = {"give_up_s": 13.0}  # until the rover hangs


def test_the_books_notice_a_rover_or_a_stage_that_moves_as_nothing_moved_it(monkeypatch):
    """Gravity is a part in a thousand more in the scene than in the sums."""
    true = Scene

    def heavier(*args, gravity_m_s2, **more):
        return true(*args, gravity_m_s2=tuple(1.001 * g for g in gravity_m_s2), **more)

    monkeypatch.setattr(sc, "Scene", heavier)
    record = solve(case())
    for name in ("bridles: pull against how", "books: speed of the stage alone"):
        assert not check(record, name).passed


@pytest.mark.parametrize(
    "name, fails",
    [
        ("push", "books: speed"),
        ("place", "books: spin"),
        ("burn", "books: propellant"),
        ("rope", "bridles: pull against our own"),
    ],
)
def test_the_books_notice_a_scene_that_does_something_else(monkeypatch, name, fails):
    """Each bug is in what the scene is told, not in the sums that judge it."""

    class Wrong:
        def __init__(self, *args, **more):
            self.true = Scene(*args, **more)

        def __getattr__(self, asked):
            return getattr(self.true, asked)

        def push(self, site, force, torque):
            force = np.array(force) * (1.001 if name == "push" else 1.0)
            torque = [0.0, 3.0, 0.0] if name == "place" else torque
            self.true.push(site, force.tolist(), torque)

        def burn(self, body, flow):
            self.true.burn(body, flow * (1.0001 if name == "burn" else 1.0))

        def rope(self, tendon, stiffness, damping, paid):
            return self.true.rope(
                tendon, stiffness * (1.01 if name == "rope" else 1), damping, paid
            )

    monkeypatch.setattr(sc, "Scene", Wrong)
    record = solve(case(truth=SHORT))
    assert not check(record, fails).passed


@pytest.mark.half_step
def test_the_half_step_flight_is_another_flight(landed):
    s = SCENARIO
    run = sc._Landing(s)
    other = sc._Landing(s, finer=2, repeat=run)
    assert other.touch is not None and other.time_s < run.time_s
    moved = np.linalg.norm(other.stage_at_touch_m - run.stage_at_touch_m)
    assert 0 < moved == pytest.approx(landed.results["half_step_moves_m"])
    late = abs(other.touch["time_s"] - run.touch["time_s"])
    assert 0 < late == pytest.approx(check(landed, "half step: first touch").value)


# Against the real one


def test_the_real_track_is_compared_moment_by_moment():
    log = {"time_s": [0, 1, 2], "position_m": [[0, 0, 10], [2, 0, 6], [2, 4, 6]]}
    track = [(0.5, 1, 0, 8), (1.5, 2, 5, 6), (2.0, 2, 4, 3)]
    np.testing.assert_allclose(sc.against_track(track, log), [0, 3, 3])


REAL = yaml.safe_load((ROOT / "scenarios" / "perseverance.yaml").read_text())["reference"]


@pytest.mark.parametrize(
    "wrong, fails",
    [
        ({}, None),
        ({"used": 320.0}, "real flight: propellant"),
        ({"used": 270.0}, "real flight: propellant"),
        ({"sensed": 0.4}, "real flight: time"),
        ({"flew": 590.0}, "real flight: how far"),
        ({"shift": 25.0}, "real flight: path"),
    ],
)
def test_each_comparison_with_the_real_flight_can_fail(landed, wrong, fails):
    real = sc.Reference.model_validate(REAL)
    said = dict(used=295.0, sensed=0.9, flew=650.0, shift=5.0) | wrong
    at = np.array(real.track)
    at[:, 1] += said.pop("shift")
    record = sc.Record(landed.problem, landed.scenario, "landed", True, [], {})
    record.telemetry = dict(time_s=at[:, 0].tolist(), position_m=at[:, 1:].tolist())
    sc._against_the_real_one(record, real, *(said[k] for k in ("used", "sensed", "flew")))
    bad = [c.name for c in record.checks if not c.passed]
    assert len(record.checks) == 4
    assert bad == [] if fails is None else len(bad) == 1 and bad[0].startswith(fails)


def test_the_propellant_compared_is_all_that_was_used_until_the_bridles_were_cut():
    real = REAL | {"track": [[0, 0, 0, 0], [1, 0, 0, 0], [2, 0, 0, 0]]}
    record = solve(case(reference=real))
    log = {k: np.array(v) for k, v in record.telemetry.items()}
    left = np.interp(record.results["cut_s"], log["time_s"], log["mass_kg"])
    assert record.results["powered_used_kg"] == pytest.approx(log["mass_kg"][0] - left)


@pytest.mark.parametrize(
    "section, change",
    [
        ("truth", {"steps": 3}),
        ("truth", {"throttle_steps": 3}),
        ("initial", {"position_m": [0, 0, 20]}),
        ("stage", {"height_m": 1.0}),
        ("flight", {"deploy_s": 3.0}),
        ("flight", {"lowering_sink_m_s": 10.0}),
        ("flight", {"lowering_from_m": 31.0}),
        ("rover", {"mass_kg": 150}),
    ],
)
def test_what_cannot_be_flown_is_refused(section, change):
    with pytest.raises(ValidationError):
        pose(case(**{section: change}))
