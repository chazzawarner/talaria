"""What laden craft weigh and where, and flying two as one, against sums and laws done apart."""

import numpy as np
import pytest
from conftest import document
from pydantic import ValidationError
from scipy.optimize import linprog
from scipy.spatial.transform import Rotation
from talaria_basilisk import RigidCraft
from talaria_contracts import ICRF, NS_PER_S, RigidNavigation, RigidTruth
from talaria_lab.control import ideal_rigid_navigation, lvlh
from talaria_lab.problems.orbital_refuelling import TARGET_ATTITUDE, Ship
from talaria_lab.tanks import FACING, StackFlight, StackPilot, Tank, Tanker, joined
from talaria_lab.thrusters import Allocator, Thrusters

CASE = document("orbital_refuelling")
SHIP = Ship.model_validate(CASE["ship"])
STACK = StackFlight.model_validate(CASE["stack"])
MU, RADIUS = CASE["orbit"]["mu_m3_s2"], CASE["orbit"]["radius_m"]
APART_M = 9.7


def test_a_settled_ship_balances_where_a_hand_sum_says():
    """An easy ship: 10 kg to the metre, so 2 to 1 of 90 kg stands 6 m and 3 m deep."""
    tank = dict(radius_m=1.0, density_kg_m3=10 / np.pi)
    easy = Tanker(
        dry_mass_kg=110, inertia_kg_m2=(1000, 1100, 100), centre_of_mass_m=10,
        oxygen=Tank(bottom_m=2, top_m=9, **tank), methane=Tank(bottom_m=12, top_m=18, **tank),
        mixture_ratio=2, thrusters=SHIP.thrusters,
    )  # fmt: skip
    mass, centre, inertia = easy.settled(90)
    # Middles at stations 5 and 13.5, so at -5 and 3.5: (60 x -5 + 30 x 3.5) / 200.
    assert mass == 200 and centre == pytest.approx([0, 0, -0.975])
    # A solid cylinder's own, 60 (3 + 36) / 12 = 195 and 30 (3 + 9) / 12 = 30, then the lever rule.
    levers = 110 * 0.975**2 + 60 * 4.025**2 + 30 * 4.475**2
    np.testing.assert_allclose(np.diag(inertia), [1225 + levers, 1325 + levers, 145])
    np.testing.assert_allclose(inertia - np.diag(np.diag(inertia)), 0, atol=1e-9)
    assert easy.holds(100) and not easy.holds(108) and not easy.holds(0)


@pytest.mark.parametrize("moved", [0.0, 50_000.0, 100_000.0])
def test_the_pair_balances_where_the_lever_rule_says(moved):
    """At the start, the middle and the end of a full transfer: 120 t to give, 20 t in hand."""
    pilot, own, other = pair(120_000 - moved, 20_000 + moved)
    mass, centre, inertia = pilot.balance(*map(ideal_rigid_navigation, (own, other)))
    m1, m2 = 274_000 - moved, 174_000 + moved
    assert mass == pytest.approx(448_000)
    # Side by side, so only their weights decide how far across it is.
    assert centre[0] == pytest.approx(APART_M * m2 / 448_000)
    # Along the axis, by moments about the skirt of dry ships and of eight layers of liquid.
    moments = 2 * 154_000 * 20.8
    for kg in (120_000 - moved, 20_000 + moved):
        for share, low, density in ((3.6 / 4.6, 6.0, 1141), (1 / 4.6, 21.5, 423)):
            layer = kg * share
            moments += layer * (low + layer / (density * np.pi * 4.5**2) / 2)
    assert centre[2] == pytest.approx(moments / 448_000 - 20.8)
    # About the long axis: each ship's own, solid liquid, and two weights on a bar.
    own_turn = 2 * 3.2e6 + 140_000 * 4.5**2 / 2
    assert inertia[2, 2] == pytest.approx(own_turn + m1 * m2 / 448_000 * APART_M**2)


def test_parts_joined_weigh_what_a_cloud_of_points_does():
    pick = np.random.default_rng(3)
    points, kg = pick.normal(size=(12, 3)), pick.uniform(1, 5, 12)
    parts = []
    for rows in (slice(0, 5), slice(5, 12)):
        parts.append(
            joined([(m, r, np.zeros((3, 3))) for m, r in zip(kg[rows], points[rows], strict=True)])
        )
    mass, centre, inertia = joined(parts)
    assert mass == pytest.approx(kg.sum())
    np.testing.assert_allclose(centre, np.average(points, axis=0, weights=kg))
    d = points - centre
    np.testing.assert_allclose(
        inertia, np.diag((kg * (d**2).sum(axis=1)).sum() * np.ones(3)) - (d.T * kg) @ d
    )


def state(place, turn, spin_error, kg, seconds=0.0):
    """A ship in the target's LVLH axes, turning with them and a little more."""
    rate = (MU / RADIUS**3) ** 0.5
    r, v = np.array([RADIUS, 0, 0]), np.array([0, rate * RADIUS, 0])
    axes, turning = lvlh(r, v)
    here, body = axes.T @ place, Rotation.from_matrix(axes.T) * turn
    return RigidTruth(
        round(seconds * NS_PER_S), r + here, v + np.cross(turning, here),
        body.as_quat(scalar_first=True), body.inv().apply(turning) + spin_error,
        154_000 + kg, ICRF,
    )  # fmt: skip


def pair(giver_kg, taker_kg, tilt=(0, 0, 0), seconds=0.0):
    """Two docked ships, both turned by `tilt` about the target's body axes."""
    turn = TARGET_ATTITUDE * Rotation.from_rotvec(tilt)
    own = state(turn.apply([APART_M, 0, 0]), turn * FACING, np.zeros(3), giver_kg, seconds)
    other = state(np.zeros(3), turn, np.zeros(3), taker_kg, seconds)
    return StackPilot(STACK, SHIP, SHIP, TARGET_ATTITUDE, 0.0), own, other


def given(orders, own, other, about):
    """What the ordered pulses do to the pair over a window: push and turn, in the chaser's axes."""
    back = Rotation.from_quat(own.quaternion, scalar_first=True).inv()
    force, torque = np.zeros(3), np.zeros(3)
    for ship, ticks in ((own, orders.chaser), (other, orders.target)):
        turn = back * Rotation.from_quat(ship.quaternion, scalar_first=True)
        at = back.apply(ship.position_m - own.position_m)
        for jet, count in zip(SHIP.thrusters.layout, ticks, strict=True):
            push = -np.array(jet.exhaust) / np.linalg.norm(jet.exhaust) * 2500 * count * 0.02
            push = turn.apply(push)
            force += push
            torque += np.cross(at + turn.apply(jet.position_m) - about, push)
    return force, torque


def test_the_push_goes_through_the_balance_and_is_as_strong_as_asked():
    """Over ten windows, to average out whole ticks. The pair is as it should be, so no turn."""
    pilot, own, other = pair(120_000, 20_000, seconds=pilot_starts("settling"))
    about = np.array([APART_M * 174 / 448, 0, 0])
    force, torque = np.zeros(3), np.zeros(3)
    for _ in range(10):
        orders = pilot.command(*map(ideal_rigid_navigation, (own, other)))
        f, q = given(orders, own, other, about)
        force, torque = force + f, torque + q
        assert not orders.valves_open
    np.testing.assert_allclose(force, [0, 0, 448_000 * 0.0098 * 5], atol=60)
    # Through a point 0.5 m off it would have been 11000.
    np.testing.assert_allclose(torque, 0, atol=700)


def pilot_starts(stage):
    return pair(1000, 1000)[0].starts[stage]


def test_the_stages_follow_the_clock():
    pilot = pair(40_000, 20_000)[0]
    assert pilot.starts == {"resting": 0, "settling": 5, "transferring": 25, "finishing": 37}
    assert pilot.ends_s == 47
    opened = []
    for t in np.arange(0, 47, 0.5):
        _, own, other = pair(40_000, 20_000, seconds=t)
        orders = pilot.command(*map(ideal_rigid_navigation, (own, other)))
        opened += [t] if orders.valves_open else []
    # 2000 kg at 200 kg/s. Then the valves close, and the push stays on until they have.
    assert opened == list(np.arange(25, 35, 0.5))
    assert [pilot.stage(t) for t in (0, 4.9, 5, 24, 25, 36, 37, 99)] == [0, 0, 1, 1, 2, 2, 3, 3]


def test_a_tilt_dies_away_as_a_critically_damped_one_does():
    """The two flown as one solid craft by Basilisk: the error should be a (1 + wt) e^-wt."""
    tilt = 0.02
    pilot, own, other = pair(120_000, 20_000, tilt=(0, tilt, 0))
    mass, centre, inertia = pilot.balance(*map(ideal_rigid_navigation, (own, other)))
    body = Rotation.from_quat(own.quaternion, scalar_first=True)
    main, axes = np.linalg.eigh(inertia)
    axes = axes * np.linalg.det(axes)  # right-handed
    spin = Rotation.from_matrix(axes).inv().apply(own.omega_rad_s)
    turn = body * Rotation.from_matrix(axes)
    middle = own.position_m + body.apply(centre)
    speed = own.velocity_m_s + body.apply(np.cross(own.omega_rad_s, centre))
    craft = RigidCraft(
        RigidTruth(0, middle, speed, turn.as_quat(scalar_first=True), spin, mass, ICRF),
        dry_mass_kg=1, inertia_kg_m2=main, planet_mu_m3_s2=MU,
    )  # fmt: skip
    w, worst = STACK.bandwidth_rad_s, 0.0
    apart = body.inv().apply(other.position_m - own.position_m)
    for k in range(160):
        now = craft.state
        body = (
            Rotation.from_quat(now.quaternion, scalar_first=True) * Rotation.from_matrix(axes).inv()
        )
        omega = Rotation.from_matrix(axes).apply(now.omega_rad_s)
        # Always as at the start of its flight, when it only holds still.
        ships = []
        for arm, facing, kg in ((-centre, None, 274_000), (apart - centre, FACING.inv(), 174_000)):
            v = now.velocity_m_s + body.apply(np.cross(omega, arm))
            face = body if facing is None else body * facing
            rate = omega if facing is None else facing.inv().apply(omega)
            ships.append(RigidNavigation(
                0, now.position_m + body.apply(arm), v, face.as_quat(scalar_first=True), rate, kg,
                ICRF, "ideal",
            ))  # fmt: skip
        orders = pilot.command(*ships)
        f, q = given(orders, *ships, centre)
        level = Rotation.from_matrix(lvlh(ships[1].position_m, ships[1].velocity_m_s)[0].T)
        now_turn = Rotation.from_quat(ships[1].quaternion, scalar_first=True)
        error = (now_turn.inv() * level * TARGET_ATTITUDE).magnitude()
        t = k * 0.5
        worst = max(worst, abs(error - tilt * (1 + w * t) * np.exp(-w * t)))
        turned = Rotation.from_matrix(axes).inv()
        craft.step(now.time_ns + NS_PER_S // 2, turned.apply(f) / 0.5, turned.apply(q) / 0.5)
    assert worst < 0.05 * tilt


def test_thrusters_balanced_about_a_new_centre_are_those_of_a_ship_measured_from_there():
    centre, pick = np.array([0.4, -0.2, -4.7]), np.random.default_rng(5)
    moved = SHIP.thrusters.model_dump()
    for jet in moved["layout"]:
        jet["position_m"] = tuple(np.array(jet["position_m"]) - centre)
    wrenches = Thrusters.model_validate(moved).wrenches
    allocator = Allocator(SHIP.thrusters)
    allocator.balance_about(centre)
    for _ in range(20):
        asked = pick.normal(size=6) * [1e3, 1e3, 1e3, 1e4, 1e4, 1e4]
        times = allocator.seconds(asked[:3], asked[3:])
        np.testing.assert_allclose(wrenches @ times, asked, rtol=0.01, atol=20)
        least = linprog(np.ones(12), A_eq=wrenches, b_eq=asked)
        assert times.sum() == pytest.approx(least.fun, rel=5e-3)
    allocator.balance_about(np.zeros(3))  # it is told a place, not a step
    times = allocator.seconds(asked[:3], asked[3:])
    np.testing.assert_allclose(SHIP.thrusters.wrenches @ times, asked, rtol=0.01, atol=20)


def test_nonsense_is_refused():
    with pytest.raises(ValidationError, match="above bottom_m"):
        Tank(bottom_m=3, top_m=2, radius_m=1, density_kg_m3=1)
    with pytest.raises(ValidationError, match="before the valves were open"):
        StackFlight.model_validate(CASE["stack"] | {"moved_kg": 100})
