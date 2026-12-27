"""Catching a craft in orbit that was not built to be caught, and that tumbles.

Both are free bodies falling round a planet, in one scene from start to finish. The chaser is
steered by pulsed thrusters. It matches the target's turning, comes close, lets go of its controls,
and closes jointed arms: first to a cage that touches nothing, then onto the target. Nothing is ever
latched. What holds the target is the arms' motors, contact and friction. Then the chaser brings the
pair to rest.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial.transform import Rotation
from talaria_basilisk import BASILISK_COMMIT, Scene
from talaria_contracts import ICRF, NS_PER_S, RigidTruth

from .. import tumbling
from ..arms import STAGES as ARM_STAGES
from ..arms import Arm, Closing, Gripper, out_from
from ..config import NonNegative, Positive, Vec3
from ..control import ideal_rigid_navigation, lvlh
from ..proximity import joined
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..thrusters import Thrusters
from ..tumbling import FACING, Body, Follower, StopFlight, Stopper, TumbleFlight, turn_between
from ..turning import cross, matrix
from ..verification import Check
from .docking import CONTACT_TIME_S, MOMENTUM_TOL
from .orbital_docking import Orbit, _Books, _Grip, _numbers, _on, _runs

Vector = NDArray[np.float64]

PAD_M = 0.04  # radius of the four round pads on the deck, which stand this far proud of it
SAMPLE_NS = 20_000_000  # from the trigger on, how often contact is looked at and the arms are told
HELD_SAMPLES = 10  # once held, loads are means over this many ticks
RESTING = "resting"

# What the checks allow, fixed before the first flight. Reasons are in docs/clearspace-1.md.
HELD_SPEED_TOL_M_S = 1e-3
HELD_RATE_TOL_DEG_S = 0.1
SLIP_TOL_M = 5e-3
SLIP_TOL_DEG = 0.5
END_RATE_TOL_DEG_S = 0.05
HALF_STEP_TIME_TOL_S = 0.05
HALF_STEP_POSITION_TOL_M = 5e-3
HALF_STEP_ATTITUDE_TOL_DEG = 0.5
LOST_M = 1.0  # further out than where the arms were started: it has got away


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _whole(diagonal: tuple[float, float, float], cross_terms: Vec3) -> Vector:
    (x, y, z), (xy, xz, yz) = diagonal, cross_terms
    return np.array([[x, xy, xz], [xy, y, yz], [xz, yz, z]])


class Chaser(_Model):
    """Its deck faces along x. Mass and inertia include the arms, open."""

    visual: Literal["clearspace_1"] | None = None  # how to draw it; the dynamics ignore it
    mass_kg: Positive
    inertia_kg_m2: tuple[Positive, Positive, Positive]
    deck_m: Positive  # from the centre of mass forward to the tops of the deck's pads
    deck_half_m: Positive  # the deck is a square plate for contact
    pads_m: Positive  # from the x axis to each pad, along y and along z
    friction: Positive
    thrusters: Thrusters
    arms: tuple[Arm, ...] = Field(min_length=1)


class Target(_Model):
    """A box. Its x axis points out of the face that is approached."""

    visual: Literal["proba_1"] | None = None
    size_m: tuple[Positive, Positive, Positive]
    mass_kg: Positive
    inertia_kg_m2: tuple[Positive, Positive, Positive]  # about its centre of mass
    # Off the diagonal of the same matrix: xy, xz, yz.
    cross_inertia_kg_m2: Vec3 = (0.0, 0.0, 0.0)
    centre_of_mass_m: Vec3 = (0.0, 0.0, 0.0)  # from the middle of the box
    turned_deg: Vec3 = (0.0, 0.0, 0.0)  # at the start, from its LVLH axes, as a rotation vector
    tumble_deg_s: Vec3  # at the start, in its own axes

    @property
    def inertia(self) -> Vector:
        return _whole(self.inertia_kg_m2, self.cross_inertia_kg_m2)

    @model_validator(mode="after")
    def _is_a_body(self) -> Self:
        a, b, c = np.linalg.eigvalsh(self.inertia)
        if a <= 0 or a + b < c:
            raise ValueError("no solid body has this inertia")
        if any(abs(c) >= s / 2 for c, s in zip(self.centre_of_mass_m, self.size_m, strict=True)):
            raise ValueError("the target's centre of mass lies outside it")
        return self


class Believed(_Model):
    """What the flight software takes the target's mass to be, and its inertia about the middle of
    the box. It is not told the true ones."""

    mass_kg: Positive
    inertia_kg_m2: tuple[Positive, Positive, Positive]


class Truth(_Model):
    step_ms: Annotated[int, Field(gt=0, le=20)] = 10
    contact_step_us: Annotated[int, Field(gt=0, le=10_000)] = 2000
    parted_s: Positive = 10.0  # flown on after the target is lost
    give_up_s: Positive
    # A fault that the flight software is not told of: the first arm starts this much late.
    first_arm_late_s: NonNegative = 0.0


class Gates(_Model):
    lateral_m: Positive = 0.05  # when the arms start to close
    misaligned_deg: Positive = 3.0
    lateral_m_s: Positive = 0.02
    mismatch_deg_s: Positive = 0.3
    peak_load_n: Positive = 200.0  # from any one arm or the deck, over a fiftieth of a second
    pair_attitude_deg: Positive = 5.0


class Scenario(ScenarioBase):
    schema_: Literal["talaria.orbital_capture/1"] = Field(alias="schema")
    frame: Literal["LVLH_ROTATING"]
    orbit: Orbit
    chaser: Chaser
    target: Target
    believed: Believed
    flight: TumbleFlight
    closing: Closing
    stop: StopFlight
    truth: Truth
    gates: Gates = Gates()

    @model_validator(mode="after")
    def _steps_fit(self) -> Self:
        jets, t = self.chaser.thrusters, self.truth
        if jets.tick_ms % t.step_ms or jets.tick_ms * 1_000_000 != SAMPLE_NS:
            raise ValueError("a thruster's tick must be 20 ms and a whole number of steps")
        if t.contact_step_us * 2 > CONTACT_TIME_S * 1e6 or SAMPLE_NS % (t.contact_step_us * 1000):
            raise ValueError("contact_step_us is too long for the contact model, or uneven")
        reach = self.chaser.deck_m + self.target.size_m[0] / 2
        if self.flight.meeting.keep_out_m >= reach + self.flight.final_m:
            raise ValueError("the meeting ends inside its own keep_out_m")
        if float(np.linalg.norm(self.flight.hold_m)) <= self.flight.meeting.keep_out_m:
            raise ValueError("the hold is inside keep_out_m")
        return self


def _around(around_deg: float) -> Vector:
    """An arm's axes in the chaser's: forward, outward, and the line its joints turn about."""
    out = out_from(around_deg)
    return np.array([[1.0, 0.0, 0.0], out, np.cross([1.0, 0.0, 0.0], out)]).T


def _parts(chaser: Chaser, grip: Gripper) -> list[tuple[float, Vector, Vector]]:
    """Mass, centre and inertia of every link with the arms open, in the chaser's axes."""
    out = []
    for (arm, around), bends in zip(grip.arms, grip.split(grip.poses[0]), strict=True):
        axes, joints, angles = _around(around), arm.joints(bends), np.cumsum(bends)
        for k, link in enumerate(arm.links):
            middle = axes @ [*(joints[k] + joints[k + 1]) / 2, 0.0]
            turn = axes @ Rotation.from_euler("z", angles[k]).as_matrix()
            out.append((link.mass_kg, middle, turn @ np.diag(link.inertia) @ turn.T))
    return out


def _hull(chaser: Chaser, grip: Gripper) -> tuple[float, Vector, Vector]:
    """What is left of the chaser without its arms: mass, centre and inertia about it."""
    mass, whole = chaser.mass_kg, np.diag(chaser.inertia_kg_m2)
    arms, middle, about = joined(_parts(chaser, grip))
    left = mass - arms
    centre = -arms * middle / left

    def moved(m: float, d: Vector) -> Vector:
        return np.asarray(m * (d @ d * np.eye(3) - np.outer(d, d)))

    inertia = whole - about - moved(arms, middle) - moved(left, centre)
    if left <= 0 or np.linalg.eigvalsh(inertia).min() <= 0:
        raise ValueError("the arms are too heavy for their chaser")
    return left, centre, inertia


def _model(s: Scenario, grip: Gripper, places: dict[str, tuple[Vector, Vector]]) -> str:
    chaser, target = s.chaser, s.target

    def pose(at: Vector, turn: Vector) -> str:
        quat = Rotation.from_matrix(turn).as_quat(scalar_first=True)
        return f'pos="{_numbers(at)}" quat="{_numbers(quat)}"'

    def full(i: Vector) -> str:
        return _numbers([i[0, 0], i[1, 1], i[2, 2], i[0, 1], i[0, 2], i[1, 2]])

    hull, centre, inertia = _hull(chaser, grip)
    arms = []
    for i, ((arm, around), bends) in enumerate(
        zip(grip.arms, grip.split(grip.poses[0]), strict=True)
    ):
        axes = _around(around)
        inner = ""
        for k in range(len(arm.links) - 1, -1, -1):
            link, r = arm.links[k], arm.links[k].thick_m / 2
            root = arm.links[k - 1].length_m if k else 0.0
            bend = Rotation.from_euler("z", bends[k]).as_matrix()
            at = np.array([root, 0, 0]) if k else axes @ [0, 0, 0] + _root(arm, axes)
            edge = link.width_m / 2 - r
            bars = "".join(
                f'<geom type="capsule" size="{r!r}" mass="0" '
                f'fromto="0 0 {side * edge!r} {link.length_m!r} 0 {side * edge!r}"/>'
                for side in ((1, -1) if edge > 0 else (1,))
            )
            inner = f"""<body name="arm_{i}_{k}" {pose(at, bend if k else axes @ bend)}>
      <joint name="arm_{i}_{k}" type="hinge" axis="0 0 1" ref="{float(bends[k])!r}" springref="0"
        stiffness="{link.stiffness_n_m_rad!r}" damping="{link.damping_n_m_s_rad!r}"/>
      <inertial pos="{link.length_m / 2!r} 0 0" mass="{link.mass_kg!r}"
        diaginertia="{_numbers(link.inertia)}"/>{bars}{inner}</body>"""
        arms.append(inner)
    b, pad = chaser.deck_half_m, chaser.pads_m
    pads = "".join(
        f'<geom type="sphere" size="{PAD_M!r}" mass="0" '
        f'pos="{chaser.deck_m - PAD_M!r} {y * pad!r} {z * pad!r}"/>'
        for y in (1, -1)
        for z in (1, -1)
    )
    c = np.array(target.centre_of_mass_m)
    mu = chaser.friction
    return f"""<mujoco><compiler angle="radian" inertiafromgeom="false" balanceinertia="false"/>
<option cone="elliptic" impratio="10" tolerance="1e-14" iterations="200"/>
<default><geom contype="1" conaffinity="0" solref="{CONTACT_TIME_S!r} 1"
  friction="{mu!r} 0.005 0.0001"/></default>
<worldbody>
  <body name="chaser" {pose(*places["chaser"])}><freejoint/>
    <inertial pos="{_numbers(centre)}" mass="{hull!r}" fullinertia="{full(inertia)}"/>
    <site name="thrusters"/>
    <geom type="box" size="{PAD_M / 2!r} {b!r} {b!r}" mass="0"
      pos="{chaser.deck_m - 1.5 * PAD_M!r} 0 0"/>
    {pads}{"".join(arms)}
  </body>
  <body name="target" {pose(*places["target"])}><freejoint/>
    <inertial pos="0 0 0" mass="{target.mass_kg!r}" fullinertia="{full(target.inertia)}"/>
    <geom type="box" size="{_numbers(np.array(target.size_m) / 2)}" pos="{_numbers(-c)}" mass="0"
      contype="0" conaffinity="1"/>
  </body>
</worldbody></mujoco>"""


def _root(arm: Arm, axes: Vector) -> Vector:
    return np.asarray(axes @ [arm.forward_m, arm.outward_m, 0.0])


class _Flown:
    """One flight at one choice of steps. Given another's orders it repeats them blindly, so that
    what differs is the arithmetic and not the decisions."""

    def __init__(self, s: Scenario, finer: int = 1, repeat: _Flown | None = None):
        self.s, self._finer = s, finer
        self._repeat = repeat
        self.orders: list[tuple[int, ...]] = []
        self.rests: list[Vector] = []
        self.log: dict[str, list[Any]] = {}
        self._jets, chaser, target = s.chaser.thrusters, s.chaser, s.target
        self.grip = Gripper(chaser.arms, s.closing, s.truth.first_arm_late_s)
        self._middle = -np.array(target.centre_of_mass_m)  # of the box, from its centre of mass
        self._half = np.array(target.size_m) / 2
        self.impulse_n_s = self.used_joined_n_s = 0.0
        self.apart_m_s = 0.0  # at the trigger, among axes that do not turn
        self._fired_s = np.zeros(len(self._jets.layout))
        self._on = np.zeros(len(self._jets.layout))
        self._row_ns = 0
        self.at_trigger: dict[str, float] | None = None
        self.triggered_s = self.held_s = 0.0
        self.touched_s = self.caged_s = math.inf
        self.lost = self.askew = False
        self.unhooked_at_end = 0  # when it was settled whether the target is held
        self.peak_load_n = 0.0
        self.held: _Grip | None = None
        self.held_speed_m_s = self.held_rate_deg_s = 0.0
        self.books: _Books | None = None
        self.stopper: Stopper | None = None
        self.worst_pair_deg = 0.0
        # How hard each arm, and last the deck, presses on the target: every sample in this tick,
        # then the means that go into this row.
        self._tick: list[Vector] = []
        self._row: list[Vector] = []
        # Given to the target since the last row, in its axes, and its speed when last looked at.
        # Until it is touched it falls with the origin, at rest.
        self._gripped_n_s, self._velocity = np.zeros(3), np.zeros(3)

        own = Body(chaser.mass_kg, np.diag(chaser.inertia_kg_m2))
        self._own = own
        self._client = Body(s.believed.mass_kg, np.diag(s.believed.inertia_kg_m2))
        self.follower = Follower(
            s.flight, self._jets, own, self._client, chaser.deck_m, float(self._half[0]),
            s.orbit.mu_m3_s2,
        )  # fmt: skip
        orbit = s.orbit
        # The orbit lies in ICRF's X-Y plane, and the origin falls where the target begins.
        speed = math.sqrt(orbit.mu_m3_s2 / orbit.radius_m)
        r, v = np.array([orbit.radius_m, 0.0, 0.0]), np.array([0.0, speed, 0.0])
        axes, turning = lvlh(r, v)
        at, facing = self.follower.begin()
        turned = axes.T @ Rotation.from_rotvec(target.turned_deg, degrees=True).as_matrix()
        middle = turned @ self._middle
        place, way = middle + axes.T @ at, axes.T @ facing
        places = {"target": (np.zeros(3), turned), "chaser": (place, way)}
        self.scene = Scene.in_orbit(
            _model(s, self.grip, places), orbit=(orbit.mu_m3_s2, r.tolist(), v.tolist()),
            step_ns=s.truth.contact_step_us * 1000 // finer, sites=["thrusters"],
            motors=self.grip.names,
        )  # fmt: skip
        spin = np.radians(target.tumble_deg_s)
        self.scene.set_velocity("target", [0.0] * 3, spin.tolist())
        follows = turned @ np.cross(spin, self._middle) + np.cross(turning, axes.T @ at)
        self.scene.set_velocity("chaser", follows.tolist(), (way.T @ turning).tolist())
        # Every body with its own mass and centre, for the books.
        hull, centre, _ = _hull(chaser, self.grip)
        self._masses = [("chaser", hull, centre), ("target", target.mass_kg, np.zeros(3))] + [
            (name, link.mass_kg, np.array([link.length_m / 2, 0.0, 0.0]))
            for name, link in zip(self.grip.names, self.grip.links, strict=True)
        ]
        self._tell(self.grip.poses[0])
        self.look()
        self._fly()

    # The truth, and what is worked out from it.

    def _state(self, body: str, mass_kg: float) -> RigidTruth:
        b = self.scene.body(body)
        q = np.array(b.quaternion)
        r, v = self._origin
        return RigidTruth(
            self.scene.time_ns, r + b.position_m, v + b.velocity_m_s, q / np.linalg.norm(q),
            np.array(b.omega_rad_s), mass_kg, ICRF,
        )  # fmt: skip

    def look(self) -> None:
        origin = self.scene.origin
        assert origin is not None
        self._origin = np.array(origin[0]), np.array(origin[1])
        self.chaser = self._state("chaser", self.s.chaser.mass_kg)
        self.target = self._state("target", self.s.target.mass_kg)

    def middle(self) -> RigidTruth:
        """The target as seen from outside: how its box lies and moves, wherever its mass is."""
        t, turn = self.target, matrix(self.target.quaternion)
        return RigidTruth(
            t.time_ns, t.position_m + turn @ self._middle,
            t.velocity_m_s + turn @ cross(t.omega_rad_s, self._middle),
            t.quaternion, t.omega_rad_s, t.mass_kg, ICRF,
        )  # fmt: skip

    def seen(self) -> dict[str, float]:
        """How the target's box lies and moves before the deck, by the chaser's axes."""
        box, own = self.middle(), self.chaser
        mine, its = matrix(own.quaternion), matrix(box.quaternion)
        apart = (box.position_m - own.position_m) @ mine
        # Moves as seen from the chaser, so its own turning is taken out.
        moves = (box.velocity_m_s - own.velocity_m_s) @ mine - cross(own.omega_rad_s, apart)
        off = turn_between(mine, its @ FACING)
        turns = mine.T @ (its @ box.omega_rad_s) - own.omega_rad_s
        return dict(
            gap_m=float(apart[0]) - self.s.chaser.deck_m - float(self._half[0]),
            lateral_m=math.hypot(*apart[1:].tolist()),
            closing_m_s=-float(moves[0]),
            lateral_m_s=math.hypot(*moves[1:].tolist()),
            misaligned_deg=math.degrees(float(np.linalg.norm(off))),
            mismatch_deg_s=math.degrees(float(np.linalg.norm(turns))),
        )

    def bends(self) -> Vector:
        return np.array([self.scene.joint(name) for name in self.grip.names])

    def caged(self) -> bool:
        return self.unhooked() == 0

    def unhooked(self) -> int:
        """How many of the arms that hook do not have their tip behind the target, within the
        box's outline. A craft without such arms can cage nothing, and counts as one."""
        box, own = self.middle(), self.chaser
        to_box = matrix(box.quaternion).T
        hooks = missed = 0
        for (arm, around), bends in zip(self.grip.arms, self.grip.split(self.bends()), strict=True):
            if not arm.hooks:
                continue
            tip = _around(around) @ [*arm.joints(bends)[-1], 0.0]
            at = to_box @ (own.position_m + matrix(own.quaternion) @ tip - box.position_m)
            if at[0] > -self._half[0] or np.any(np.abs(at[1:]) > self._half[1:]):
                missed += 1
            hooks += 1
        return missed if hooks else 1

    def _tide(self, at: Vector) -> Vector:
        """The planet's pull on a kilogram at this distance from the origin, less that on it."""
        origin = self._origin[0]
        r = origin + at
        here, there = (x / float(np.linalg.norm(x)) ** 3 for x in (origin, r))
        return np.asarray(self.s.orbit.mu_m3_s2 * (here - there))

    def outside(self) -> tuple[Vector, Vector]:
        """The force on both of the tide and the thrusters, and their torque about the origin."""
        origin = self._origin[0]
        turn = matrix(self.chaser.quaternion)
        wrench = self._jets.wrenches @ self._on
        force = turn @ wrench[:3]
        torque = turn @ wrench[3:] + cross(self.chaser.position_m - origin, force)
        for name, mass, centre in self._masses:
            b = self.scene.body(name)
            at = np.array(b.position_m) + matrix(b.quaternion) @ centre
            pull = mass * self._tide(at)
            force, torque = force + pull, torque + cross(at, pull)
        return np.asarray(force), np.asarray(torque)

    # The flight.

    @property
    def phases(self) -> list[str]:
        return [*tumbling.STAGES, *ARM_STAGES, RESTING, tumbling.STOPPING, tumbling.STEADYING]

    def phase(self) -> int:
        t = self.scene.time_ns / NS_PER_S + 1e-6
        if self.grip.began_s is None:
            return self.follower.stage
        if self.stopper is not None and t >= self.stopper.starts[tumbling.STOPPING]:
            return 6 + self.stopper.stage(t)
        done = self.grip.done_s - self.grip.closing.settle_s
        return 5 if t >= done else 3 + int(t >= self.grip.starts[ARM_STAGES[1]])

    @property
    def starts(self) -> dict[str, float]:
        last = self.stopper.starts if self.stopper else {}
        return self.follower.starts | self.grip.starts | last

    def _order(self) -> tuple[int, ...]:
        if self._repeat is not None:
            return self._repeat.orders[min(len(self.orders), len(self._repeat.orders) - 1)]
        own, box = ideal_rigid_navigation(self.chaser), ideal_rigid_navigation(self.middle())
        if self.stopper is not None:
            return self.stopper.command(own, box)
        if self.grip.began_s is not None and (
            not self.s.flight.steers_while_enclosing or math.isfinite(self.touched_s)
        ):
            return self.follower.none
        return self.follower.command(own, box)

    def _fly(self) -> None:
        s, scene, jets = self.s, self.scene, self._jets
        tick_ns, n = jets.tick_ms * 1_000_000, jets.ticks
        coarse_ns = s.truth.step_ms * 1_000_000 // self._finer
        fine_ns = s.truth.contact_step_us * 1000 // self._finer
        self._end_ns = round(s.truth.give_up_s * NS_PER_S)
        window = 0
        self._note()
        while scene.time_ns < self._end_ns and not self.follower.lost:
            ticks = self._order()
            self.orders.append(ticks)
            window += 1
            if self.at_trigger is None:
                scene.set_step(coarse_ns)
                until = scene.time_ns
                for on, count in _runs(ticks, n):
                    self._fire(on)
                    until += count * tick_ns
                    self._count(until - scene.time_ns)
                    scene.advance(until)
                self.look()
                self._watch_for_trigger()
                if window % (1 if self.follower.stage == 2 else 4) == 0 or self.at_trigger:
                    self._note()
                continue
            scene.set_step(fine_ns)
            for tick in range(n):
                self._fire(_on(ticks, n, tick))
                self._move_arms()
                self._count(tick_ns)
                until = scene.time_ns + tick_ns
                while self.held is None and scene.time_ns < until:
                    scene.advance(scene.time_ns + fine_ns)
                    self._press()  # a knock is short, so look at every step
                if scene.time_ns < until:
                    scene.advance(until)
                    self._press()
                self._feel()
                if self._due(tick, window):
                    self._note()
            self._settle()
        if scene.time_ns > self._row_ns:
            self._note()

    def _due(self, tick: int, window: int) -> bool:
        """Rows every tenth of a second while the arms move, and every window or two after."""
        if self.scene.time_ns / NS_PER_S < self.grip.done_s:
            return tick % 5 == 4
        return tick == self._jets.ticks - 1 and window % 2 == 0

    def _watch_for_trigger(self) -> None:
        """The switch that sees the target between the arms."""
        if self._repeat is not None:
            due = self.scene.time_ns >= round(self._repeat.triggered_s * NS_PER_S)
        else:
            own, box = ideal_rigid_navigation(self.chaser), ideal_rigid_navigation(self.middle())
            gap, aside = self.follower.gap(own, box)
            f = self.s.flight
            due = self.follower.stage == 2 and gap <= f.trigger_m and aside <= f.envelope_m
        if due:
            self.triggered_s = self.grip.began_s = self.scene.time_ns / NS_PER_S
            self.at_trigger = self.seen()
            v = self.chaser.velocity_m_s - self.target.velocity_m_s
            self.apart_m_s = math.sqrt(float(v @ v))
            self.books = _Books(self)

    def _tell(self, rests: Vector) -> None:
        for name, torque in zip(self.grip.names, self.grip.torques(rests), strict=True):
            self.scene.drive(name, float(torque))

    def _move_arms(self) -> None:
        if self._repeat is None:
            rests = self.grip.rests(self.scene.time_ns / NS_PER_S, self.bends())
        else:
            past = self._repeat.rests
            rests = past[min(len(self.rests), len(past) - 1)]
        self.rests.append(rests)
        self._tell(rests)

    def _fire(self, on: Vector) -> None:
        if np.array_equal(on, self._on):
            return
        self._on, wrench = on, self._jets.wrenches @ on
        self.scene.push("thrusters", wrench[:3].tolist(), wrench[3:].tolist())
        if self.books is not None:
            self.books.renew()

    def _count(self, ns: int) -> None:
        self._fired_s += self._on * ns / NS_PER_S
        given = float(self._on.sum()) * self._jets.thrust_n * ns / NS_PER_S
        self.impulse_n_s += given
        if self.at_trigger is not None:
            self.used_joined_n_s += given

    def _press(self) -> None:
        """What touches the target now, and how hard?"""
        if self._repeat is not None:
            if self.scene.totals().contacts and not math.isfinite(self.touched_s):
                self.touched_s = self.scene.time_ns / NS_PER_S
            return
        names = iter(self.grip.names)
        pressed = [
            sum(self.scene.touch("target", by=next(names))[1] for _ in arm.links)
            for arm, _ in self.grip.arms
        ]
        pressed.append(self.scene.touch("target", by="chaser")[1])
        if sum(pressed) > 0 and not math.isfinite(self.touched_s):
            self.touched_s = self.scene.time_ns / NS_PER_S
        self._tick.append(np.array(pressed))

    def _feel(self) -> None:
        """Every fiftieth of a second from the trigger on."""
        self.look()
        t = self.scene.time_ns / NS_PER_S
        if self._repeat is not None:
            if self.held is not None:
                self.held.watch()
            return
        assert self.books is not None
        self.books.add()
        if not math.isfinite(self.caged_s) and self.caged():
            self.caged_s = t
        # One instant says little: MuJoCo's points of contact come and go. So a mean over the tick,
        # or over ten of them once the two are held and only the last step of each is looked at.
        if self.held is None or len(self._tick) >= HELD_SAMPLES:
            pressed = np.mean(self._tick, axis=0)
            self.peak_load_n = max(self.peak_load_n, float(pressed.max()))
            self._row.append(pressed)
            self._tick = []
        # A knock is over between two looks. What it did to the target's speed is not.
        body, before = self.scene.body("target"), self._velocity
        self._velocity = np.array(body.velocity_m_s)
        gained = self._velocity - before - SAMPLE_NS / 1e9 * self._tide(np.array(body.position_m))
        self._gripped_n_s += self.s.target.mass_kg * gained @ matrix(self.target.quaternion)
        if self.held is not None:
            self.held.watch()
        if self.stopper is not None:
            error = math.degrees(float(np.linalg.norm(self._pair_error())))
            self.worst_pair_deg = max(self.worst_pair_deg, error)

    def _pair_error(self) -> Vector:
        assert self.stopper is not None
        return self.stopper.error(ideal_rigid_navigation(self.chaser))

    def pair_rate_deg_s(self) -> float:
        """How fast the chaser turns among the target's LVLH axes."""
        _, turning = lvlh(self.target.position_m, self.target.velocity_m_s)
        spin = matrix(self.chaser.quaternion) @ self.chaser.omega_rad_s - turning
        return math.degrees(float(np.linalg.norm(spin)))

    def _settle(self) -> None:
        """Once a window: has it got away, or is it held?"""
        if self.lost or self.askew:
            return
        gone = self.seen()["gap_m"] > self.s.flight.trigger_m + LOST_M
        done = self.scene.time_ns / NS_PER_S >= self.grip.done_s - 1e-6
        if gone or (done and self.held is None and not self.caged()):
            self.lost, self.askew = gone, not gone
            self.unhooked_at_end = self.unhooked()
            self._end_ns = self.scene.time_ns + round(self.s.truth.parted_s * NS_PER_S)
        elif done and self.held is None:
            seen = self.seen()
            self.held, self.held_s = _Grip(self.scene, "target", "chaser"), self.scene.time_ns / 1e9
            self.held_speed_m_s = math.hypot(seen["closing_m_s"], seen["lateral_m_s"])
            self.held_rate_deg_s = seen["mismatch_deg_s"]
            if self._repeat is None:
                self.stopper = Stopper(
                    self.s.stop, self._jets, self._own, self._client,
                    ideal_rigid_navigation(self.chaser),
                )  # fmt: skip
                self._end_ns = round(self.stopper.ends_s * NS_PER_S)
            else:
                self._end_ns = self._repeat._end_ns

    def _note(self) -> None:
        if self._repeat is not None:
            return
        ns, seen = self.scene.time_ns, self.seen()
        span = (ns - self._row_ns) / NS_PER_S
        pressed = np.mean(self._row or [np.zeros(len(self.grip.arms) + 1)], axis=0)
        axes, turning = lvlh(self.target.position_m, self.target.velocity_m_s)
        apart = self.chaser.position_m - self.target.position_m
        v = self.chaser.velocity_m_s - self.target.velocity_m_s - cross(turning, apart)

        def quaternion(craft: RigidTruth) -> Vector:
            turn = Rotation.from_matrix(axes @ matrix(craft.quaternion))
            return np.asarray(turn.as_quat(scalar_first=True, canonical=True))

        row: dict[str, Any] = dict(
            time_s=ns / NS_PER_S,
            phase=self.phase(),
            chaser_position_m=axes @ apart,
            chaser_velocity_m_s=axes @ v,
            chaser_quaternion=quaternion(self.chaser),
            chaser_omega_rad_s=self.chaser.omega_rad_s,
            target_quaternion=quaternion(self.target),
            target_omega_rad_s=self.target.omega_rad_s,
            target_icrf_m=self.target.position_m,
            **seen,
            arm_deg=np.degrees(self.bends()),
            arm_load_n=pressed[:-1],
            deck_load_n=pressed[-1],
            grip_force_n=self._gripped_n_s / span if span else self._gripped_n_s,
            caged=float(self.scene.time_ns / NS_PER_S >= self.caged_s),
            held=float(self.held is not None),
            thruster_share=self._fired_s / span if span else self._fired_s,
            propellant_used_kg=self.impulse_n_s / self._jets.thrust_n * self._jets.flow_kg_s,
            turning_deg_s=self.pair_rate_deg_s(),
            pair_error_deg=0.0
            if self.stopper is None
            else math.degrees(float(np.linalg.norm(self._pair_error()))),
        )
        for key, value in row.items():
            places = 9 if "omega" in key else 7
            self.log.setdefault(key, []).append(np.round(np.asarray(value, float), places).tolist())
        self._fired_s = np.zeros_like(self._fired_s)
        self._row, self._row_ns, self._gripped_n_s = [], ns, np.zeros(3)

    def target_from_chaser(self) -> tuple[Vector, Vector]:
        """In the chaser's axes: where, and turned how."""
        mine = matrix(self.chaser.quaternion)
        apart = (self.target.position_m - self.chaser.position_m) @ mine
        return apart, mine.T @ matrix(self.target.quaternion)


def execute(s: Scenario) -> Record:
    f = _Flown(s)
    return _report(s, f, _Flown(s, finer=2, repeat=f) if f.held is not None else None)


def _report(s: Scenario, f: _Flown, half: _Flown | None) -> Record:
    """What a flight amounts to. `half` is the same one again, at half the step, if it was held."""
    record = Record(
        "orbital_capture",
        s,
        "no_way_in" if f.follower.lost else "never_met",
        False,
        [],
        backend=dict(
            backend="basilisk",
            commit=BASILISK_COMMIT,
            integrator="Basilisk svIntegratorRK4 over MuJoCo 3.17.0",
            step_ns=s.truth.step_ms * 1_000_000,
            contact_step_ns=s.truth.contact_step_us * 1000,
            phases=f.phases,
            equations=[
                "two free rigid bodies, and arms of rigid links on sprung and damped joints, as "
                "MuJoCo computes, among axes that fall round a point-mass planet but do not turn",
                "on each body, the planet's pull on it less its pull on the origin",
                "each arm's motor moves where its spring rests, within its torque",
                "contact with friction holds the target: no latch is ever closed",
            ],
            assumptions=[
                "mass is constant: the propellant burnt is counted but not taken off",
                "thrusters start and stop at once, and their exhaust pushes on nothing",
                "the target is a plain rigid box; the arms do not bend or touch each other",
                "no drag, no uneven gravity, and none that turns a rigid body on its own",
                "navigation is without error, but does not know the target's mass, inertia or "
                "centre of mass",
            ],
        ),
        results=dict(
            propellant_used_kg=f.impulse_n_s / s.chaser.thrusters.thrust_n
            * s.chaser.thrusters.flow_kg_s,
            thruster_impulse_n_s=f.impulse_n_s,
            **{f"{name}_starts_s": at for name, at in f.starts.items()},
        ),
        telemetry=f.log,
    )  # fmt: skip
    unflown = [n for n in tumbling.STAGES if n not in f.starts]
    record.checks = [Check("guidance: phases never reached", float(len(unflown)), 0.0, "")]
    if f.at_trigger is None or f.books is None:
        return record

    gates, met = s.gates, f.at_trigger
    record.results |= {f"trigger_{k}": v for k, v in met.items()} | dict(peak_load_n=f.peak_load_n)
    if math.isfinite(f.caged_s):
        record.results["caged_s"] = f.caged_s
    if math.isfinite(f.touched_s):
        record.results["touched_s"] = f.touched_s
    # A target that is never caged was touched too soon by as long as the flight went on.
    caged_s = min(f.caged_s, f.scene.time_ns / NS_PER_S)
    early = caged_s - f.touched_s if math.isfinite(f.touched_s) else 0.0
    m1, m2 = s.chaser.mass_kg, s.target.mass_kg
    # Two that circle each other have speed between them, however still they look to each other.
    exchanged = m1 * m2 / (m1 + m2) * f.apart_m_s + f.used_joined_n_s
    arm = s.chaser.deck_m + s.target.size_m[0] / 2
    going_in = np.array(f.log["phase"]) == 1
    # The sphere is about the middle of the box, and the log is from the target's centre of mass.
    turn = Rotation.from_quat(np.array(f.log["target_quaternion"])[going_in], scalar_first=True)
    middle = turn.apply(-np.array(s.target.centre_of_mass_m))
    apart = np.array(f.log["chaser_position_m"])[going_in] - middle
    nearest = np.linalg.norm(apart, axis=1).min()
    inside = max(0.0, s.flight.meeting.keep_out_m - float(nearest))
    record.checks += [
        Check("meeting: inside its keep-out sphere by", inside, 0.0, "m"),
        Check("trigger: off the way in", met["lateral_m"], gates.lateral_m, "m"),
        Check("trigger: misaligned", met["misaligned_deg"], gates.misaligned_deg, "deg"),
        Check("trigger: sideways speed", met["lateral_m_s"], gates.lateral_m_s, "m/s"),
        Check("trigger: turning unmatched", met["mismatch_deg_s"], gates.mismatch_deg_s, "deg/s"),
        Check("cage: touched too soon by", max(0.0, early), 0.0, "s"),
        Check("cage: hooks not behind the target", float(f.unhooked_at_end), 0.0, ""),
        Check("arms: peak load", f.peak_load_n, gates.peak_load_n, "N"),
        Check("free: momentum against the tide", f.books.linear, MOMENTUM_TOL * exchanged, "N s"),
        Check("free: angular momentum against the tide", f.books.angular,
              MOMENTUM_TOL * exchanged * arm, "N m s"),
    ]  # fmt: skip
    if f.held is None or f.stopper is None or half is None:
        record.outcome = "held_askew" if f.askew else "escaped"
        return record

    (at, turn), (at_half, turn_half) = f.target_from_chaser(), half.target_from_chaser()
    twisted = math.degrees(float(np.linalg.norm(turn_between(turn, turn_half))))
    apart = turn_between(matrix(f.chaser.quaternion), matrix(half.chaser.quaternion))
    rate = f.pair_rate_deg_s()
    record.results |= dict(
        held_s=f.held_s,
        stopped_from_deg_s=math.degrees(f.stopper.lasts_s * f.stopper._slowing),
        worst_pair_error_deg=f.worst_pair_deg,
        end_turning_deg_s=rate,
        slipped_m=f.held.slip_m,
        pair_impulse_n_s=f.used_joined_n_s,
    )
    record.checks += [
        Check("held: speed left between the two", f.held_speed_m_s, HELD_SPEED_TOL_M_S, "m/s"),
        Check("held: turning left between the two", f.held_rate_deg_s, HELD_RATE_TOL_DEG_S,
              "deg/s"),
        Check("grip: worst slip", f.held.slip_m, SLIP_TOL_M, "m"),
        Check("grip: worst twist", f.held.slip_deg, SLIP_TOL_DEG, "deg"),
        Check("pair: worst attitude error", f.worst_pair_deg, gates.pair_attitude_deg, "deg"),
        Check("pair: turning at the end", rate, END_RATE_TOL_DEG_S, "deg/s"),
        Check("half step: first touch comes sooner or later",
              abs(half.touched_s - f.touched_s), HALF_STEP_TIME_TOL_S, "s"),
        Check("half step: the target is held elsewhere", float(np.linalg.norm(at - at_half)),
              HALF_STEP_POSITION_TOL_M, "m"),
        Check("half step: the target is held turned", twisted, HALF_STEP_ATTITUDE_TOL_DEG, "deg"),
        Check("half step: the pair ends turned", math.degrees(float(np.linalg.norm(apart))),
              HALF_STEP_ATTITUDE_TOL_DEG, "deg"),
    ]  # fmt: skip
    if f.lost or not f.caged():
        record.outcome = "escaped"
    elif f.held.slip_m > SLIP_TOL_M or f.held.slip_deg > SLIP_TOL_DEG:
        record.outcome = "slipped"
    elif f.held_speed_m_s > HELD_SPEED_TOL_M_S or f.held_rate_deg_s > HELD_RATE_TOL_DEG_S:
        record.outcome = "not_held"
    elif f.worst_pair_deg > gates.pair_attitude_deg or rate > END_RATE_TOL_DEG_S:
        record.outcome = "lost_attitude"
    else:
        record.outcome, record.achieved = "captured", True
    return record


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, PLAN, TRUTH, grid, plt

    log = {k: np.array(v) for k, v in record.telemetry.items()}
    s = record.scenario
    assert isinstance(s, Scenario)
    began = record.results.get("enclosing_starts_s", float(log["time_s"][-1]))
    t = log["time_s"] - began
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{s.name} | {record.outcome}")
    r = log["chaser_position_m"]
    axes[0, 0].plot(r[:, 0], -r[:, 2], color=TRUTH, label="above, along the way")
    axes[0, 0].plot(r[:, 0], r[:, 1], color=PLAN, label="across, along the way")
    axes[0, 0].plot(0, 0, "s", color=LIMIT)
    axes[0, 0].set(title="Path round the target", xlabel="ahead, m", ylabel="m")
    axes[0, 0].legend()
    axes[0, 1].plot(t, log["gap_m"], color=TRUTH)
    axes[0, 1].axhline(s.flight.trigger_m, ls="--", color=LIMIT)
    axes[0, 1].set(title="Deck to target", ylabel="m")
    axes[0, 2].plot(t, log["turning_deg_s"], color=TRUTH, label="chaser")
    axes[0, 2].plot(t, log["mismatch_deg_s"], color=PLAN, label="target from chaser")
    axes[0, 2].set(title="Turning", ylabel="deg/s")
    axes[0, 2].legend()
    near = t > -10
    axes[1, 0].plot(t[near], log["arm_deg"][near])
    axes[1, 0].set(title="Arm joints", ylabel="deg")
    axes[1, 1].plot(t[near], log["arm_load_n"][near], color=TRUTH, lw=0.8)
    axes[1, 1].plot(t[near], log["deck_load_n"][near], color=PLAN, lw=0.8)
    axes[1, 1].set(title="Pressing on the target: arms, and deck (dashed colour)", ylabel="N")
    axes[1, 2].plot(t, log["propellant_used_kg"], color=TRUTH)
    axes[1, 2].set(title="Propellant used", ylabel="kg")
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


ABOUT = About(
    goal="Catch a tumbling craft that was not built to be caught: match its turning, close "
    "arms round it so that it cannot leave, grip it, and bring the pair to rest.",
    equations=(
        Equation(
            "dynamics",
            "Each craft",
            r"\ddot r = -\frac{\mu\, r}{\lVert r \rVert^3} + \frac{F_u + F_{\text{contact}}}{m}",
            (r"\mu",),
        ),
        Equation(
            "dynamics",
            "Target",
            r"I\,\dot\omega = -\omega \times I\,\omega + \tau_{\text{contact}}",
            (r"I",),
        ),
        Equation("dynamics", "Grip", r"\lVert F_t \rVert \le \mu_f\, F_n", (r"\mu_f",)),
        Equation(
            "control", "Position", r"a = \omega_c^2\, e + 2\,\omega_c\, \dot e", (r"\omega_c",)
        ),
        Equation(
            "control",
            "Attitude",
            r"\dot\omega = \omega_a^2\, \theta + 2\,\omega_a\, \dot\theta",
            (r"\omega_a",),
        ),
        Equation(
            "control",
            "Arms start to close",
            r"d \le d_t, \quad \lVert r_{yz} \rVert \le b",
            (
                r"d_t",
                r"b",
            ),
        ),
        Equation(
            "control",
            "Slowing the pair",
            r"\lVert \dot\omega_{\text{ref}} \rVert = \gamma",
            (r"\gamma",),
        ),
        Equation(
            "limits", "Each thruster", r"T_i \in \{0,\, T_{\text{jet}}\}", (r"T_{\text{jet}}",)
        ),
        Equation(
            "limits", "Each pulse", r"t_{\text{on}} \in \{0,\, \tau,\, 2\tau,\, \dots\}", (r"\tau",)
        ),
        Equation(
            "limits",
            "Keep out until lined up",
            r"\lVert r \rVert \ge r_{\text{out}}",
            (r"r_{\text{out}}",),
        ),
        Equation("start", "Orbit", r"\lVert r(0) \rVert = a_0", (r"a_0",)),
        Equation("start", "Apart", r"r_c(0) - r_t(0) = h_0", (r"h_0",)),
        Equation("start", "Tumble", r"\omega(0) = \omega_0", (r"\omega_0",)),
        Equation(
            "succeeds",
            "Sideways offset",
            r"\lVert r_{yz} \rVert \le r_{\text{max}}",
            (r"r_{\text{max}}",),
        ),
        Equation(
            "succeeds",
            "Sideways speed",
            r"\lVert v_{yz} \rVert \le u_{\text{max}}",
            (r"u_{\text{max}}",),
        ),
        Equation(
            "succeeds", "Misaligned", r"\alpha \le \alpha_{\text{max}}", (r"\alpha_{\text{max}}",)
        ),
        Equation(
            "succeeds",
            "Turning unmatched",
            r"\lVert \Delta\omega \rVert \le \delta_{\text{max}}",
            (r"\delta_{\text{max}}",),
        ),
        Equation("succeeds", "Load from each arm", r"F_n \le F_{\text{max}}", (r"F_{\text{max}}",)),
        Equation("succeeds", "Hooks behind the target", r"x_{\text{hook}} < x_{\text{far face}}"),
        Equation(
            "succeeds",
            "Pair's attitude",
            r"\Theta \le \Theta_{\text{max}}",
            (r"\Theta_{\text{max}}",),
        ),
    ),
    symbols=(
        Symbol(r"\mu", "The planet's pull", "scenario.orbit.mu_m3_s2"),
        Symbol(r"a_0", "Radius of the orbit", "scenario.orbit.radius_m"),
        Symbol(r"h_0", "Starting place, from the target", "scenario.flight.hold_m"),
        Symbol(r"\omega_0", "Tumble", "scenario.target.tumble_deg_s"),
        Symbol(r"I", "Target inertia", "scenario.target.inertia_kg_m2"),
        Symbol(r"\mu_f", "Friction", "scenario.chaser.friction"),
        Symbol(r"T_{\text{jet}}", "Each thruster", "scenario.chaser.thrusters.thrust_n"),
        Symbol(r"\tau", "Shortest pulse", "scenario.chaser.thrusters.tick_ms"),
        Symbol(r"\omega_c", "Position bandwidth", "scenario.flight.bandwidth_rad_s"),
        Symbol(r"\omega_a", "Attitude bandwidth", "scenario.flight.attitude_bandwidth_rad_s"),
        Symbol(r"r_{\text{out}}", "Keep-out radius", "scenario.flight.meeting.keep_out_m"),
        Symbol(r"d_t", "Gap when the arms start", "scenario.flight.trigger_m"),
        Symbol(r"b", "Most offset when the arms start", "scenario.flight.envelope_m"),
        Symbol(r"\gamma", "Slowing", "scenario.stop.slowing_deg_s2"),
        Symbol(r"r_{\text{max}}", "Most sideways offset", "scenario.gates.lateral_m"),
        Symbol(r"u_{\text{max}}", "Most sideways speed", "scenario.gates.lateral_m_s"),
        Symbol(r"\alpha_{\text{max}}", "Most misaligned", "scenario.gates.misaligned_deg"),
        Symbol(r"\delta_{\text{max}}", "Most turning unmatched", "scenario.gates.mismatch_deg_s"),
        Symbol(r"F_{\text{max}}", "Most load", "scenario.gates.peak_load_n"),
        Symbol(
            r"\Theta_{\text{max}}",
            "Most attitude error of the pair",
            "scenario.gates.pair_attitude_deg",
        ),
    ),
    evidence=(
        "No flight has done this, so nothing is compared with one",
        "Momentum, against the tide and the thrusters added up apart from the simulator",
        "The same orders flown at half the time step",
    ),
    craft=("chaser", "target"),
)

PROBLEM = Problem("orbital_capture", Scenario, execute, plot, ABOUT)
