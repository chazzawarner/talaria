"""A stage on engines that lowers a rover on ropes, sets it down on its wheels, and flies away.

One MuJoCo scene from the fall to the crash of the stage: two bodies latched together, then joined
only by ropes that pull and never push, then apart. The rover's legs come down while it hangs. What
swings, sways and touches is MuJoCo's business; nothing here moves anything.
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
from talaria_contracts import MARS_LOCAL_ENU, NS_PER_S, RigidTruth

from ..config import Finite, NonNegative, Positive, Vec3
from ..control import ideal_rigid_navigation
from ..crane_flight import (
    BURN,
    COAST,
    CONSTANT_VELOCITY,
    DEPLOY,
    HOVER,
    NAMES,
    READY,
    STOP,
    Computer,
    Engines,
    Flight,
    Known,
    Orders,
)
from ..proximity import joined
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..turning import cross, matrix
from ..verification import Check

Vector = NDArray[np.float64]
UP = np.array([0.0, 0.0, 1.0])
SIDES = {"left": 1, "right": -1}
STOWS = ("front_left", "front_right", "bogie_left", "bogie_right")  # held to the body at first
DOWNS = ("front_left", "front_right", "rear_left", "rear_right")  # held to the rocker at last
WHEELS = tuple(f"wheel_{at}_{side}" for side in SIDES for at in ("front", "middle", "rear"))
JOINTS = tuple(f"{part}_{side}" for side in SIDES for part in ("rocker", "front", "rear", "bogie"))
ROCKER_ROUND_M2 = 0.3  # inertia over mass of a rocker, which both halves of a leg are locked to
FLOOR_M = 60.0  # the ground that can be touched is a square slab, this wide
SETTLES_S = 2.0  # steps stay short for this long after the rover is down and let go
SHORT_FROM_M = 0.6  # steps are short from this far above the ground
ROW_PERIODS = 4  # one row in so many control periods, and every period near the ground

# What the checks allow, fixed before the first flight. Reasons are in docs/perseverance.md.
MOMENTUM_TOL_M_S = 1e-3
SPIN_TOL_N_M_S = 1.0
MASS_TOL_KG = 1e-6
PULL_TOL_N = 1.0
CARRY_TOL_N_S = 10.0
HALF_STEP_TOL_M = 0.05
HALF_STEP_TIME_TOL_S = 0.05
REST_TOL_M_S = 5e-3
LEG_TOL_DEG = 1.0


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Stage(_Model):
    visual: Literal["sky_crane"] | None = None  # how to draw it; the dynamics ignore it
    dry_mass_kg: Positive  # with no propellant
    propellant_kg: Positive  # in its tanks at the start
    inertia_kg_m2: tuple[Positive, Positive, Positive]  # at the start; falls in step with mass
    height_m: Positive  # its centre of mass over the rover's wheels, legs down, while joined
    engines: Engines  # its throttled engines

    @property
    def mass_kg(self) -> float:
        return self.dry_mass_kg + self.propellant_kg


class Leg(_Model):
    """Left and right are alike. Places are ahead of the rover's middle wheels, and above the ground
    they would stand on."""

    pivot_m: tuple[Finite, Positive]  # of the rocker, on the body's side
    bogie_m: tuple[Finite, Positive]  # where the pair of rear wheels hinges
    wheels_ahead_m: Vec3  # front, middle, rear
    wheels_out_m: Positive  # from the middle line
    wheel_radius_m: Positive  # to the tread
    wheel_width_m: Positive  # along its axle
    rocker_kg: Positive  # at the pivot
    front_kg: Positive  # each part is a rod, and carries its wheels
    rear_kg: Positive  # from the pivot to the bogie
    bogie_kg: Positive  # from the middle wheel to the rear one
    wheel_kg: Positive  # each
    stowed_deg: Annotated[float, Field(gt=0, lt=90)]  # how far up each folds
    spring_n_m_rad: Positive  # what brings them down, with their own weight
    damping_n_m_s_rad: Positive  # of the same hinges

    @property
    def mass_kg(self) -> float:
        own = self.rocker_kg + self.front_kg + self.rear_kg + self.bogie_kg + 3 * self.wheel_kg
        return 2 * own


class Rover(_Model):
    visual: Literal["perseverance"] | None = None
    mass_kg: Positive  # legs and wheels included
    body_inertia_kg_m2: tuple[Positive, Positive, Positive]  # without them
    body_height_m: Positive  # of the body's centre of mass, above the ground it stands on
    body_size_m: Vec3  # the box that touches the ground if it tips over
    eyes_m: tuple[Vec3, Vec3, Vec3]  # where the bridles are tied, above the same ground
    legs: Leg

    @model_validator(mode="after")
    def _has_a_body(self) -> Self:
        if self.legs.mass_kg >= self.mass_kg:
            raise ValueError("the legs weigh more than the rover")
        return self


class Bridles(_Model):
    """Three alike, from one point at the stage's centre of mass."""

    stiffness_n: Positive  # of a metre of one
    damping_n_s: NonNegative  # the same


class Ground(_Model):
    slope_deg: Annotated[float, Field(ge=0, lt=45)]  # of the flat ground under the rover
    downhill_deg: Annotated[float, Field(ge=0, lt=360)]  # from north
    friction: Positive  # between wheels and ground
    stage_falls_at_m: Finite = 0.0  # height of the ground where the stage comes down, from here

    @property
    def up(self) -> Vector:
        s, d = math.radians(self.slope_deg), math.radians(self.downhill_deg)
        return np.array([math.sin(s) * math.sin(d), math.sin(s) * math.cos(d), math.cos(s)])


class Start(_Model):
    """Of the stage's centre of mass. Angles are heading of its front, then pitch, then roll."""

    position_m: Vec3
    velocity_m_s: Vec3
    heading_deg: Annotated[float, Field(ge=0, lt=360)]
    pitch_deg: Finite = 0.0  # front down
    roll_deg: Finite = 0.0  # left side up
    turning_deg_s: Vec3 = (0.0, 0.0, 0.0)

    @property
    def turn(self) -> Rotation:
        angles = [90 - self.heading_deg, self.pitch_deg, self.roll_deg]
        return Rotation.from_euler("ZYX", angles, degrees=True)


class Truth(_Model):
    steps: Annotated[int, Field(gt=0, le=50)] = 4  # in each control period, while flying,
    hanging_steps: Annotated[int, Field(gt=0, le=200)] = 10  # while ropes are out,
    contact_steps: Annotated[int, Field(gt=0, le=500)] = 20  # and near the ground
    throttle_steps: Annotated[int, Field(gt=0, le=20)] = 1  # how often thrust follows its order
    extra_thrust_n: Finite = 0.0  # from each engine in use. The flight software is not told
    give_up_s: Positive = 180.0


class Gates(_Model):
    """What a landing asks for."""

    sink_m_s: Positive = 0.75
    sink_off_m_s: Positive = 0.1
    drift_m_s: Positive = 0.3
    box_m: Positive = 0.3  # wide, east and north, that the stage keeps to once it slows
    swing_deg: Positive = 1.0
    tilt_deg: Positive = 30.0
    left_in_bridles_n: Positive = 50.0  # when they are cut
    dragged_m: Positive = 0.1  # the rover, from then on
    flies_m: Positive = 150.0


class Reference(_Model):
    """The real landing, on a clock that starts with the run."""

    source: str
    # Seconds, then east, north and up of the stage's centre of mass.
    track: tuple[tuple[NonNegative, Finite, Finite, Finite], ...] = Field(min_length=3)
    track_rms_m: Positive  # the most this flight may differ
    used_kg: Positive  # propellant, from the start to the bridles cut
    used_off: Positive  # share of it
    sensed_s: Positive  # from the first wheel down to the ground being noticed
    sensed_off_s: Positive
    flew_m: Positive  # the stage, from the rover to where it fell
    flew_off: Positive  # share of it


class Scenario(ScenarioBase):
    schema_: Literal["talaria.sky_crane/1"] = Field(alias="schema")
    frame: Literal["mars_local_enu"]
    gravity_m_s2: Positive
    stage: Stage
    rover: Rover
    bridles: Bridles
    ground: Ground
    initial: Start
    flight: Flight
    truth: Truth = Truth()
    gates: Gates = Gates()
    reference: Reference | None = None

    @model_validator(mode="after")
    def _fits(self) -> Self:
        t, period_ns = self.truth, self.flight.period_us * 1000
        for n in (t.steps, t.hanging_steps, t.contact_steps):
            if n % t.throttle_steps or period_ns % (2 * n):
                raise ValueError("steps must divide the control period, and throttle_steps them")
        if self.initial.position_m[2] <= self.flight.approach.height_m:
            raise ValueError("the stage must start above where its approach ends")
        if max(e[2] for e in self.rover.eyes_m) >= self.stage.height_m:
            raise ValueError("the bridles must start above where they are tied")
        return self


def _numbers(v: Any) -> str:
    return " ".join(repr(float(x)) for x in v)


def _rod(mass: float, one: Vector, other: Vector) -> tuple[float, Vector, Vector]:
    """A thin rod between two points: mass, middle and inertia about it."""
    d = other - one
    return mass, (one + other) / 2, mass / 12 * (d @ d * np.eye(3) - np.outer(d, d))


def _inertial(part: tuple[float, Vector, Vector], origin: Vector) -> str:
    mass, at, i = part
    small = i + 1e-3 * mass * np.eye(3)  # rods have some thickness
    full = _numbers([small[0, 0], small[1, 1], small[2, 2], small[0, 1], small[0, 2], small[1, 2]])
    return f'<inertial pos="{_numbers(at - origin)}" mass="{mass!r}" fullinertia="{full}"/>'


def body_mass_kg(rover: Rover) -> float:
    return rover.mass_kg - rover.legs.mass_kg


def _turned(rad: float) -> Vector:
    """About the axis across the rover: a positive turn lowers its front."""
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def _pose(rad: float) -> str:
    return f'quat="{_numbers([math.cos(rad / 2), 0, math.sin(rad / 2), 0])}"'


def stowed_parts(rover: Rover) -> list[tuple[float, Vector, Vector]]:
    """Each solid part with the legs folded: mass, place over the ground the rover would stand on,
    and inertia about its own middle."""
    g, fold = rover.legs, math.radians(rover.legs.stowed_deg)
    parts = [(body_mass_kg(rover), rover.body_height_m * UP, np.diag(rover.body_inertia_kg_m2))]
    r, w = g.wheel_radius_m, g.wheel_width_m
    tyre = g.wheel_kg / 12 * np.diag([3 * r**2 + w**2, 6 * r**2, 3 * r**2 + w**2])
    for side in SIDES.values():
        y = side * g.wheels_out_m
        pivot, bogie = (np.array([p[0], y, p[1]]) for p in (g.pivot_m, g.bogie_m))
        front, middle, rear = (np.array([x, y, r]) for x in g.wheels_ahead_m)
        up_front = pivot + _turned(-fold) @ (front - pivot)
        up_bogie = pivot + _turned(fold) @ (bogie - pivot)
        shift = up_bogie - bogie  # the bogie stays level as it is lifted
        parts += [
            (g.rocker_kg, pivot, ROCKER_ROUND_M2 * g.rocker_kg * np.eye(3)),
            _rod(g.front_kg, pivot, up_front),
            _rod(g.rear_kg, pivot, up_bogie),
            _rod(g.bogie_kg, middle + shift, rear + shift),
            *((g.wheel_kg, at, tyre) for at in (up_front, middle + shift, rear + shift)),
        ]
    return parts


def _model(s: Scenario, position: Vector, turn: Rotation) -> str:
    """Drawn with the legs folded, so that is where every joint reads zero."""
    stage, rover, g = s.stage, s.rover, s.rover.legs
    fold = math.radians(g.stowed_deg)
    high = rover.body_height_m * UP
    body = position + turn.apply(high - stage.height_m * UP)
    q = _numbers(turn.as_quat(scalar_first=True))
    engines = "".join(
        f'<site name="engine_{k}" pos="{_numbers(e.position_m)}"/>'
        for k, e in enumerate(stage.engines.layout)
    )
    eyes = "".join(
        f'<site name="eye_{k}" pos="{_numbers(np.array(e) - high)}"/>'
        for k, e in enumerate(rover.eyes_m)
    )
    r, w = g.wheel_radius_m, g.wheel_width_m
    i, spin = g.wheel_kg / 12 * (3 * r**2 + w**2), g.wheel_kg * r**2 / 2

    def wheel(at: str, side: str, place: Vector) -> str:
        return f"""<body name="wheel_{at}_{side}" pos="{_numbers(place)}">
          <inertial pos="0 0 0" mass="{g.wheel_kg!r}" diaginertia="{i!r} {spin!r} {i!r}"/>
          <geom type="cylinder" euler="{math.pi / 2!r} 0 0" size="{r!r} {w / 2!r}"/></body>"""

    def hinge(
        name: str, low: float, top: float, rest: float = 0.0, stiff: float = 0.0, share: float = 1.0
    ) -> str:
        return f"""<joint name="{name}" type="hinge" axis="0 1 0" limited="true"
          range="{low!r} {top!r}" springref="{rest!r}" stiffness="{stiff!r}"
          damping="{g.damping_n_m_s_rad * share!r}"/>"""

    legs = ""
    for side, sign in SIDES.items():
        y = sign * g.wheels_out_m
        pivot, bogie = (np.array([p[0], y, p[1]]) for p in (g.pivot_m, g.bogie_m))
        front, middle, rear = (np.array([x, y, r]) for x in g.wheels_ahead_m)
        nothing = np.zeros(3)
        past, k = 0.3, g.spring_n_m_rad  # the springs still press once the legs are down
        tilt, lump = math.radians(30), ROCKER_ROUND_M2 * g.rocker_kg
        legs += f"""<body name="rocker_{side}" pos="{_numbers(pivot - high)}">
      {hinge(f"rocker_{side}", -tilt, tilt, share=0.01)}
      <inertial pos="0 0 0" mass="{g.rocker_kg!r}" diaginertia="{_numbers([lump] * 3)}"/>
      <body name="front_{side}" {_pose(-fold)}>
        {hinge(f"front_{side}", -0.05, fold, fold + past, k)}
        {_inertial(_rod(g.front_kg, nothing, front - pivot), nothing)}
        {wheel("front", side, front - pivot)}
      </body>
      <body name="rear_{side}" {_pose(fold)}>
        {hinge(f"rear_{side}", -fold, 0.05, -fold - past, k)}
        {_inertial(_rod(g.rear_kg, nothing, bogie - pivot), nothing)}
        <body name="bogie_{side}" pos="{_numbers(bogie - pivot)}" {_pose(-fold)}>
          {hinge(f"bogie_{side}", -0.1, 2 * fold, fold, k / 4, 0.1)}
          {_inertial(_rod(g.bogie_kg, middle - bogie, rear - bogie), nothing)}
          {wheel("middle", side, middle - bogie)}{wheel("rear", side, rear - bogie)}
        </body>
      </body>
    </body>"""
    up = s.ground.up
    level = np.cross(UP, up)
    size = float(np.linalg.norm(level))
    about = level * (math.asin(size) / size) if size > 1e-12 else np.zeros(3)
    slab = Rotation.from_rotvec(about).as_quat(scalar_first=True)
    ties = "".join(
        f'<spatial name="bridle_{k}"><site site="crane"/><site site="eye_{k}"/></spatial>'
        for k in range(3)
    )
    stows = "".join(f'<weld name="stow_{k}" body1="rover" body2="{k}"/>' for k in STOWS)
    downs = "".join(
        f'<weld name="down_{k}" body1="rocker_{k.split("_")[1]}" body2="{k}" active="false"/>'
        for k in DOWNS
    )
    return f"""<mujoco><compiler angle="radian" inertiafromgeom="false"/>
<default><geom contype="1" conaffinity="0" condim="4" mass="0"
  friction="{s.ground.friction!r} 0.005 0.0001" solref="0.02 1"/>
  <equality solref="0.02 1"/></default>
<option cone="elliptic" impratio="10" tolerance="1e-12" iterations="100"/>
<worldbody>
  <geom type="box" pos="{_numbers(-up)}" quat="{_numbers(slab)}"
    size="{FLOOR_M / 2!r} {FLOOR_M / 2!r} 1" contype="0" conaffinity="1"/>
  <body name="stage" pos="{_numbers(position)}" quat="{q}">
    <freejoint/>
    <inertial pos="0 0 0" mass="{stage.mass_kg!r}" diaginertia="{_numbers(stage.inertia_kg_m2)}"/>
    <site name="crane"/>{engines}
  </body>
  <body name="rover" pos="{_numbers(body)}" quat="{q}">
    <freejoint/>
    <inertial pos="0 0 0" mass="{body_mass_kg(rover)!r}"
      diaginertia="{_numbers(rover.body_inertia_kg_m2)}"/>
    <geom type="box" size="{_numbers(np.array(rover.body_size_m) / 2)}"/>{eyes}
    {legs}
  </body>
</worldbody>
<tendon>{ties}</tendon>
<equality><weld name="mated" body1="stage" body2="rover"/>{stows}{downs}
  <joint joint1="rocker_left" joint2="rocker_right" polycoef="0 -1 0 0 0"/>
</equality></mujoco>"""


class Throttles:
    """What the engines really give. Thrust follows its order at a limited rate; an engine told to
    stop stops at once."""

    def __init__(self, engines: Engines, extra_n: float):
        self._e, self._extra = engines, extra_n
        self.thrust_n = np.zeros(len(engines.layout))

    def follow(self, told_n: Vector, dt_s: float) -> None:
        e = self._e
        aim = np.where(told_n >= e.least_n, told_n + self._extra, told_n)
        most = e.slew_n_s * dt_s
        self.thrust_n = self.thrust_n + np.clip(aim - self.thrust_n, -most, most)
        self.thrust_n[told_n == 0] = 0.0


class _Books:
    """What momentum should be, from where it was and what pushed from outside, added up without the
    scene. Angular momentum is about the centre of mass of all that moves."""

    def __init__(self, flown: _Landing):
        self._f = flown
        self._before = self._outside()
        self._p, self._spin = self._now()
        self.linear = self.angular = 0.0

    def _now(self) -> tuple[Vector, Vector]:
        t = self._f.scene.totals()
        p = np.array(t.momentum_n_s)
        return p, np.array(t.angular_momentum_n_m_s) - cross(t.centre_of_mass_m, p)

    def _outside(self) -> tuple[Vector, Vector]:
        """Force and torque from engines and gravity, less what the spent propellant takes along."""
        f, t = self._f, self._f.scene.totals()
        stage, flow = f.stage, f.flow_kg_s
        body = matrix(stage.quaternion)
        forces = f.throttles.thrust_n[:, None] * f.s.stage.engines.pushes
        turn = np.cross(f.s.stage.engines.places, forces).sum(0)
        arm = stage.position_m - np.array(t.centre_of_mass_m)
        push = body @ forces.sum(0)
        middle = np.array(t.momentum_n_s) / t.mass_kg
        inertia = np.array(f.s.stage.inertia_kg_m2) / f.s.stage.mass_kg
        force = push - t.mass_kg * f.s.gravity_m_s2 * UP - flow * stage.velocity_m_s
        torque = (
            cross(arm, push)
            + body @ (turn - flow * inertia * stage.omega_rad_s)
            - flow * cross(arm, stage.velocity_m_s - middle)
        )
        return force, torque

    def renew(self) -> None:
        """The push has just been changed."""
        self._before = self._outside()

    def add(self, dt: float) -> None:
        now = self._outside()
        self._p = self._p + dt * (self._before[0] + now[0]) / 2
        self._spin = self._spin + dt * (self._before[1] + now[1]) / 2
        self._before = now
        p, spin = self._now()
        mass = self._f.scene.totals().mass_kg
        self.linear = max(self.linear, float(np.linalg.norm(p - self._p)) / mass)
        self.angular = max(self.angular, float(np.linalg.norm(spin - self._spin)))


class _Landing:
    """One flight at one choice of steps. Given another's orders it repeats them blindly, up to the
    first touch, so that what differs is the arithmetic and not the decisions."""

    def __init__(self, s: Scenario, finer: int = 1, repeat: _Landing | None = None):
        self.s, self._finer = s, finer
        self._repeat = repeat.orders if repeat else None
        self.orders: list[tuple[Orders, str]] = []
        self.log: dict[str, list[Any]] = {}
        stage, rover = s.stage, s.rover
        turn = s.initial.turn
        position = np.array(s.initial.position_m)
        spin = np.radians(s.initial.turning_deg_s)
        sites = [f"engine_{k}" for k in stage.engines.all]
        self.scene = Scene(
            _model(s, position, turn), gravity_m_s2=(0.0, 0.0, -s.gravity_m_s2),
            step_ns=self._step_ns(s.truth.steps), sites=sites,
        )  # fmt: skip
        self.eyes = np.array(rover.eyes_m)
        short = np.linalg.norm(self.eyes - stage.height_m * UP, axis=1)
        self.paid_at_first = short
        by = s.flight.pay_out.lowered_m
        long = np.linalg.norm(self.eyes - (stage.height_m + by) * UP, axis=1)
        self.pays = long - short
        for k in range(3):
            self.scene.rope(
                f"bridle_{k}", s.bridles.stiffness_n, s.bridles.damping_n_s, float(short[k])
            )
        v = np.array(s.initial.velocity_m_s)
        self.scene.set_velocity("stage", v.tolist(), spin.tolist())
        arm = (rover.body_height_m - stage.height_m) * UP
        self.scene.set_velocity("rover", (v + turn.apply(cross(spin, arm))).tolist(), spin.tolist())

        mass, middle, inertia = joined(stowed_parts(rover))
        self.computer = Computer(
            s.flight,
            Known(
                stage.engines, np.diag(stage.inertia_kg_m2), stage.mass_kg, mass, inertia,
                middle - stage.height_m * UP, s.gravity_m_s2,
            ),
        )  # fmt: skip
        self.throttles = Throttles(stage.engines, s.truth.extra_thrust_n)
        self.flow_kg_s = 0.0
        self._own_mass_kg = stage.mass_kg  # our own sum
        self.mass_gap_kg = self.alone_gap_m_s = 0.0
        self.legs_down = [False] * 4
        self.released_ns: int | None = None
        self.legs_free = False
        self.cut_s: float | None = None
        self.touch: dict[str, Any] | None = None  # how it was just before the first wheel was down
        self.box_m = np.array([[np.inf] * 2, [-np.inf] * 2])  # least and most, east and north
        self.worst_swing_deg = self.pull_gap_n = 0.0
        self.pulled_n_s, self.carry_gap_n_s = np.zeros(3), 0.0
        self.peak_pull_n = 0.0
        self.outcome = "never_let_go"
        self.stage = self._state("stage")
        self.rover = self._state("rover")
        self.effective_kg = 0.0
        self.load_n = 0.0
        self.books = _Books(self)
        self._fly()

    # What is so

    def _step_ns(self, steps: int) -> int:
        return self.s.flight.period_us * 1000 // (steps * self._finer)

    @property
    def time_s(self) -> float:
        return self.scene.time_ns / NS_PER_S

    def _state(self, body: str) -> RigidTruth:
        b = self.scene.body(body)
        q = np.array(b.quaternion)
        return RigidTruth(
            self.scene.time_ns, np.array(b.position_m), np.array(b.velocity_m_s),
            q / np.linalg.norm(q), np.array(b.omega_rad_s), self.scene.mass(body), MARS_LOCAL_ENU,
        )  # fmt: skip

    def _rover_momentum(self) -> Vector:
        """Of the rover, legs and all."""
        t = self.scene.totals()
        return np.asarray(t.momentum_n_s - self.stage.mass_kg * self.stage.velocity_m_s)

    def rover_middle(self) -> Vector:
        """Its centre of mass, legs and all."""
        t = self.scene.totals()
        moment = t.mass_kg * np.array(t.centre_of_mass_m)
        return np.asarray(
            (moment - self.stage.mass_kg * self.stage.position_m) / self.s.rover.mass_kg
        )

    def paid(self) -> tuple[Vector, float]:
        """How much of each bridle is out, and the rate as a share of `pays`. Our own sum."""
        if self.released_ns is None:
            return self.paid_at_first, 0.0
        p = self.s.flight.pay_out
        t = (self.scene.time_ns - self.released_ns) / NS_PER_S
        # The rate is a trapezoid of area 1.
        steady = 1 / (p.duration_s - (p.gathering_s + p.slowing_s) / 2)
        slows = p.duration_s - p.slowing_s
        rate = steady * float(
            np.interp(t, [0.0, p.gathering_s, slows, p.duration_s], [0.0, 1.0, 1.0, 0.0])
        )
        if t < p.gathering_s:
            share = rate * t / 2
        elif t < slows:
            share = steady * (t - p.gathering_s / 2)
        else:
            share = 1 - rate * max(p.duration_s - t, 0.0) / 2
        return self.paid_at_first + self.pays * share, rate

    def pulls(self) -> Vector:
        """What each bridle pulls the rover with, one a row, from where its ends are: our sum."""
        if self.cut_s is not None:
            return np.zeros((3, 3))
        paid, rate = self.paid()
        body = matrix(self.rover.quaternion)
        out = (self.eyes - self.s.rover.body_height_m * UP) @ body.T
        spin = body @ self.rover.omega_rad_s
        ways = self.stage.position_m - (self.rover.position_m + out)
        moving = self.stage.velocity_m_s - self.rover.velocity_m_s - np.cross(spin, out)
        long = np.linalg.norm(ways, axis=1)
        ways /= long[:, None]
        slip = (ways * moving).sum(1) - rate * self.pays
        b = self.s.bridles
        pull = (b.stiffness_n * (long - paid) + b.damping_n_s * slip) / paid
        return np.asarray(np.where(long > paid, np.maximum(pull, 0.0), 0.0)[:, None] * ways)

    def swing_deg(self) -> float:
        """The rover's centre of mass from straight below the stage's."""
        d = self.stage.position_m - self.rover_middle()
        return math.degrees(math.atan2(float(np.hypot(d[0], d[1])), float(d[2])))

    def _tilt_deg(self, state: RigidTruth) -> float:
        return math.degrees(math.acos(min(1.0, float(matrix(state.quaternion)[2, 2]))))

    def wheels(self) -> list[bool]:
        return [self.scene.touch(w, by="world")[1] > 0 for w in WHEELS]

    def _clearance_m(self) -> float:
        """The lowest wheel over the ground, as if it were a ball."""
        up, r = self.s.ground.up, self.s.rover.legs.wheel_radius_m
        return min(float(up @ np.array(self.scene.body(w).position_m)) for w in WHEELS) - r

    # What happens

    def _ask(self) -> Orders:
        if self._repeat is None:
            orders = self.computer.command(ideal_rigid_navigation(self.stage))
        else:
            k = min(len(self.orders), len(self._repeat) - 1)
            orders, self.computer.phase = self._repeat[k]
        self.orders.append((orders, self.computer.phase))
        return orders

    def _mechanisms(self) -> None:
        """Latches, legs and cutters. They work when told, but for the legs, which take time."""
        s, scene, phase = self.s, self.scene, NAMES.index(self.computer.phase)
        if phase >= NAMES.index(DEPLOY) and self.released_ns is None:
            p = s.flight.pay_out
            self.released_ns = scene.time_ns
            scene.latch("mated", False)
            for k in range(3):
                spans = (round(x * NS_PER_S) for x in (p.duration_s, p.gathering_s, p.slowing_s))
                scene.pay_out(k, float(self.pays[k]), *spans)
            scene.set_step(self._step_ns(s.truth.hanging_steps))
            self._carried = self._rover_momentum()
            self._pull_before = self.pulls()
        if self.released_ns is not None and not self.legs_free:
            since = (scene.time_ns - self.released_ns) / NS_PER_S
            if since >= s.flight.pay_out.legs_after_s:
                self.legs_free = True
                for name in STOWS:
                    scene.latch(f"stow_{name}", False)
        if self.legs_free:
            fold = math.radians(s.rover.legs.stowed_deg)
            for k, name in enumerate(DOWNS):
                short = fold - abs(scene.joint(name))
                if not self.legs_down[k] and short < math.radians(LEG_TOL_DEG):
                    self.legs_down[k] = True
                    scene.latch(f"down_{name}", True)
        if phase >= NAMES.index(HOVER) and self.cut_s is None:
            self.left_n = np.linalg.norm(self.pulls(), axis=1).sum()
            self.rover_at_cut_m = np.array(self.rover.position_m)
            self.down_at_cut = self.wheels()
            for k in range(3):
                scene.cut(k)
            self.cut_s = self.time_s

    def _fly(self) -> None:
        s, scene = self.s, self.scene
        period_ns = s.flight.period_us * 1000
        n, close = 0, False
        while self.time_s < s.truth.give_up_s:
            orders = self._ask()
            self._mechanisms()
            self.effective_kg = orders.effective_mass_kg
            if n == 0 or close or n % ROW_PERIODS == 0:
                self._note(orders)
            n += 1
            slices = s.truth.throttle_steps
            dt = period_ns // slices / NS_PER_S
            for _ in range(slices):
                self._push(np.array(orders.thrust_n), dt)
                if self._own_mass_kg - self.flow_kg_s * dt < s.stage.dry_mass_kg:
                    self.outcome = "out_of_propellant"
                    self._note_the_end(orders)
                    return
                one_body = self.touch is None and self.cut_s is None
                if one_body:
                    self.books.renew()
                gains = self._gains()
                self._advance(scene.time_ns + period_ns // slices, close)
                self._own_mass_kg -= self.flow_kg_s * dt
                self.mass_gap_kg = max(
                    self.mass_gap_kg, abs(self._own_mass_kg - self.stage.mass_kg)
                )
                if one_body and self.touch is None:
                    self.books.add(dt)
                if self.touch is None:
                    self._weigh(dt)
                self._follow_alone((gains + self._gains()) / 2 * dt)
            clear = self._clearance_m()
            if not close and clear < SHORT_FROM_M:
                close = True
                scene.set_step(self._step_ns(s.truth.contact_steps))
            if self.cut_s is not None and self.touch is not None:
                close = close and self.time_s - max(self.cut_s, self.touch["time_s"]) < SETTLES_S
            self._watch()
            if self._repeat is not None and self.touch is not None:
                return
            ground = s.ground.stage_falls_at_m if self.computer.phase == COAST else 0.0
            if self.stage.position_m[2] < ground + s.stage.height_m / 2:
                self.outcome = "flown_away" if self.cut_s is not None else "stage_hit_the_ground"
                self._note(orders)
                return
        if self.cut_s is not None:
            self.outcome = "still_flying"
        self._note_the_end(orders)

    def _gains(self) -> Vector:
        """The acceleration that its engines and gravity give the stage when nothing hangs on it."""
        push = self.throttles.thrust_n @ self.s.stage.engines.pushes
        turned = matrix(self.stage.quaternion) @ push / self.stage.mass_kg
        return np.asarray(turned - self.s.gravity_m_s2 * UP)

    def _follow_alone(self, gained_m_s: Vector) -> None:
        """What speed the stage should have once it has let go, added up without the scene."""
        if self.cut_s is None:
            self._alone_m_s = self.stage.velocity_m_s
            return
        self._alone_m_s = self._alone_m_s + gained_m_s
        off = float(np.linalg.norm(self.stage.velocity_m_s - self._alone_m_s))
        self.alone_gap_m_s = max(self.alone_gap_m_s, off)

    def _push(self, told_n: Vector, dt: float) -> None:
        self.throttles.follow(told_n, dt)
        given, pushes = self.throttles.thrust_n, self.s.stage.engines.pushes
        for k, force in enumerate(given[:, None] * pushes):
            self.scene.push(f"engine_{k}", force.tolist(), [0.0] * 3)
        self.flow_kg_s = self.s.stage.engines.flow_kg_s(given)
        self.scene.burn("stage", self.flow_kg_s)

    def _advance(self, until_ns: int, close: bool) -> None:
        """To the end of this stretch. Near the ground it looks for the first touch every step."""
        scene = self.scene
        look = close and self.touch is None
        while scene.time_ns < until_ns:
            before = self.stage, self.rover, self.time_s
            step = self._step_ns(self.s.truth.contact_steps) if look else until_ns
            scene.advance(min(scene.time_ns + step, until_ns))
            self.stage, self.rover = self._state("stage"), self._state("rover")
            if look and scene.totals().contacts:
                self._touched(*before)
                look = False

    def _touched(self, stage: RigidTruth, rover: RigidTruth, time_s: float) -> None:
        v = rover.velocity_m_s
        self.touch = dict(
            time_s=time_s,
            sink_m_s=-float(v[2]),
            drift_m_s=float(np.hypot(v[0], v[1])),
            tilt_deg=self._tilt_deg(rover),
            stage_height_m=float(stage.position_m[2]),
        )
        self.stage_at_touch_m = np.array(stage.position_m)
        self.legs_at_touch = all(self.legs_down)

    def _weigh(self, dt: float) -> None:
        """What the bridles did to the rover, against how its motion changed."""
        if self.released_ns is None or self.cut_s is not None:
            return
        own = self.pulls()
        seen = [self.scene.rope_state(k).pull_n for k in range(3)]
        sizes = np.linalg.norm(own, axis=1)
        self.pull_gap_n = max(self.pull_gap_n, float(np.abs(sizes - seen).max()))
        self.peak_pull_n = max(self.peak_pull_n, float(np.linalg.norm(own.sum(0))))
        self.pulled_n_s = self.pulled_n_s + dt * (own + self._pull_before).sum(0) / 2
        self._pull_before = own
        self._hung_s = getattr(self, "_hung_s", 0.0) + dt
        weight = self.s.rover.mass_kg * self.s.gravity_m_s2 * UP
        gained = self._rover_momentum() - self._carried
        off = gained - self.pulled_n_s + self._hung_s * weight
        self.carry_gap_n_s = max(self.carry_gap_n_s, float(np.linalg.norm(off)))

    def _watch(self) -> None:
        phase = NAMES.index(self.computer.phase)
        if NAMES.index(CONSTANT_VELOCITY) < phase <= NAMES.index(READY):
            at = self.stage.position_m[:2]
            self.box_m = np.array([np.minimum(self.box_m[0], at), np.maximum(self.box_m[1], at)])
        if self.computer.phase == READY and self.touch is None:
            self.worst_swing_deg = max(self.worst_swing_deg, self.swing_deg())

    def _note_the_end(self, orders: Orders) -> None:
        """Rows are often further apart than the last one is from the end."""
        if self.time_s > self.log["time_s"][-1] + 1e-9:
            self._note(orders)

    def _note(self, orders: Orders) -> None:
        stage, rover, scene = self.stage, self.rover, self.scene
        c = self.computer
        off = 0.0
        if c.aim is not None:
            cosine = abs(float(c.aim.quaternion @ stage.quaternion))
            off = 2 * math.degrees(math.acos(min(1.0, cosine)))
        hangs = self.released_ns is not None and self.cut_s is None
        row: dict[str, Any] = dict(
            time_s=self.time_s,
            position_m=stage.position_m,
            velocity_m_s=stage.velocity_m_s,
            quaternion=stage.quaternion,
            omega_rad_s=stage.omega_rad_s,
            mass_kg=stage.mass_kg,
            phase=NAMES.index(c.phase),
            order_n=orders.thrust_n,
            thrust_n=self.throttles.thrust_n,
            effective_mass_kg=self.effective_kg,
            lean_deg=self._tilt_deg(stage),
            attitude_error_deg=off,
            rover_position_m=rover.position_m,
            rover_velocity_m_s=rover.velocity_m_s,
            rover_quaternion=rover.quaternion,
            rover_omega_rad_s=rover.omega_rad_s,
            rover_tilt_deg=self._tilt_deg(rover),
            swing_deg=self.swing_deg() if hangs else 0.0,
            leg_deg=[math.degrees(scene.joint(j)) for j in JOINTS],
            wheels_down=self.wheels(),
            bridle_out_m=[scene.rope_state(k).paid_m for k in range(3)],
            bridle_pull_n=[scene.rope_state(k).pull_n for k in range(3)],
            bridles_cut=self.cut_s is not None,
        )  # fmt: skip
        for key, value in row.items():
            self.log.setdefault(key, []).append(np.round(np.asarray(value, float), 9).tolist())


def against_track(track: Any, log: dict[str, list[Any]]) -> Vector:
    """How far this flight is from the real one, at each moment of the real one's record."""
    real = np.array(track)
    flown = np.array(log["position_m"])
    at = np.array([np.interp(real[:, 0], log["time_s"], flown[:, k]) for k in range(3)]).T
    return np.asarray(np.linalg.norm(at - real[:, 1:], axis=1))


def execute(s: Scenario) -> Record:
    run = _Landing(s)
    log, starts, gates = run.log, run.computer.starts, s.gates
    t = s.truth
    period_ns = s.flight.period_us * 1000
    record = Record(
        "sky_crane", s, run.outcome, False, [],
        backend=dict(
            backend="basilisk",
            commit=BASILISK_COMMIT,
            integrator="Basilisk svIntegratorRK4 over MuJoCo 3.17.0",
            step_ns=period_ns // t.steps,
            hanging_step_ns=period_ns // t.hanging_steps,
            contact_step_ns=period_ns // t.contact_steps,
            phases=list(NAMES),
            joints=list(JOINTS),
            wheels=list(WHEELS),
            equations=[
                "stage and rover are bodies of their own in flat gravity, with propellant flow",
                "each bridle a spring and damper that only pulls, over the length paid out",
                "rockers, bogies and a differential between the sides; friction at the wheels",
            ],
            assumptions=[
                "no air: it pushes with 4% of the weight at the start, and less from then on",
                "no plume: jets neither push on the rover nor move the ground",
                "stage and rover cannot touch once they are apart; cut bridles are gone",
                "inertia of the stage falls in step with mass; nothing sloshes",
                "flat, stiff ground of one slope; wheels locked; no sensor error",
            ],
        ),
        telemetry=log,
    )  # fmt: skip
    mass = np.array(log["mass_kg"])
    clock = np.array(log["time_s"])

    def left(phase: str) -> float:
        return float(np.interp(starts[phase], clock, mass))

    results = dict(propellant_left_kg=float(mass[-1]) - s.stage.dry_mass_kg, **run.computer.summary)
    order = [p for p in NAMES if p in starts]
    results |= {
        f"{one}_used_kg": left(one) - left(two)
        for one, two in zip(order, order[1:], strict=False)
    }  # fmt: skip
    record.results = results
    record.checks = [
        Check("books: speed not accounted for", run.books.linear, MOMENTUM_TOL_M_S, "m/s"),
        Check("books: spin not accounted for", run.books.angular, SPIN_TOL_N_M_S, "N m s"),
        Check("books: propellant not accounted for", run.mass_gap_kg, MASS_TOL_KG, "kg"),
    ]
    if run.released_ns is not None:
        results |= dict(peak_bridle_load_n=run.peak_pull_n)
        record.checks += [
            Check("bridles: pull against our own sum", run.pull_gap_n, PULL_TOL_N, "N"),
            Check("bridles: pull against how the rover moved", run.carry_gap_n_s,
                  CARRY_TOL_N_S, "N s"),
        ]  # fmt: skip
    if run.cut_s is None:
        return record

    # Let go. Was the rover on the ground?
    end = {k: np.array(v[-1]) for k, v in log.items()}
    down = sum(run.down_at_cut)
    flew = float(np.linalg.norm((end["position_m"] - end["rover_position_m"])[:2]))
    speed = float(np.linalg.norm(end["rover_velocity_m_s"]))
    dragged = float(np.linalg.norm(end["rover_position_m"] - run.rover_at_cut_m))
    results |= dict(
        cut_s=run.cut_s,
        left_in_bridles_n=float(run.left_n),
        rover_dragged_m=dragged,
        rover_tilt_deg=float(end["rover_tilt_deg"]),
        flew_m=flew,
        box_m=float((run.box_m[1] - run.box_m[0]).max()),
        worst_swing_deg=run.worst_swing_deg,
    )
    record.checks += [
        Check("books: speed of the stage alone not accounted for", run.alone_gap_m_s,
              MOMENTUM_TOL_M_S, "m/s"),
        Check("let go: wheels off the ground", 6.0 - down, 0.0, ""),
        Check("let go: load left in the bridles", float(run.left_n), gates.left_in_bridles_n, "N"),
        Check("vertical flight: width of the box it keeps to", results["box_m"], gates.box_m, "m"),
        Check("rover: moved after it was let go", dragged, gates.dragged_m, "m"),
        Check("rover: tilt at rest", float(end["rover_tilt_deg"]), gates.tilt_deg, "deg"),
        Check("rover: speed at rest", speed, REST_TOL_M_S, "m/s"),
        Check("rover: wheels off the ground at rest", 6.0 - float(end["wheels_down"].sum()),
              0.0, ""),
        Check("stage: short of a safe distance", gates.flies_m - flew, 0.0, "m"),
    ]  # fmt: skip
    if run.touch is not None:
        c = run.touch
        sensed = starts[STOP] - c["time_s"] if STOP in starts else math.inf
        half = _Landing(s, finer=2, repeat=run)
        moved = late = math.inf
        if half.touch is not None:
            moved = float(np.linalg.norm(half.stage_at_touch_m - run.stage_at_touch_m))
            late = abs(half.touch["time_s"] - c["time_s"])
        results |= {f"touch_{k}": v for k, v in c.items()} | dict(
            sensed_after_s=sensed, half_step_moves_m=moved
        )
        record.checks += [
            Check("touch: sink rate from what was planned", abs(c["sink_m_s"] - gates.sink_m_s),
                  gates.sink_off_m_s, "m/s"),
            Check("touch: drift", c["drift_m_s"], gates.drift_m_s, "m/s"),
            Check("touch: legs not locked down", 0.0 if run.legs_at_touch else 1.0, 0.0, ""),
            Check("hanging: swing from straight below", run.worst_swing_deg, gates.swing_deg,
                  "deg"),
            Check("half step: stage moves at the first touch", moved, HALF_STEP_TOL_M, "m"),
            Check("half step: first touch comes sooner or later", late, HALF_STEP_TIME_TOL_S, "s"),
        ]  # fmt: skip
        if s.reference is not None:
            _against_the_real_one(record, s.reference, left(NAMES[0]) - left(HOVER), sensed, flew)
    if run.outcome != "flown_away":
        return record
    if not down:
        record.outcome = "dropped_the_rover"
    elif end["rover_tilt_deg"] > gates.tilt_deg:
        record.outcome = "tipped_over"
    elif speed > REST_TOL_M_S or end["wheels_down"].sum() < 6:
        record.outcome = "not_at_rest"
    else:
        record.outcome, record.achieved = "landed", True
    return record


def _against_the_real_one(
    record: Record, real: Reference, used: float, sensed: float, flew: float
) -> None:
    off = against_track(real.track, record.telemetry)
    rms = float(np.sqrt(np.mean(off**2)))
    record.results |= dict(
        powered_used_kg=used, reference_worst_m=float(off.max()), reference_rms_m=rms
    )
    record.checks += [
        Check("real flight: path, rms difference", rms, real.track_rms_m, "m"),
        Check("real flight: propellant, share it differs by", abs(used / real.used_kg - 1),
              real.used_off, ""),
        Check("real flight: time to sense the ground, difference", abs(sensed - real.sensed_s),
              real.sensed_off_s, "s"),
        Check("real flight: how far the stage flew, share it differs by",
              abs(flew / real.flew_m - 1), real.flew_off, ""),
    ]  # fmt: skip


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, TRUTH, grid, plt

    log = {k: np.array(v) for k, v in record.telemetry.items()}
    s = record.scenario
    assert isinstance(s, Scenario)
    t = log["time_s"]
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{s.name} | {record.outcome}")
    axes[0, 0].plot(t, log["position_m"][:, 2], color=TRUTH, label="flown here")
    if s.reference:
        real = np.array(s.reference.track)
        axes[0, 0].plot(real[:, 0], real[:, 3], "o", ms=3, color=LIMIT, label="Mars 2020")
        axes[0, 0].legend()
    axes[0, 0].set(title="Height of the stage", ylabel="m")
    axes[0, 1].plot(t, log["position_m"][:, :2], label=["east", "north"])
    axes[0, 1].set(title="From the target", ylabel="m")
    axes[0, 1].legend()
    axes[0, 2].plot(t, log["lean_deg"], color=TRUTH)
    axes[0, 2].set(title="Lean of the stage", ylabel="deg")
    axes[1, 0].plot(t, log["thrust_n"] / 1000)
    axes[1, 0].set(title="Thrust of each engine", ylabel="kN")
    late = t >= record.results.get(f"{DEPLOY}_starts_s", t[-1]) - 1
    late &= t <= record.results.get(f"{BURN}_starts_s", t[-1]) + 1
    axes[1, 1].plot(t[late], log["bridle_pull_n"][late] / 1000)
    axes[1, 1].set(title="Pull of each bridle", ylabel="kN")
    axes[1, 2].plot(t[late], log["effective_mass_kg"][late], color=TRUTH, label="held up")
    axes[1, 2].axhline(s.flight.watch.mean_kg, color=LIMIT, label="ground below this")
    axes[1, 2].set(title="Mass that the thrust holds up", ylabel="kg")
    axes[1, 2].legend()
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


ABOUT = About(
    goal="Land a rover from a stage that must not land itself: divert to the site on engines, stop "
    "in the air, lower the rover on ropes that can only pull, notice that it stands, let go of it, "
    "and fly the stage away.",
    equations=(
        Equation(
            "dynamics",
            "Each craft",
            r"m\,\dot v = m\,g + \sum_i T_i + F_{\text{bridles}} + F_{\text{contact}}",
            ("g",),
        ),
        Equation(
            "dynamics",
            "Stage's turning",
            r"I\,\dot\omega = -\omega \times I\,\omega + \sum_i r_i \times T_i",
            ("I",),
        ),
        Equation(
            "dynamics",
            "Pull of a bridle",
            r"F = \max\!\left(0,\ \frac{k\,(\ell - L) + c\,(\dot\ell - \dot L)}{L}\right)",
            ("k", "c"),
        ),
        Equation(
            "dynamics",
            "Propellant",
            r"\dot m = -\sum_i \frac{T_i}{I_{sp}(T_i)\, g_0}",
            (r"I_{sp}",),
        ),
        Equation(
            "control",
            "End of the divert",
            r"r_z(t_1) = h_1, \quad v_z(t_1) = -u_1",
            ("t_1", "h_1", "u_1"),
        ),
        Equation("control", "Slowing", r"\dot v_z = a_s", ("a_s",)),
        Equation("control", "Height", r"a = \omega_h^2\, e + 2\,\omega_h\, \dot e", (r"\omega_h",)),
        Equation(
            "control",
            "Attitude",
            r"\dot\omega = \omega_a^2\, \theta + 2\,\omega_a\, \dot\theta",
            (r"\omega_a",),
        ),
        Equation(
            "control",
            "Rover is down",
            r"\bar m_e < m_d, \quad \sigma(m_e) < s_d \quad (\tau_w)",
            ("m_d", "s_d", r"\tau_w"),
        ),
        Equation(
            "limits",
            "Each engine",
            r"T_{\text{min}} \le T_i \le T_{\text{max}}",
            (r"T_{\text{min}}", r"T_{\text{max}}"),
        ),
        Equation(
            "limits",
            "Change of thrust",
            r"\lvert \dot T_i \rvert \le \dot T_{\text{max}}",
            (r"\dot T_{\text{max}}",),
        ),
        Equation("limits", "Lean", r"\phi \le \phi_{\text{max}}", (r"\phi_{\text{max}}",)),
        Equation("start", "Position", r"r(0) = r_0", ("r_0",)),
        Equation("start", "Velocity", r"v(0) = v_0", ("v_0",)),
        Equation(
            "succeeds",
            "Sink rate at touch",
            r"\lvert v_z + u_t \rvert \le \Delta u",
            ("u_t", r"\Delta u"),
        ),
        Equation(
            "succeeds",
            "Sideways speed at touch",
            r"\lVert v_{xy} \rVert \le v_d",
            ("v_d",),
        ),
        Equation(
            "succeeds",
            "Width of the box the stage keeps to",
            r"\max r_{xy} - \min r_{xy} \le b",
            ("b",),
        ),
        Equation("succeeds", "Swing", r"\psi \le \psi_{\text{max}}", (r"\psi_{\text{max}}",)),
        Equation(
            "succeeds",
            "Load in the bridles when cut",
            r"\sum_j F_j \le F_{\text{cut}}",
            (r"F_{\text{cut}}",),
        ),
        Equation(
            "succeeds", "Tilt at rest", r"\alpha \le \alpha_{\text{max}}", (r"\alpha_{\text{max}}",)
        ),
        Equation("succeeds", "Stage flies away", r"\lVert r_s - r_r \rVert_{xy} \ge d", ("d",)),
    ),
    symbols=(
        Symbol("g", "Gravity", "scenario.gravity_m_s2"),
        Symbol("r_0", "Start", "scenario.initial.position_m"),
        Symbol("v_0", "Starting velocity", "scenario.initial.velocity_m_s"),
        Symbol("I", "Stage inertia at the start", "scenario.stage.inertia_kg_m2"),
        Symbol("k", "Stiffness of a metre of bridle", "scenario.bridles.stiffness_n"),
        Symbol("c", "Damping of a metre of bridle", "scenario.bridles.damping_n_s"),
        Symbol(r"I_{sp}", "Specific impulse, by thrust", "scenario.stage.engines.impulse"),
        Symbol(r"T_{\text{min}}", "Least thrust of an engine", "scenario.stage.engines.least_n"),
        Symbol(r"T_{\text{max}}", "Most thrust of an engine", "scenario.stage.engines.most_n"),
        Symbol(
            r"\dot T_{\text{max}}", "Fastest change of thrust", "scenario.stage.engines.slew_n_s"
        ),
        Symbol("t_1", "Length of the divert", "scenario.flight.approach.duration_s"),
        Symbol("h_1", "Height at its end", "scenario.flight.approach.height_m"),
        Symbol("u_1", "Sink rate at its end", "scenario.flight.approach.sink_m_s"),
        Symbol("a_s", "Slowing", "scenario.flight.deceleration_m_s2"),
        Symbol(r"\omega_h", "Height bandwidth, hanging", "scenario.flight.hanging.height"),
        Symbol(r"\omega_a", "Attitude bandwidth, hanging", "scenario.flight.hanging.attitude"),
        Symbol("m_d", "Mass held up, below", "scenario.flight.watch.mean_kg"),
        Symbol("s_d", "Its spread, below", "scenario.flight.watch.spread_kg"),
        Symbol(r"\tau_w", "Time looked back over", "scenario.flight.watch.window_s"),
        Symbol(r"\phi_{\text{max}}", "Most lean", "scenario.flight.max_lean_deg"),
        Symbol("u_t", "Sink rate at touch", "scenario.gates.sink_m_s"),
        Symbol(r"\Delta u", "Most it may be off", "scenario.gates.sink_off_m_s"),
        Symbol("v_d", "Most sideways speed", "scenario.gates.drift_m_s"),
        Symbol("b", "Widest box", "scenario.gates.box_m"),
        Symbol(r"\psi_{\text{max}}", "Most swing", "scenario.gates.swing_deg"),
        Symbol(r"F_{\text{cut}}", "Most load when cut", "scenario.gates.left_in_bridles_n"),
        Symbol(r"\alpha_{\text{max}}", "Most tilt", "scenario.gates.tilt_deg"),
        Symbol("d", "Least distance flown", "scenario.gates.flies_m"),
    ),
    evidence=(
        "The landing of 18 February 2021: NAIF's reconstructed track, and JPL's and NASA's reports",
        "Momentum, angular momentum and mass, added up apart from the simulation",
        "A half time step",
    ),
    craft=("stage", "rover", "bridles"),
)
PROBLEM = Problem("sky_crane", Scenario, execute, plot, ABOUT)
