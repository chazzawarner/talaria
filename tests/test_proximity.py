"""Pulsed thrusters and close-range guidance, against other ways of working out the same thing."""

import numpy as np
import pytest
from conftest import document
from pydantic import ValidationError
from scipy.integrate import solve_ivp
from scipy.optimize import linprog
from scipy.spatial.transform import Rotation
from talaria_contracts import ICRF, NS_PER_S, RigidNavigation
from talaria_lab.control import lvlh
from talaria_lab.proximity import (
    AttitudeHold,
    Flight,
    Pilot,
    Straight,
    TargetHold,
    departure,
    tide,
)
from talaria_lab.thrusters import Allocator, Thrusters

CASE = document("orbital_docking")
THRUSTERS = Thrusters.model_validate(CASE["chaser"]["thrusters"])
MU, RADIUS = CASE["orbit"]["mu_m3_s2"], CASE["orbit"]["radius_m"]
RATE = (MU / RADIUS**3) ** 0.5


def test_a_thruster_pushes_against_its_exhaust_and_turns_by_its_arm():
    layout = [
        {"position_m": [0, 2, 0], "exhaust": [3, 0, 0]},
        *CASE["chaser"]["thrusters"]["layout"],
    ]
    jets = Thrusters.model_validate(CASE["chaser"]["thrusters"] | {"layout": layout})
    np.testing.assert_allclose(jets.wrenches[:, 0], [-400, 0, 0, 0, 0, 800])
    assert jets.flow_kg_s == pytest.approx(400 / (300 * 9.80665))


def test_firing_costs_no_more_than_a_linear_programme_says_it_must():
    pick, wrenches = np.random.default_rng(1), THRUSTERS.wrenches
    for _ in range(40):
        asked = pick.normal(size=6) * [200, 200, 200, 300, 300, 300]
        least = linprog(np.ones(12), A_eq=wrenches, b_eq=asked)
        times = Allocator(THRUSTERS).seconds(asked[:3], asked[3:])
        np.testing.assert_allclose(wrenches @ times, asked, atol=0.02)
        assert times.min() >= 0 and times.sum() == pytest.approx(least.fun, rel=2e-3)


def test_a_steady_need_smaller_than_a_pulse_is_met_on_average():
    allocator, need = Allocator(THRUSTERS), np.array([0.9, 0.4, -0.7])  # N s; the least pulse is 8
    ticks = np.array([allocator.ticks(need, np.zeros(3)) for _ in range(400)])
    assert ticks.max() == 1
    given = THRUSTERS.wrenches @ ticks.sum(axis=0) * THRUSTERS.tick_ms / 1000
    np.testing.assert_allclose(given[:3], 400 * need, atol=16)
    np.testing.assert_allclose(given[3:], 0, atol=30)


def test_asked_for_too_much_it_does_less_of_the_same():
    ticks = np.array(Allocator(THRUSTERS).ticks(np.array([9000.0, 3000, 0]), np.zeros(3)))
    assert ticks.max() == THRUSTERS.ticks
    given = THRUSTERS.wrenches @ ticks
    assert given[1] / given[0] == pytest.approx(1 / 3, abs=0.03)
    assert np.abs(given[3:]).max() < 0.05 * given[0]


def test_thrusters_that_cannot_go_every_way_are_refused():
    config = CASE["chaser"]["thrusters"]
    for layout in (config["layout"][:5], [t for k, t in enumerate(config["layout"]) if k % 3]):
        with pytest.raises(ValidationError, match="every way"):
            Thrusters.model_validate(config | {"layout": layout})
    with pytest.raises(ValidationError, match="whole number"):
        Thrusters.model_validate(config | {"tick_ms": 30})


def fall(start, duration_s):
    """Two bodies round a point mass, in the planet's axes, integrated by SciPy."""
    r, v = np.array([RADIUS, 0, 0]), np.array([0, RATE * RADIUS, 0])
    axes, turning = lvlh(r, v)
    here = axes.T @ start[:3]
    craft = np.concatenate([r + here, v + axes.T @ start[3:] + np.cross(turning, here)])

    def slope(_, y):
        out = []
        for k in (0, 6):
            at = y[k : k + 3]
            out += [y[k + 3 : k + 6], -MU * at / np.linalg.norm(at) ** 3]
        return np.concatenate(out)

    y = solve_ivp(slope, (0, duration_s), np.concatenate([r, v, craft]), rtol=1e-13, atol=1e-9).y
    r, v, at, moving = y[:, -1].reshape(4, 3)
    axes, turning = lvlh(r, v)
    return np.concatenate([axes @ (at - r), axes @ (moving - v - np.cross(turning, at - r))])


def test_a_transfer_arrives_when_two_bodies_are_really_flown():
    start, end = np.array([20.0, 5, 406]), np.array([244.0, 0, 2])
    leaves = departure(start, end, RATE, 1200)
    miss = np.linalg.norm(fall(np.concatenate([start, leaves]), 1200)[:3] - end)
    # The linear equations drop terms of size distance squared over radius: 2.4 cm, times a few.
    assert miss < 0.15


def test_the_tide_is_what_drifting_craft_feel():
    r, v = np.array([30.0, -20, 50]), np.array([0.1, 0.2, -0.3])
    dt = 1.0
    after = fall(np.concatenate([r, v]), dt)[3:]
    before = v
    np.testing.assert_allclose(
        (after - before) / dt, tide(r + v / 2, (before + after) / 2, RATE), atol=3e-9
    )


@pytest.mark.parametrize("stop", [True, False])
@pytest.mark.parametrize("length", [0.1, 30.0])  # too short to reach full speed, and not
def test_a_straight_line_adds_up(stop, length):
    line = Straight(length, 0.3, 0.01, stop)
    t = np.linspace(0, line.duration_s, 20001)
    s, v, _ = np.array([line.at(x) for x in t]).T
    assert s[0] == 0 and s[-1] == pytest.approx(length, abs=1e-9)
    assert v[0] == 0 and v[-1] == pytest.approx(0 if stop else v.max(), abs=1e-9)
    assert v.max() <= 0.3 + 1e-12
    np.testing.assert_allclose(np.gradient(s, t)[1:-1], v[1:-1], atol=1e-5)
    if not stop:
        assert line.at(line.duration_s + 10)[0] > length  # it carries on until something stops it


def state(position, velocity=(0, 0, 0), turn=None, rate=(0, 0, 0), mass=12519.0, t=0.0):
    q = (turn or Rotation.identity()).as_quat(scalar_first=True)
    return RigidNavigation(round(t * NS_PER_S), position, velocity, q, rate, mass, ICRF)


def level(offset=(0, 0, 0), turn=None):
    """A craft at rest among the LVLH axes of a circular orbit."""
    r, v = np.array([RADIUS, 0, 0]), np.array([0, RATE * RADIUS, 0])
    axes, turning = lvlh(r, v)
    here, body = axes.T @ offset, Rotation.from_matrix(axes.T) * (turn or Rotation.identity())
    return state(r + here, v + np.cross(turning, here), body, body.inv().apply(turning))


def pilot(**changes):
    flight = Flight.model_validate(CASE["flight"] | changes)
    port = np.array(CASE["target"]["port_m"])
    return Pilot(flight, THRUSTERS, np.array([29000.0, 56500, 56500]), 3.8, port, MU)


@pytest.mark.parametrize(
    "off, sign",
    [((1, 0, 0), (-1, 0, 0)), ((0, 1, 0), (0, -1, 0)), ((0, 0, 1), (0, 0, -1))],
)
def test_it_pushes_back_towards_its_place(off, sign):
    p = pilot()
    at, facing = p.begin(Rotation.identity())
    np.testing.assert_allclose(at, [20 + 2 + 3.8, 0, 2])  # port, range, and its own nose
    ticks = np.array(p.command(level(at + off, facing), level(), touched=False))
    push = facing.apply((THRUSTERS.wrenches @ ticks)[:3])  # in the target's axes
    assert push @ sign > 0.95 * np.linalg.norm(push) > 0


@pytest.mark.parametrize("axis", np.eye(3))
def test_it_turns_back_towards_the_port(axis):
    p = pilot()
    at, facing = p.begin(Rotation.identity())
    np.testing.assert_allclose(
        facing.apply([[1, 0, 0], [0, 0, 1]]), [[-1, 0, 0], [0, 0, 1]], atol=1e-12
    )
    tipped = facing * Rotation.from_rotvec(3 * axis, degrees=True)
    ticks = np.array(p.command(level(at, tipped), level(), touched=False))
    twist = (THRUSTERS.wrenches @ ticks)[3:]
    assert twist @ axis < -0.95 * np.linalg.norm(twist) < 0


def test_the_ring_switch_stops_everything_for_good():
    p = pilot()
    at, facing = p.begin(Rotation.identity())
    away = level(at + [3, 3, 3], facing)
    assert any(p.command(away, level(), touched=False))
    assert not any(p.command(away, level(), touched=True))
    assert not any(p.command(away, level(), touched=False))


def test_a_target_holds_itself_level_within_its_limit():
    inertia = np.diag([1e8, 2e8, 2e8])
    hold = TargetHold(
        AttitudeHold(bandwidth_rad_s=0.01, max_torque_n_m=50), inertia, Rotation.identity()
    )
    still = hold.torque(level())
    # Turning steadily about a main axis takes no torque.
    assert np.abs(still).max() < 1e-3
    tipped = hold.torque(level(turn=Rotation.from_rotvec([1, 0, 0], degrees=True)))
    assert np.linalg.norm(tipped) == pytest.approx(50) and tipped[0] < 0


@pytest.mark.parametrize(
    "phases, complaint",
    [
        ([("a", "straight", 1), ("b", "straight", 0)], "must be a hold"),
        ([("a", "hold", 5), ("b", "hold", 5)], "straight line to the port"),
        ([("a", "hold", 5), ("b", "hold", 4), ("c", "straight", 0)], "must hold where a ends"),
        ([("a", "hold", 5), ("b", "straight", 5), ("c", "straight", 0)], "goes nowhere"),
    ],
)
def test_flights_that_make_no_sense_are_refused(phases, complaint):
    clock = {"hold": {"duration_s": 5}, "straight": {"speed_m_s": 0.1}}
    phases = [{"name": n, "kind": k, "to_m": [x, 0, 0]} | clock[k] for n, k, x in phases]
    with pytest.raises(ValidationError, match=complaint):
        Flight.model_validate(CASE["flight"] | {"phases": phases})


def test_each_phase_has_its_own_clock():
    for wrong in ({"kind": "hold", "speed_m_s": 1}, {"kind": "straight", "duration_s": 1}):
        with pytest.raises(ValidationError, match="speed_m_s"):
            Flight.model_validate(
                CASE["flight"] | {"phases": [{"name": "a", "to_m": [1, 0, 0]} | wrong] * 2}
            )
