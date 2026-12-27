"""Docking in orbit: from a hold hundreds of metres away to one joined stack.

Both craft are free bodies falling round a planet, in one scene from start to finish. The chaser is
steered by pulsed thrusters alone. Its soft-capture ring meets the target's port, latches if the two
meet inside the capture limits, brings the two to rest on its own springs, and draws them together
until hooks close. One of them may then steer the pair.
"""

from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial.transform import Rotation
from talaria_basilisk import BASILISK_COMMIT, Scene
from talaria_contracts import ICRF, NS_PER_S, RigidTruth

from ..config import Finite, NonNegative, Positive, Vec3
from ..control import ideal_rigid_navigation, lvlh
from ..proximity import (
    PAIR_STAGES,
    AttitudeHold,
    Flight,
    PairFlight,
    PairPilot,
    Pilot,
    Solid,
    TargetHold,
)
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..thrusters import Allocator, Thrusters
from ..turning import cross, matrix
from ..verification import Check
from .docking import (
    CONTACT_TIME_S,
    MOMENTUM_TOL,
    PLATE_M,
    REST_SPEED_TOL_M_S,
    SLIP_TOL_DEG,
    SLIP_TOL_M,
    Limits,
    Relative,
    capture_checks,
    relative,
)

Vector = NDArray[np.float64]

NEAR_M = 1.0  # between docking planes: from here every step is watched for contact
CLOSED_M = 2e-3  # a ring this close to fully drawn back lets the hooks reach,
STILL_M_S = 1e-4  # once the two hardly move
HALF_STEP_POSITION_TOL_M = 5e-3
HALF_STEP_TIME_TOL_S = 0.05
HALF_STEP_ATTITUDE_TOL_DEG = 0.5
END_RATE_TOL_DEG_S = 0.01
PAIR_TICKS = 4  # once hooked, the flight is looked at at least this often
PHASE_AT_REST = "coming_to_rest"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Orbit(_Model):
    """A circle, about a planet that is a point mass."""

    mu_m3_s2: Positive
    radius_m: Positive


class Chaser(_Model):
    """Its nose, and its docking axis, point along x."""

    visual: Literal["crew_dragon", "orion"] | None = None  # how to draw it; the dynamics ignore it
    mass_kg: Positive
    inertia_kg_m2: tuple[Positive, Positive, Positive]
    port_m: Positive  # from the centre of mass forward to the docking plane
    thrusters: Thrusters


class Target(_Model):
    """Its port faces its own x axis. It is held level: x along the orbit, z towards the planet."""

    visual: Literal["iss", "starship"] | None = None
    mass_kg: Positive
    inertia_kg_m2: tuple[Positive, Positive, Positive]
    # Off the diagonal of the same matrix: xy, xz, yz.
    cross_inertia_kg_m2: Vec3 = (0.0, 0.0, 0.0)
    port_m: Vec3  # from the centre of mass
    attitude_hold: AttitudeHold
    # With these it holds itself by pulses, and lets go from contact until the hooks have closed.
    thrusters: Thrusters | None = None
    start_rate_deg_s: Vec3 = (0.0, 0.0, 0.0)  # at the start, beyond its turning with the orbit

    @property
    def inertia(self) -> Vector:
        (x, y, z), (xy, xz, yz) = self.inertia_kg_m2, self.cross_inertia_kg_m2
        return np.array([[x, xy, xz], [xy, y, yz], [xz, yz, z]])

    @model_validator(mode="after")
    def _is_a_body(self) -> Self:
        a, b, c = np.linalg.eigvalsh(self.inertia)
        if a <= 0 or a + b < c:
            raise ValueError("no solid body has this inertia")
        if (self.thrusters is None) == (self.attitude_hold.max_torque_n_m is None):
            raise ValueError("the target is held by thrusters, or by at most max_torque_n_m")
        return self


class HookLimits(_Model):
    """What the closed hooks may carry. Defaults: the docking standard, revision F, table 3.3.2.1-2,
    case 1, for a large craft that holds the attitude of the pair."""

    axial_n: Positive = 5000.0
    shear_n: Positive = 5000.0
    torsion_n_m: Positive = 15_000.0
    bending_n_m: Positive = 65_300.0


class Mechanism(_Model):
    """The soft-capture ring on the chaser: a plate on springs and dampers that give every way."""

    ring_radius_m: Positive = 0.6
    ring_mass_kg: Positive = 50.0
    ring_inertia_kg_m2: Positive = 500.0  # with what its actuators' gearing adds
    travel_m: Positive  # how far ahead of the docking plane it waits
    stiffness_n_m: Positive
    damping_n_s_m: NonNegative
    tilt_stiffness_n_m_rad: Positive
    tilt_damping_n_m_s_rad: NonNegative
    settle_s: Positive  # after capture, before the ring is drawn back
    retracted_s: Positive  # after capture, when it is fully back
    peak_load_n: Positive  # it may not pass more than this

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.retracted_s <= self.settle_s:
            raise ValueError("retracted_s must be later than settle_s")
        return self


class Truth(_Model):
    step_ms: Annotated[int, Field(gt=0, le=20)] = 20
    contact_step_us: Annotated[int, Field(gt=0, le=10_000)] = 5000
    hooked_s: Positive = 30.0  # flown on after the hooks close
    parted_s: Positive = 30.0  # or after a contact that did not hold
    give_up_s: Positive


class Gates(_Model):
    hold_m: Positive = 0.5  # off its place when a hold ends
    corridor_deg: Positive = 10.0  # either side of the docking axis, on straight lines
    keep_out_m: Positive | None = None  # stay this far from the target until on its docking axis
    range_rms_m: Positive = 5.0
    last_ten_rms_m: Positive = 0.5
    last_ten_s: Positive = 10.0
    pair_attitude_deg: Positive = 5.0  # off, at worst, once hooked
    hooks: HookLimits = HookLimits()


class Reference(_Model):
    """A real flight's readings: seconds before contact, and metres between the docking planes."""

    source: str
    range: tuple[tuple[Finite, NonNegative], ...] = Field(min_length=2)

    @model_validator(mode="after")
    def _comes_closer(self) -> Self:
        before, away = np.array(self.range).T
        if np.any(np.diff(before) >= 0) or np.any(np.diff(away) > 0) or away[0] <= 10:
            raise ValueError("readings must run from beyond 10 m to contact, in order")
        return self


class Scenario(ScenarioBase):
    schema_: Literal["talaria.orbital_docking/1"] = Field(alias="schema")
    frame: Literal["LVLH_ROTATING"]
    orbit: Orbit
    chaser: Chaser
    target: Target
    mechanism: Mechanism
    capture_limits: Limits = Limits()
    flight: Flight
    pair: PairFlight | None = None  # what the two do once hooked
    truth: Truth
    gates: Gates = Gates()
    reference: Reference | None = None

    @model_validator(mode="after")
    def _steps_fit(self) -> Self:
        if self.chaser.thrusters.tick_ms % self.truth.step_ms:
            raise ValueError("a thruster's tick must be a whole number of steps")
        if self.truth.contact_step_us * 2 > CONTACT_TIME_S * 1e6:
            raise ValueError("contact_step_us is too long for the contact model")
        jets, own = self.target.thrusters, self.chaser.thrusters
        if jets and (jets.window_ms, jets.tick_ms) != (own.window_ms, own.tick_ms):
            raise ValueError("both craft's thrusters must keep the same window and tick")
        if self.pair and self.pair.holder == "target" and jets is None:
            raise ValueError("a target without thrusters cannot steer the pair")
        start = np.array(self.flight.phases[0].to_m) + [0.0, *self.flight.aim_error_m]
        if self.reference and float(np.linalg.norm(start)) <= 10:
            raise ValueError("a flight compared with a real one must start beyond 10 m")
        return self


def _numbers(values: Any) -> str:
    return " ".join(repr(float(v)) for v in values)


FACING_BACK = Rotation.from_euler("z", 180, degrees=True)  # docked: noses meet, z axes agree


def _model(s: Scenario, places: dict[str, tuple[Vector, Rotation]]) -> str:
    ring, chaser, target = s.mechanism, s.chaser, s.target
    # The ring is part of the chaser: take it out of the body's mass, centre and inertia.
    m, r = ring.ring_mass_kg, ring.ring_radius_m
    along = chaser.port_m + ring.travel_m - PLATE_M
    mass = chaser.mass_kg - m
    offset = -m * along / mass
    across = m * along**2 + mass * offset**2
    inertia = np.array(chaser.inertia_kg_m2) - ring.ring_inertia_kg_m2 - [0, across, across]
    if mass <= 0 or inertia.min() <= 0:
        raise ValueError("the capture ring is too heavy for its chaser")

    def pose(name: str) -> str:
        at, turn = places[name]
        return f'pos="{_numbers(at)}" quat="{_numbers(turn.as_quat(scalar_first=True))}"'

    disc = f'type="cylinder" size="{r!r} {PLATE_M!r}" euler="0 {math.pi / 2!r} 0"'
    i = target.inertia
    full = _numbers([i[0, 0], i[1, 1], i[2, 2], i[0, 1], i[0, 2], i[1, 2]])
    port = np.array(target.port_m) - [PLATE_M, 0, 0]
    k, c = ring.stiffness_n_m, ring.damping_n_s_m
    spring = f'type="slide" stiffness="{k!r}" damping="{c!r}"'
    return f"""<mujoco><compiler angle="radian"/>
<option tolerance="1e-14" iterations="200"/>
<default><geom solref="{CONTACT_TIME_S!r} 1" friction="0.2 0.005 0.0001"/></default>
<worldbody>
  <body name="target" {pose("target")}><freejoint/>
    <inertial pos="0 0 0" mass="{target.mass_kg!r}" fullinertia="{full}"/>
    <site name="hold"/>
    <geom {disc} pos="{_numbers(port)}" mass="0"/>
  </body>
  <body name="chaser" {pose("chaser")}><freejoint/>
    <inertial pos="{offset!r} 0 0" mass="{mass!r}" diaginertia="{_numbers(inertia)}"/>
    <site name="thrusters"/>
    <body name="ring" pos="{along!r} 0 0">
      <joint name="stroke" axis="-1 0 0" range="{-ring.travel_m!r} {ring.travel_m!r}"
        limited="true" {spring}/>
      <joint name="slide_y" axis="0 1 0" {spring}/>
      <joint name="slide_z" axis="0 0 1" {spring}/>
      <joint name="tilt" type="ball" stiffness="{ring.tilt_stiffness_n_m_rad!r}"
        damping="{ring.tilt_damping_n_m_s_rad!r}"/>
      <inertial pos="0 0 0" mass="{m!r}" diaginertia="{_numbers([ring.ring_inertia_kg_m2] * 3)}"/>
      <geom {disc} mass="0"/>
    </body>
  </body>
</worldbody>
<equality>
  <weld name="latch" body1="ring" body2="target" active="false"/>
  <weld name="hooks" body1="chaser" body2="target" active="false"/>
</equality></mujoco>"""


def _on(ticks: tuple[int, ...], n: int, tick: int) -> Vector:
    """Which thrusters are on. Pulses sit mid-window, so that the speed seen at each window's end is
    the average one."""
    return np.array([(n - k) // 2 <= tick < (n - k) // 2 + k for k in ticks], dtype=float)


def _runs(ticks: tuple[int, ...], n: int) -> list[tuple[Vector, int]]:
    """A window as stretches in which no thruster starts or stops, and how many ticks each lasts."""
    out: list[tuple[Vector, int]] = []
    for on in (_on(ticks, n, tick) for tick in range(n)):
        if out and np.array_equal(on, out[-1][0]):
            out[-1] = on, out[-1][1] + 1
        else:
            out.append((on, 1))
    return out


def _attitude(state: RigidTruth) -> Rotation:
    return Rotation.from_quat(state.quaternion, scalar_first=True)


class _Grip:
    """How far two bodies have moved against each other since a latch closed between them."""

    def __init__(self, scene: Scene, one: str, other: str):
        self._scene, self._names = scene, (one, other)
        self._at, self._turn = self._now()
        self.slip_m = self.slip_deg = 0.0

    def _now(self) -> tuple[Vector, Vector]:
        a, b = (self._scene.body(n) for n in self._names)
        axes = matrix(b.quaternion)
        return (np.array(a.position_m) - b.position_m) @ axes, axes.T @ matrix(a.quaternion)

    def watch(self) -> None:
        at, turn = self._now()
        self.slip_m = max(self.slip_m, float(np.linalg.norm(at - self._at)))
        # The lopsided part of a rotation matrix holds the sine of its angle, its trace the cosine.
        off = turn @ self._turn.T
        sine = math.hypot(off[2, 1] - off[1, 2], off[0, 2] - off[2, 0], off[1, 0] - off[0, 1]) / 2
        twist = math.degrees(math.atan2(sine, (float(np.trace(off)) - 1) / 2))
        self.slip_deg = max(self.slip_deg, twist)


class _Falls(Protocol):
    """A flight that a set of books can be kept on."""

    scene: Scene

    def outside(self) -> tuple[Vector, Vector]:
        """The force from outside on all that flies, and its torque about the origin."""
        ...


class _Books:
    """What momentum the two should have, from where they were and what pulled on them.

    The scene falls with its origin, so what is left is the tide: the planet's pull on each body
    less its pull on the origin. This adds up that and the target's own torque without the scene.
    """

    def __init__(self, flown: _Falls):
        self._f, self._before = flown, flown.outside()
        t = flown.scene.totals()
        self._p, self._l = np.array(t.momentum_n_s), np.array(t.angular_momentum_n_m_s)
        self._ns = flown.scene.time_ns
        self.linear = self.angular = 0.0

    def renew(self) -> None:
        self._before = self._f.outside()

    def add(self) -> None:
        now, ns = self._f.outside(), self._f.scene.time_ns
        dt = (ns - self._ns) / NS_PER_S
        self._p += dt * (self._before[0] + now[0]) / 2
        self._l += dt * (self._before[1] + now[1]) / 2
        self._before, self._ns = now, ns
        t = self._f.scene.totals()
        self.linear = max(self.linear, float(np.linalg.norm(t.momentum_n_s - self._p)))
        off = float(np.linalg.norm(t.angular_momentum_n_m_s - self._l))
        self.angular = max(self.angular, off)


class _Hooks:
    """What passes between two hooked craft, from how the target moves: whatever its own thrusters
    and the planet do not explain came through the hooks. On the chaser, in the target's axes."""

    def __init__(self, flown: _Flown):
        self._f, self._before = flown, self._now(flown)
        self._pushed, self._turned, self._span_s = np.zeros(3), np.zeros(3), 0.0
        self.peak = dict.fromkeys(HookLimits.model_fields, 0.0)

    @staticmethod
    def _now(f: _Flown) -> tuple[int, Vector, Vector]:
        body = f.scene.body("target")
        spin = matrix(f.target.quaternion) @ (f.s.target.inertia @ f.target.omega_rad_s)
        return f.scene.time_ns, f.s.target.mass_kg * np.array(body.velocity_m_s), spin

    def add(self) -> None:
        f, (then, p, spin) = self._f, self._before
        self._before = now, p_now, spin_now = self._now(f)
        dt, turn = (now - then) / NS_PER_S, matrix(f.target.quaternion)
        push, twist = f.wrench("target")
        force = (p_now - p) / dt - turn @ push - f.tide(f.s.target.mass_kg, f.target)
        torque = (spin_now - spin) / dt - turn @ twist
        arm = turn @ f.s.target.port_m
        load = -np.array([force, torque - cross(arm, force)]) @ turn
        self._pushed, self._turned = self._pushed + load[0] * dt, self._turned + load[1] * dt
        self._span_s += dt
        (fx, *fyz), (mx, *myz) = load
        for key, size in zip(
            self.peak, (abs(fx), math.hypot(*fyz), abs(mx), math.hypot(*myz)), strict=True
        ):
            self.peak[key] = max(self.peak[key], float(size))

    def average(self) -> tuple[Vector, Vector]:
        """Since the last time of asking. Thrusters pulse, so one moment says little."""
        span = self._span_s or 1.0
        out = self._pushed / span, self._turned / span
        self._pushed, self._turned, self._span_s = np.zeros(3), np.zeros(3), 0.0
        return out


class _Flown:
    """One flight at one choice of steps. Given another's orders it repeats them blindly: rounding a
    pulse the other way would make it a different flight."""

    def __init__(self, s: Scenario, finer: int = 1, repeat: _Flown | None = None):
        self.s, self._finer = s, finer
        self._repeat = repeat.orders if repeat else None
        self.orders: list[tuple[tuple[int, ...], Vector]] = []
        self.log: dict[str, list[Any]] = {}
        self._jets, chaser = s.chaser.thrusters, s.chaser
        self._wrenches = {"chaser": self._jets.wrenches}
        other = s.target.thrusters
        if other is not None:
            self._wrenches["target"] = other.wrenches
            self._hold_with = Allocator(other)
        self._n = len(self._jets.layout)  # of the chaser's thrusters: the target's come after them
        self._all = self._n + (len(other.layout) if other else 0)
        self.impulse_n_s = self.target_impulse_n_s = 0.0
        self.used_joined_n_s = 0.0
        self._fired_s = np.zeros(self._all)  # since the last row
        self._on: Vector | None = None
        self._row_ns = 0
        self.meeting: Relative | None = None
        self.contact_s = 0.0
        self.latched: _Grip | None = None
        self.hooked: _Grip | None = None
        self.hooked_s = 0.0
        self.books: _Books | None = None
        self.peak_load_n = self.peak_stroke_m = 0.0
        self.holds_end_off_m: dict[str, float] = {}
        self.leaves_corridor_deg = 0.0
        self.closest_early_m = math.inf
        self.pair: PairPilot | None = None
        self.hooks: _Hooks | None = None
        self.worst_pair_deg = 0.0

        orbit, port = s.orbit, np.array(s.target.port_m)
        self.pilot = Pilot(
            s.flight, chaser.thrusters, np.array(chaser.inertia_kg_m2), chaser.port_m,
            port, orbit.mu_m3_s2,
        )  # fmt: skip
        self._hold = TargetHold(s.target.attitude_hold, s.target.inertia, Rotation.identity())
        self._torque = np.zeros(3)
        # The orbit lies in ICRF's X-Y plane, and the origin falls where the target begins.
        speed = math.sqrt(orbit.mu_m3_s2 / orbit.radius_m)
        r, v = np.array([orbit.radius_m, 0.0, 0.0]), np.array([0.0, speed, 0.0])
        axes, turning = lvlh(r, v)
        at, facing = self.pilot.begin(Rotation.identity())
        level = Rotation.from_matrix(axes.T)
        places = {"target": (np.zeros(3), level), "chaser": (axes.T @ at, level * facing)}
        self.scene = Scene.in_orbit(
            _model(s, places), orbit=(orbit.mu_m3_s2, r.tolist(), v.tolist()),
            step_ns=s.truth.contact_step_us * 1000 // finer, sites=["thrusters", "hold"],
            motors=["stroke"],
        )  # fmt: skip
        for name, (place, turn) in places.items():
            moving, spin = np.cross(turning, place), turn.inv().apply(turning)
            if name == "target":
                spin = spin + np.radians(s.target.start_rate_deg_s)
            self.scene.set_velocity(name, moving.tolist(), spin.tolist())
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
        self.stroke_m = self.scene.joint("stroke")

    def port(self) -> RigidTruth:
        """The target's docking plane, as a body whose x points the way the chaser flies:
        `FACING_BACK`, half a turn about z."""
        t, arm = self.target, np.array(self.s.target.port_m)
        axes, (w, x, y, z), (p, q, r) = matrix(t.quaternion), t.quaternion, t.omega_rad_s
        swept = axes @ cross(t.omega_rad_s, arm)
        return RigidTruth(
            t.time_ns, t.position_m + axes @ arm, t.velocity_m_s + swept,
            np.array([-z, y, -x, w]), np.array([-p, -q, r]),
            t.mass_kg, ICRF,
        )  # fmt: skip

    def seen(self) -> Relative:
        """Docking plane to docking plane."""
        return relative(self.chaser, self.port(), self.s.chaser.port_m, 0.0)

    def ring(self) -> Relative:
        """The ring's face to the target's plane, as they are before they touch."""
        reach = self.s.chaser.port_m + self.s.mechanism.travel_m - self.stroke_m
        return relative(self.chaser, self.port(), reach, 0.0)

    def in_lvlh(self) -> tuple[Vector, Vector, Rotation, Rotation]:
        """The chaser among the target's LVLH axes, then how each is turned from them."""
        axes, turning = lvlh(self.target.position_m, self.target.velocity_m_s)
        apart = self.chaser.position_m - self.target.position_m
        v = self.chaser.velocity_m_s - self.target.velocity_m_s - np.cross(turning, apart)
        to = Rotation.from_matrix(axes)
        return axes @ apart, axes @ v, to * _attitude(self.chaser), to * _attitude(self.target)

    def wrench(self, craft: str) -> tuple[Vector, Vector]:
        """What its own thrusters, or gyroscopes, do to a craft now, in its axes."""
        torque = self._torque if craft == "target" else np.zeros(3)
        if self._on is None or craft not in self._wrenches:
            return np.zeros(3), torque
        on = self._on[: self._n] if craft == "chaser" else self._on[self._n :]
        whole = self._wrenches[craft] @ on
        return whole[:3], torque + whole[3:]

    def tide(self, mass_kg: float, craft: RigidTruth) -> Vector:
        """The planet's pull on a craft less its pull on the origin."""
        origin, r, mu = self._origin[0], craft.position_m, self.s.orbit.mu_m3_s2
        here, there = (at / float(np.linalg.norm(at)) ** 3 for at in (origin, r))
        return np.asarray(mass_kg * mu * (here - there))

    def outside(self) -> tuple[Vector, Vector]:
        """The force on both of the tide and their thrusters, and the torque about the origin of
        those and the target's hold."""
        s, m = self.s, self.s.mechanism.ring_mass_kg
        mu, origin = s.orbit.mu_m3_s2, self._origin[0]
        ring = np.array(self.scene.body("ring").position_m)
        whole = self.chaser.position_m - origin
        turns = matrix(self.chaser.quaternion), matrix(self.target.quaternion)
        nose = turns[0][:, 0]
        rest = s.chaser.mass_kg - m
        along = s.chaser.port_m + s.mechanism.travel_m - PLATE_M
        parts = (
            (m, ring),
            (rest, whole - nose * m * along / rest),
            (s.target.mass_kg, self.target.position_m - origin),
        )
        here = origin / np.linalg.norm(origin) ** 3
        force, torque = np.zeros(3), np.zeros(3)
        for name, craft, turn in zip(
            ("chaser", "target"), (self.chaser, self.target), turns, strict=True
        ):
            push, twist = (turn @ v for v in self.wrench(name))
            force = force + push
            torque = torque + twist + cross(craft.position_m - origin, push)
        for mass, at in parts:
            r = origin + at
            pull: Vector = mass * mu * (here - r / float(np.linalg.norm(r)) ** 3)
            force, torque = force + pull, torque + cross(at, pull)
        return np.asarray(force), np.asarray(torque)

    # The flight.

    def chaser_from_target(self) -> Vector:
        """In the target's axes, which is how the two are joined."""
        apart = self.chaser.position_m - self.target.position_m
        return np.asarray(_attitude(self.target).inv().apply(apart))

    def _order(self) -> tuple[tuple[int, ...], Vector]:
        if self._repeat is not None:
            return self._repeat[min(len(self.orders), len(self._repeat) - 1)]
        own, other = ideal_rigid_navigation(self.chaser), ideal_rigid_navigation(self.target)
        if self.pair is not None:
            assert self.s.pair is not None
            ticks, none = self.pair.command(own, other), np.zeros(3)
            if self.s.pair.holder == "chaser":
                return ticks + (0,) * (self._all - self._n), none
            return (0,) * self._n + ticks, none
        touched = self.meeting is not None
        ticks, torque = self.pilot.command(own, other, touched), self._hold.torque(other)
        if self.s.target.thrusters is None:
            return ticks, torque
        if touched:  # or what is left of these would fire if the hooks closed within the window
            return (0,) * self._all, np.zeros(3)
        window_s = self._jets.window_ms / 1000
        return ticks + self._hold_with.ticks(np.zeros(3), window_s * torque), np.zeros(3)

    def _fly(self) -> None:
        s, scene, jets = self.s, self.scene, self._jets
        tick_ns, n = jets.tick_ms * 1_000_000, jets.ticks
        coarse_ns = s.truth.step_ms * 1_000_000 // self._finer
        fine_ns = s.truth.contact_step_us * 1000 // self._finer
        self._end_ns = round(s.truth.give_up_s * NS_PER_S)
        window = 0
        self._note()
        while scene.time_ns < self._end_ns:
            ticks, self._torque = order = self._order()
            self.orders.append(order)
            if self._repeat is None:
                self._watch_flight()
            if s.target.thrusters is None:
                scene.push("hold", [0.0, 0.0, 0.0], self._torque.tolist())
            if self.books is not None:
                self.books.renew()  # the target's torque has just jumped
            if self.pair_flies:
                self._fly_pair(ticks, 2 * fine_ns)
                window += 1
                if window % 4 == 0 or self._brisk():
                    self._note()
                continue
            near = self.meeting is not None or float(self.seen().range_m) < NEAR_M
            until = scene.time_ns
            if not near:  # nothing to watch, so only stop where a thruster starts or stops
                scene.set_step(coarse_ns)
                for on, count in _runs(ticks, n):
                    self._fire(on)
                    until += count * tick_ns
                    self._count(on, until - scene.time_ns)
                    scene.advance(until)
            for tick in range(n if near else 0):
                self._pull_back()
                self._fire(on := _on(ticks, n, tick))
                until += tick_ns
                # Once the ring is still, twice the step does: the latch needs no less.
                step_ns = (2 if self._pulling() else 1) * fine_ns
                scene.set_step(step_ns)
                while scene.time_ns < until:
                    began = scene.time_ns
                    scene.advance(min(began + step_ns, until))
                    if self.meeting is None:
                        self._count(on, scene.time_ns - began)
                    self._feel()
                if self.meeting is not None and self._due(tick):
                    self._note()
            self.look()
            window += 1
            if self.meeting is None and (near or window % 4 == 0 or self._late()):
                self._note()
        if scene.time_ns > self._row_ns:
            self._note()

    @property
    def pair_flies(self) -> bool:
        return self.s.pair is not None and self.hooked is not None

    def _fly_pair(self, ticks: tuple[int, ...], step_ns: int) -> None:
        """One window, joined. Nothing is left to meet, so look less often."""
        scene, tick_ns = self.scene, self._jets.tick_ms * 1_000_000
        scene.set_step(step_ns)
        until = scene.time_ns
        for on, count in _runs(ticks, self._jets.ticks):
            self._fire(on)
            until += count * tick_ns
            while scene.time_ns < until:
                began = scene.time_ns
                scene.advance(min(began + PAIR_TICKS * tick_ns, until))
                self._count(on, scene.time_ns - began)
                self._feel()

    def _brisk(self) -> bool:
        assert self.pair is not None or self._repeat is not None
        t, starts = self.scene.time_ns / NS_PER_S, self.pair.starts if self.pair else {}
        return any(0 <= t - at < 5 for at in starts.values())

    def pair_error_deg(self) -> float:
        """How far the pair is from the attitude it should have."""
        if self.pair is None:
            return 0.0
        return math.degrees(
            float(np.linalg.norm(self.pair.error(ideal_rigid_navigation(self.target))))
        )

    def pair_rate_deg_s(self) -> float:
        """How fast it turns against the target's LVLH axes."""
        _, turning = lvlh(self.target.position_m, self.target.velocity_m_s)
        spin = self.target.omega_rad_s - _attitude(self.target).inv().apply(turning)
        return math.degrees(float(np.linalg.norm(spin)))

    @property
    def phases(self) -> list[str]:
        return self.pilot.names + ([PHASE_AT_REST, *PAIR_STAGES] if self.s.pair else [])

    def phase(self) -> int:
        first = len(self.pilot.names)
        if self.s.pair is None or self.meeting is None:
            return self.pilot.phase
        t = self.scene.time_ns / NS_PER_S
        return first if self.pair is None else first + 1 + self.pair.stage(t)

    def _late(self) -> bool:
        return self.pilot.phase == len(self.pilot.names) - 1

    def _due(self, tick: int) -> bool:
        """After contact: rows every tenth of a second at first, then every second."""
        t = self.scene.time_ns / NS_PER_S
        brisk = t - self.contact_s < 15 or (self.hooked is not None and t - self.hooked_s < 3)
        return (
            tick % 5 == 4 if brisk else tick == self._jets.ticks - 1 and len(self.orders) % 2 == 0
        )

    def _fire(self, on: Vector) -> None:
        # From contact on nothing fires, unless the two then fly on as a pair.
        on = on if self.meeting is None or self.pair_flies else np.zeros_like(on)
        if self._on is not None and np.array_equal(on, self._on):
            return
        self._on, wrench = on, self._wrenches["chaser"] @ on[: self._n]
        self.scene.push("thrusters", wrench[:3].tolist(), wrench[3:].tolist())
        if "target" in self._wrenches:
            wrench = self._wrenches["target"] @ on[self._n :]
            self.scene.push("hold", wrench[:3].tolist(), wrench[3:].tolist())
        if self.books is not None:
            self.books.renew()

    def _count(self, on: Vector, ns: int) -> None:
        self._fired_s += on * ns / NS_PER_S
        given = float(on[: self._n].sum()) * self._jets.thrust_n * ns / NS_PER_S
        self.impulse_n_s += given
        if self.s.target.thrusters is not None:
            other = float(on[self._n :].sum()) * self.s.target.thrusters.thrust_n * ns / NS_PER_S
            self.target_impulse_n_s += other
            given += other
        if self.hooked is not None:
            self.used_joined_n_s += given

    def _feel(self) -> None:
        """Every step near the port: did they touch, and what passes between them?"""
        scene, before = self.scene, None
        if self.meeting is None:
            before = self.ring()
        self.look()
        if self.meeting is None:
            if not scene.totals().contacts:
                return
            # How they met is how they were a step ago: contact has already slowed them.
            self.meeting = before
            assert before is not None
            self.contact_s = scene.time_ns / NS_PER_S
            self._fire(np.zeros(self._all))  # a switch in the ring cuts the thrusters
            self.books = _Books(self)
            wait = self.s.truth.parted_s
            if all(c.passed for c in capture_checks(before, self.s.capture_limits)):
                scene.latch("latch", True)
                self.latched = _Grip(scene, "ring", "target")
                wait = self.s.mechanism.retracted_s + 60
            self._end_ns = scene.time_ns + round(wait * NS_PER_S)
            self._note()
            return
        if self._repeat is not None:
            return  # only where it ends is asked of a repeat
        if self.pair is not None:
            assert self.hooks is not None
            self.hooks.add()
            self.worst_pair_deg = max(self.worst_pair_deg, self.pair_error_deg())
        assert self.books is not None
        self.books.add()
        if self.pair is None:  # after that the hooks carry it
            self.peak_load_n = max(self.peak_load_n, float(np.linalg.norm(self.load())))
        self.peak_stroke_m = max(self.peak_stroke_m, self.stroke_m if not self._pulling() else 0)
        for grip in (self.latched, self.hooked):
            if grip is not None:
                grip.watch()

    def load(self) -> Vector:
        """On the ring from the target, whether it passes by touch or through the latch."""
        t = self.scene.totals()
        return np.asarray(np.array(t.contact_force_n) + t.latch_force_n)

    def _pulling(self) -> bool:
        return (
            self.meeting is not None
            and self.scene.time_ns / NS_PER_S - self.contact_s > self.s.mechanism.settle_s
        )

    def _pull_back(self) -> None:
        """Draw the ring back by moving where its spring rests, and close the hooks at the end."""
        m, scene = self.s.mechanism, self.scene
        if self.latched is None or not self._pulling():
            return
        since = scene.time_ns / NS_PER_S - self.contact_s
        share = min(1.0, (since - m.settle_s) / (m.retracted_s - m.settle_s))
        smooth = share**2 * (3 - 2 * share)
        scene.drive("stroke", m.stiffness_n_m * m.travel_m * smooth)
        if share < 1 or self.hooked is not None or self.stroke_m < m.travel_m - CLOSED_M:
            return
        if abs(self.seen().closing_m_s) < STILL_M_S:
            scene.latch("hooks", True)
            self.hooked, self.hooked_s = _Grip(scene, "chaser", "target"), scene.time_ns / NS_PER_S
            self._end_ns = scene.time_ns + round(self.s.truth.hooked_s * NS_PER_S)
            if self.s.pair is not None:
                self._begin_pair(self.s.pair)

    def _begin_pair(self, flight: PairFlight) -> None:
        s = self.s
        chaser = Solid(
            s.chaser.mass_kg, np.diag(s.chaser.inertia_kg_m2), s.chaser.thrusters,
            s.flight.attitude_bandwidth_rad_s,
        )  # fmt: skip
        target = Solid(
            s.target.mass_kg, s.target.inertia, s.target.thrusters or s.chaser.thrusters,
            s.target.attitude_hold.bandwidth_rad_s,
        )  # fmt: skip
        window_ns = self._jets.window_ms * 1_000_000
        starts_ns = -(-self.scene.time_ns // window_ns) * window_ns  # with the next order
        pair = PairPilot(flight, chaser, target, starts_ns / NS_PER_S)
        self._end_ns = round(pair.ends_s * NS_PER_S)
        if self._repeat is None:
            self.pair, self.hooks = pair, _Hooks(self)

    def _watch_flight(self) -> None:
        """At each order: is the chaser where it may be?"""
        if self.meeting is not None:
            return
        pilot, phases = self.pilot, self.s.flight.phases
        r, _, _, turn = self.in_lvlh()
        phase = phases[pilot.phase]
        if phase.kind == "hold":
            off = r - pilot.reference(self.scene.time_ns / NS_PER_S, turn, 0.0).position_m
            self.holds_end_off_m[phase.name] = float(np.linalg.norm(off))
        if phase.kind == "straight":
            seen = self.seen()
            if self.s.flight.phases[pilot.phase - 1].to_m[1:] == phase.to_m[1:]:
                aside = max(0.0, seen.lateral_m - self.s.capture_limits.lateral_m)
                angle = math.degrees(math.atan2(aside, seen.range_m))
                self.leaves_corridor_deg = max(self.leaves_corridor_deg, angle)
        elif all(p.kind != "straight" for p in phases[: pilot.phase]):
            self.closest_early_m = min(self.closest_early_m, float(np.linalg.norm(r)))

    def _note(self) -> None:
        if self._repeat is not None:
            return
        r, v, chaser, target = self.in_lvlh()
        ns = self.scene.time_ns
        span, seen = (ns - self._row_ns) / NS_PER_S, self.seen()
        share = self._fired_s / span if span else self._fired_s
        ring = self.scene.body("ring")
        turn, port = _attitude(self.chaser).inv(), self.port()
        ring_at = turn.apply(self._origin[0] + ring.position_m - self.chaser.position_m)
        tilt = turn * Rotation.from_quat(ring.quaternion, scalar_first=True)
        nose = _attitude(self.chaser).apply([self.s.chaser.port_m, 0, 0])
        away = float(np.linalg.norm(port.position_m - self.chaser.position_m - nose))
        row: dict[str, Any] = dict(
            time_s=ns / NS_PER_S,
            phase=self.phase(),
            chaser_position_m=r,
            chaser_velocity_m_s=v,
            chaser_quaternion=chaser.as_quat(scalar_first=True, canonical=True),
            chaser_omega_rad_s=self.chaser.omega_rad_s,
            target_quaternion=target.as_quat(scalar_first=True, canonical=True),
            target_omega_rad_s=self.target.omega_rad_s,
            target_icrf_m=self.target.position_m,
            range_m=away,
            lateral_m=seen.lateral_m,
            closing_m_s=self._closing(port, nose, seen),
            misaligned_deg=math.hypot(seen.pitch_yaw_deg, seen.roll_deg),
            ring_m=ring_at,
            ring_tilt_deg=np.degrees(tilt.as_rotvec()),
            stroke_m=self.stroke_m,
            thruster_share=share[: self._n],
            propellant_used_kg=self.impulse_n_s / self._jets.thrust_n * self._jets.flow_kg_s,
            target_torque_n_m=self._torque,
            contact_force_n=self.load(),
            latched=float(self.latched is not None),
            hooked=float(self.hooked is not None),
        )
        if self.s.target.thrusters is not None:
            del row["target_torque_n_m"]
            jets = self.s.target.thrusters
            row |= dict(
                target_thruster_share=share[self._n :],
                target_propellant_used_kg=self.target_impulse_n_s / jets.thrust_n * jets.flow_kg_s,
            )
        if self.s.pair is not None:
            force, moment = self.hooks.average() if self.hooks else (np.zeros(3), np.zeros(3))
            row |= dict(
                pair_error_deg=self.pair_error_deg(), hook_force_n=force, hook_moment_n_m=moment
            )
        for key, value in row.items():
            # To a tenth of a micrometre: enough to draw it, in a third of the space.
            places = 9 if "omega" in key else 7
            self.log.setdefault(key, []).append(np.round(np.asarray(value, float), places).tolist())
        self._fired_s = np.zeros_like(self._fired_s)
        self._row_ns = ns

    def _closing(self, port: RigidTruth, nose: Vector, seen: Relative) -> float:
        """How fast the docking planes near each other, along the line between them."""
        line = port.position_m - self.chaser.position_m - nose
        away = float(np.linalg.norm(line))
        if away < NEAR_M:
            return seen.closing_m_s
        arm = np.array([self.s.chaser.port_m, 0, 0])
        swept = _attitude(self.chaser).apply(np.cross(self.chaser.omega_rad_s, arm))
        return float((self.chaser.velocity_m_s + swept - port.velocity_m_s) @ line) / away


def against_reference(s: Scenario, log: dict[str, list[Any]], contact_s: float) -> Vector:
    """Flown range minus the real one at each of its readings, clocks matched at contact."""
    assert s.reference is not None
    before, real = np.array(s.reference.range).T
    return np.asarray(np.interp(contact_s - before, log["time_s"], log["range_m"]) - real)


def last_ten_metres_s(times: Vector, away: Vector, end_s: float) -> float:
    """From passing 10 m to contact."""
    k = int(np.flatnonzero(away >= 10)[-1])
    return end_s - float(np.interp(-10, -away[k : k + 2], times[k : k + 2]))


def execute(s: Scenario) -> Record:
    f = _Flown(s)
    record = Record(
        "orbital_docking",
        s,
        "never_met",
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
                "two free rigid bodies and a ring on springs, as MuJoCo computes, among axes that "
                "fall round a point-mass planet but do not turn",
                "on each body, the planet's pull on it less its pull on the origin",
                "each thruster: full thrust or none, for whole ticks",
            ],
            assumptions=[
                "mass is constant: the propellant burnt is counted but not taken off",
                "thrusters start and stop at once, and their exhaust pushes on nothing",
                "the target is rigid, and holds its attitude with a smooth, limited torque"
                if s.target.thrusters is None
                else "both craft are rigid, and liquid in their tanks does not move",
                "no drag, no uneven gravity, and none that turns a body on its own",
                "ring and target meet as flat plates, without the petals that would centre them",
                "the latch closes the instant a contact inside the limits begins, as they lie",
                "navigation is without error",
            ],
        ),
        telemetry=f.log,
    )
    used = f.impulse_n_s / s.chaser.thrusters.thrust_n * s.chaser.thrusters.flow_kg_s
    record.results = dict(
        propellant_used_kg=used,
        thruster_impulse_n_s=f.impulse_n_s,
        **{f"{name}_starts_s": at for name, at in f.pilot.starts.items()},
    )
    if s.target.thrusters is not None:
        jets = s.target.thrusters
        record.results["target_propellant_used_kg"] = (
            f.target_impulse_n_s / jets.thrust_n * jets.flow_kg_s
        )
    names, gates = f.pilot.names, s.gates
    unflown = [n for n in names if n not in f.pilot.starts]
    record.checks = [Check("guidance: phases never reached", float(len(unflown)), 0.0, "")] + [
        Check(f"hold: {name} ends off its place", off, gates.hold_m, "m")
        for name, off in f.holds_end_off_m.items()
    ]
    record.checks.append(
        Check("corridor: angle off the axis", f.leaves_corridor_deg, gates.corridor_deg, "deg")
    )
    if gates.keep_out_m is not None and math.isfinite(f.closest_early_m):
        inside = max(0.0, gates.keep_out_m - f.closest_early_m)
        record.checks.append(Check("keep-out sphere: entered too soon by", inside, 0.0, "m"))
    if f.meeting is None or f.books is None:
        return record

    met = f.meeting
    record.results |= dict(
        contact_time_s=f.contact_s,
        **{f"contact_{k}": v for k, v in vars(met).items() if k != "range_m"},
        peak_ring_load_n=f.peak_load_n,
        peak_stroke_m=f.peak_stroke_m,
    )
    m1, m2 = s.chaser.mass_kg, s.target.mass_kg
    exchanged = m1 * m2 / (m1 + m2) * abs(met.closing_m_s) + f.used_joined_n_s
    arm = s.chaser.port_m + float(np.linalg.norm(s.target.port_m))
    record.checks += capture_checks(met, s.capture_limits) + [
        Check("free: momentum against the tide", f.books.linear, MOMENTUM_TOL * exchanged, "N s"),
        Check(
            "free: angular momentum against the tide",
            f.books.angular,
            MOMENTUM_TOL * exchanged * arm,
            "N m s",
        ),
        Check("ring: peak load", f.peak_load_n, s.mechanism.peak_load_n, "N"),
        Check("ring: peak stroke", f.peak_stroke_m, s.mechanism.travel_m, "m"),
    ]
    if f.latched is None:
        record.outcome = "not_captured"
        return record

    half, end = _Flown(s, finer=2, repeat=f), f.seen()
    if s.pair is None:
        moved = np.linalg.norm(np.array(f.log["chaser_position_m"][-1]) - half.in_lvlh()[0])
    else:  # the pair has turned since, which has a check of its own
        moved = np.linalg.norm(f.chaser_from_target() - half.chaser_from_target())
    speed = math.hypot(end.closing_m_s, end.lateral_m_s)
    record.checks += [
        Check("latch: worst slip", f.latched.slip_m, SLIP_TOL_M, "m"),
        Check("latch: worst twist", f.latched.slip_deg, SLIP_TOL_DEG, "deg"),
        Check("joined: relative speed", speed, REST_SPEED_TOL_M_S, "m/s"),
        Check(
            "half step: contact comes sooner or later",
            abs(half.contact_s - f.contact_s),
            HALF_STEP_TIME_TOL_S,
            "s",
        ),
        Check("half step: the join moves", float(moved), HALF_STEP_POSITION_TOL_M, "m"),
    ]
    if f.hooked is not None:
        record.results |= dict(
            hooks_closed_s=f.hooked_s, joined_offset_m=end.lateral_m, joined_gap_m=end.range_m
        )
        record.checks += [
            Check("hooks: worst slip", f.hooked.slip_m, SLIP_TOL_M, "m"),
            Check("hooks: worst twist", f.hooked.slip_deg, SLIP_TOL_DEG, "deg"),
        ]
    if f.pair is not None and f.hooks is not None:
        _judge_pair(record, s, f, half, f.pair, f.hooks)
    if s.reference is not None:
        _compare(record, s, f)
    if f.latched.slip_m > SLIP_TOL_M or f.latched.slip_deg > SLIP_TOL_DEG:
        record.outcome = "latch_slipped"
    elif f.hooked is None:
        record.outcome = "not_hooked"
    elif speed > REST_SPEED_TOL_M_S:
        record.outcome = "still_moving"
    elif s.pair is not None and f.worst_pair_deg > gates.pair_attitude_deg:
        record.outcome = "lost_attitude"
    else:
        record.outcome, record.achieved = "docked", True
    return record


def _judge_pair(
    record: Record, s: Scenario, f: _Flown, half: _Flown, pair: PairPilot, hooks: _Hooks
) -> None:
    """The flight of the two as one, once hooked."""
    apart = math.degrees((_attitude(f.target).inv() * _attitude(half.target)).magnitude())
    rate = f.pair_rate_deg_s()
    record.results |= dict(
        **{f"{name}_starts_s": at for name, at in pair.starts.items()},
        worst_pair_error_deg=f.worst_pair_deg,
        end_pair_error_deg=f.pair_error_deg(),
        end_pair_rate_deg_s=rate,
        pair_impulse_n_s=f.used_joined_n_s,
        **{f"peak_hook_{key}": size for key, size in hooks.peak.items()},
    )
    record.checks += [
        *(
            Check(
                f"hooks: peak {key.split('_')[0]}",
                hooks.peak[key],
                most,
                "N m" if key.endswith("m") else "N",
            )
            for key, most in s.gates.hooks.model_dump().items()
        ),
        Check("pair: worst attitude error", f.worst_pair_deg, s.gates.pair_attitude_deg, "deg"),
        Check("pair: turning at the end", rate, END_RATE_TOL_DEG_S, "deg/s"),
        Check("half step: the pair ends turned", apart, HALF_STEP_ATTITUDE_TOL_DEG, "deg"),
    ]


def _compare(record: Record, s: Scenario, f: _Flown) -> None:
    assert s.reference is not None
    off, real = against_reference(s, f.log, f.contact_s), np.array(s.reference.range)
    far = real[:, 1] > 10
    groups = defaultdict(float)
    for name, rows in (("far", far), ("near", ~far)):
        groups[name] = float(np.sqrt(np.mean(off[rows] ** 2)))
    took = last_ten_metres_s(np.array(f.log["time_s"]), np.array(f.log["range_m"]), f.contact_s)
    took_really = last_ten_metres_s(-real[:, 0], real[:, 1], 0.0)
    record.results |= dict(
        reference_range_worst_m=float(np.abs(off).max()),
        last_ten_metres_s=took,
        real_last_ten_metres_s=took_really,
    )
    record.checks += [
        Check("real flight: range beyond 10 m, rms", groups["far"], s.gates.range_rms_m, "m"),
        Check("real flight: last 10 m, rms", groups["near"], s.gates.last_ten_rms_m, "m"),
        Check(
            "real flight: last 10 m, time difference",
            abs(took - took_really),
            s.gates.last_ten_s,
            "s",
        ),
    ]


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, PLAN, TRUTH, grid, plt

    log = {k: np.array(v) for k, v in record.telemetry.items()}
    s = record.scenario
    assert isinstance(s, Scenario)
    contact = record.results.get("contact_time_s", float(log["time_s"][-1]))
    t = log["time_s"] - contact
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{s.name} | {record.outcome}")
    r = log["chaser_position_m"]
    axes[0, 0].plot(r[:, 0], -r[:, 2], color=TRUTH)
    axes[0, 0].plot(0, 0, "s", color=PLAN)
    axes[0, 0].set(title="Path past the target", xlabel="ahead, m", ylabel="above, m")
    axes[0, 1].plot(t, log["range_m"], color=TRUTH, label="flown here")
    if s.reference:
        before, real = np.array(s.reference.range).T
        axes[0, 1].plot(-before, real, "o", ms=3, color=LIMIT, label="real flight")
    axes[0, 1].set(title="Range between docking planes", ylabel="m", yscale="log", ylim=(0.1, 600))
    axes[0, 1].legend()
    axes[0, 2].plot(t, log["closing_m_s"], color=TRUTH)
    for limit in s.capture_limits.closing_m_s:
        axes[0, 2].axhline(limit, ls="--", color=LIMIT)
    axes[0, 2].set(title="Closing speed, and capture limits", ylabel="m/s")
    late = (t > -60) & (t < 20)
    axes[1, 0].plot(t[late], log["lateral_m"][late] * 1e3, color=TRUTH)
    axes[1, 0].set(title="Off the docking axis", ylabel="mm")
    axes[1, 1].plot(t, log["propellant_used_kg"], color=TRUTH)
    axes[1, 1].set(title="Propellant used", ylabel="kg")
    after = t > -2
    axes[1, 2].plot(t[after], log["stroke_m"][after], color=TRUTH)
    axes[1, 2].axhline(s.mechanism.travel_m, ls="--", color=LIMIT)
    axes[1, 2].set(title="Ring stroke", ylabel="m")
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


ABOUT = About(
    goal="Fly one craft to another in the same orbit on pulsed thrusters, touch its port "
    "gently and straight enough to latch, and draw the two together until hooks close. "
    "One may then turn the pair.",
    equations=(
        Equation(
            "dynamics",
            "Each craft",
            r"\ddot r = -\frac{\mu\, r}{\lVert r \rVert^3} + \frac{F_u + F_{\text{contact}}}{m}",
            (r"\mu",),
        ),
        Equation(
            "dynamics",
            "Capture ring",
            r"F_s = -k\,s - c\,\dot s",
            (
                r"k",
                r"c",
            ),
        ),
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
            "limits", "Each thruster", r"T_i \in \{0,\, T_{\text{jet}}\}", (r"T_{\text{jet}}",)
        ),
        Equation(
            "limits", "Each pulse", r"t_{\text{on}} \in \{0,\, \tau,\, 2\tau,\, \dots\}", (r"\tau",)
        ),
        Equation(
            "limits",
            "Speeding up on straight lines",
            r"\lVert \ddot r_{\text{ref}} \rVert \le a_s",
            (r"a_s",),
        ),
        Equation(
            "limits",
            "Keep out until on the axis",
            r"\lVert r \rVert \ge r_{\text{out}}",
            (r"r_{\text{out}}",),
        ),
        Equation("limits", "Approach corridor", r"\angle(r, x) \le \beta", (r"\beta",)),
        Equation(
            "limits", "Ring stroke", r"\lvert s \rvert \le s_{\text{max}}", (r"s_{\text{max}}",)
        ),
        Equation("start", "Orbit", r"\lVert r(0) \rVert = a_0", (r"a_0",)),
        Equation("start", "Target turn rate", r"\Omega(0) = \Omega_0", (r"\Omega_0",)),
        Equation(
            "succeeds",
            "Closing speed",
            r"v_x \in [v_{\text{min}}, v_{\text{max}}]",
            (r"[v_{\text{min}}, v_{\text{max}}]",),
        ),
        Equation(
            "succeeds",
            "Sideways speed",
            r"\lVert v_{yz} \rVert \le u_{\text{max}}",
            (r"u_{\text{max}}",),
        ),
        Equation(
            "succeeds",
            "Sideways offset",
            r"\lVert r_{yz} \rVert \le r_{\text{max}}",
            (r"r_{\text{max}}",),
        ),
        Equation(
            "succeeds",
            "Pitch and yaw",
            r"\lVert \alpha_{yz} \rVert \le \alpha_{\text{max}}",
            (r"\alpha_{\text{max}}",),
        ),
        Equation(
            "succeeds",
            "Roll",
            r"\lvert \alpha_x \rvert \le \rho_{\text{max}}",
            (r"\rho_{\text{max}}",),
        ),
        Equation("succeeds", "Load on the ring", r"F_s \le F_{\text{ring}}", (r"F_{\text{ring}}",)),
        Equation("succeeds", "Pair turned", r"\Theta = \Theta_p", (r"\Theta_p",)),
        Equation(
            "succeeds",
            "Bending of the hooks as it turns",
            r"M_{yz} \le M_{\text{hooks}}, \quad \lVert \omega \rVert \le \omega_p",
            (
                r"M_{\text{hooks}}",
                r"\omega_p",
            ),
        ),
    ),
    symbols=(
        Symbol(r"\mu", "The planet's pull", "scenario.orbit.mu_m3_s2"),
        Symbol(r"a_0", "Radius of the orbit", "scenario.orbit.radius_m"),
        Symbol(
            r"\Omega_0", "Target turn rate, beyond the orbit's", "scenario.target.start_rate_deg_s"
        ),
        Symbol(r"T_{\text{jet}}", "Each thruster", "scenario.chaser.thrusters.thrust_n"),
        Symbol(r"\tau", "Shortest pulse", "scenario.chaser.thrusters.tick_ms"),
        Symbol(r"\omega_c", "Position bandwidth", "scenario.flight.bandwidth_rad_s"),
        Symbol(r"\omega_a", "Attitude bandwidth", "scenario.flight.attitude_bandwidth_rad_s"),
        Symbol(r"a_s", "Acceleration on straight lines", "scenario.flight.acceleration_m_s2"),
        Symbol(r"r_{\text{out}}", "Keep-out radius", "scenario.gates.keep_out_m"),
        Symbol(r"\beta", "Corridor, either side", "scenario.gates.corridor_deg"),
        Symbol(r"k", "Ring stiffness", "scenario.mechanism.stiffness_n_m"),
        Symbol(r"c", "Ring damping", "scenario.mechanism.damping_n_s_m"),
        Symbol(r"s_{\text{max}}", "Ring travel", "scenario.mechanism.travel_m"),
        Symbol(
            r"[v_{\text{min}}, v_{\text{max}}]",
            "Closing speed allowed",
            "scenario.capture_limits.closing_m_s",
        ),
        Symbol(r"u_{\text{max}}", "Most sideways speed", "scenario.capture_limits.lateral_m_s"),
        Symbol(r"r_{\text{max}}", "Most sideways offset", "scenario.capture_limits.lateral_m"),
        Symbol(
            r"\alpha_{\text{max}}", "Most pitch and yaw", "scenario.capture_limits.pitch_yaw_deg"
        ),
        Symbol(r"\rho_{\text{max}}", "Most roll", "scenario.capture_limits.roll_deg"),
        Symbol(r"F_{\text{ring}}", "Most load on the ring", "scenario.mechanism.peak_load_n"),
        Symbol(r"\Theta_p", "Turn of the pair", "scenario.pair.turn_deg"),
        Symbol(r"\omega_p", "Turn rate of the pair", "scenario.pair.rate_deg_s"),
        Symbol(
            r"M_{\text{hooks}}", "Most bending of the hooks", "scenario.gates.hooks.bending_n_m"
        ),
    ),
    evidence=(
        "Ranges read from the broadcast of Crew Dragon's docking on 31 May 2020",
        "Momentum, against the tide and the thrusters added up apart from the simulator",
        "The same orders flown at half the time step",
    ),
    craft=("chaser", "target", "mechanism"),
)

PROBLEM = Problem("orbital_docking", Scenario, execute, plot, ABOUT)
