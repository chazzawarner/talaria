"""Flight software for a stage that lands a rover on ropes: falls, diverts, slows, sinks steadily,
lowers the rover, feels it touch, lets go and flies away.

It sees navigation of the stage and its own orders, nothing else. No sensor tells it that the rover
is down: it infers that from how little thrust it takes to keep sinking at the same speed.

Heights are of the stage's centre of mass over the landing site.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.optimize import lsq_linear
from scipy.spatial.transform import Rotation
from talaria_contracts import NS_PER_S, STANDARD_GRAVITY_M_S2, RigidNavigation

from .config import NonNegative, Positive, Vec3
from .flip_flight import Plan, Point
from .proximity import steering_torque
from .turning import cross, matrix, turned_from

Vector = NDArray[np.float64]
UP = np.array([0.0, 0.0, 1.0])
NAMES = (
    "free_fall", "warm_up", "turn", "approach", "constant_velocity", "constant_deceleration",
    "throttle_down", "deploy", "ready", "stop", "hover", "burn", "coast",
)  # fmt: skip
(
    FREE_FALL, WARM_UP, TURN, APPROACH, CONSTANT_VELOCITY, CONSTANT_DECELERATION,
    THROTTLE_DOWN, DEPLOY, READY, STOP, HOVER, BURN, COAST,
) = NAMES  # fmt: skip


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Engine(_Model):
    position_m: Vec3  # from the stage's centre of mass, in its axes
    exhaust: Vec3  # which way its exhaust leaves; any length
    lowers: bool  # still burning while the rover is lowered


class Engines(_Model):
    """Fixed to the stage, each with a throttle of its own."""

    least_n: Positive  # as told, when it is in use
    most_n: Positive
    idle_n: NonNegative  # when it is not, but still lit
    slew_n_s: Positive  # how fast its thrust changes
    impulse: tuple[tuple[Positive, Positive], ...] = Field(min_length=2)  # thrust N, Isp s
    layout: tuple[Engine, ...] = Field(min_length=4)

    @model_validator(mode="after")
    def _steers(self) -> Self:
        if not self.idle_n <= self.least_n < self.most_n:
            raise ValueError("engines need idle_n <= least_n < most_n")
        thrusts = [t for t, _ in self.impulse]
        if sorted(set(thrusts)) != thrusts:
            raise ValueError("impulse must be in order of thrust")
        for used in (self.all, self.lowering):
            if len(used) < 4 or np.linalg.matrix_rank(self.arms(used, np.zeros(3)), 1e-3) < 4:
                raise ValueError("the engines cannot lift and turn the stage every way")
        return self

    @property
    def all(self) -> tuple[int, ...]:
        return tuple(range(len(self.layout)))

    @property
    def lowering(self) -> tuple[int, ...]:
        return tuple(k for k in self.all if self.layout[k].lowers)

    @property
    def pushes(self) -> Vector:
        """Which way each pushes, one a row, in the stage's axes."""
        away = np.array([e.exhaust for e in self.layout])
        return np.asarray(-away / np.linalg.norm(away, axis=1)[:, None])

    @property
    def places(self) -> Vector:
        return np.array([e.position_m for e in self.layout])

    def arms(self, used: tuple[int, ...], centre_m: Vector) -> Vector:
        """What a newton of each lifts, and how it turns the craft about a point. One a column."""
        pushes, at = self.pushes[list(used)], self.places[list(used)] - centre_m
        return np.vstack([pushes[:, 2], np.cross(at, pushes).T])

    def flow_kg_s(self, thrust_n: Vector) -> float:
        thrusts, impulses = np.array(self.impulse).T
        each = thrust_n / (np.interp(thrust_n, thrusts, impulses) * STANDARD_GRAVITY_M_S2)
        return float(each.sum())


class Share:
    """Shares a lift and a torque among engines, as evenly as it can (least squares), and within
    what each can do. If they cannot give both, torque comes first."""

    def __init__(self, engines: Engines, used: tuple[int, ...], centre_m: Vector):
        self._e, self._used = engines, list(used)
        self._arms = engines.arms(used, centre_m)
        self._even = np.linalg.pinv(self._arms)
        self._weights = np.array([1e-4, 1.0, 1.0, 1.0])  # newtons against newton metres

    def __call__(self, lift_n: float, torque: Vector) -> Vector:
        e, wanted = self._e, np.array([lift_n, *torque])
        each = self._even @ wanted
        if each.min() < e.least_n or each.max() > e.most_n:
            w = self._weights
            fit = lsq_linear(self._arms * w[:, None], wanted * w, (e.least_n, e.most_n))
            each = np.clip(fit.x, e.least_n, e.most_n)
        out = np.full(len(e.layout), e.idle_n)
        out[self._used] = each
        return out


class WarmUp(_Model):
    thrust_n: Positive  # each engine, whatever the attitude
    duration_s: Positive  # of the warm-up


class Approach(_Model):
    """The divert: to straight above the target, sinking steadily."""

    duration_s: Positive  # of the divert
    height_m: Positive  # at its end
    sink_m_s: Positive  # at its end


class PayOut(_Model):
    lowered_m: Positive  # how much further below the stage the rover ends
    duration_s: Positive  # of paying out
    gathering_s: NonNegative  # speed, at the start of that
    slowing_s: Positive  # at its end
    legs_after_s: NonNegative  # from the rover's release to that of its legs

    @model_validator(mode="after")
    def _slows_within(self) -> Self:
        if self.gathering_s + self.slowing_s > self.duration_s:
            raise ValueError("gathering_s and slowing_s must fit into duration_s")
        return self


class Watch(_Model):
    """The rover is down when, over a while, the thrust asked for holds up too little mass, and has
    settled."""

    starts: Literal["ready", "deploy"] = "ready"
    window_s: Positive  # how long it looks back
    mean_kg: Positive  # below this, and
    spread_kg: Positive  # with a standard deviation below this


class FlyAway(_Model):
    stop_s: Positive  # holding still over the rover, until the bridles are cut
    hover_s: Positive  # and after
    lean_deg: Annotated[float, Field(gt=0, lt=90)]
    turn_s: Positive  # to lean over
    burn_s: Positive  # that included
    thrust_n: Positive  # each engine, nothing correcting it
    bearing_deg: Annotated[float, Field(ge=0, lt=360)]  # which way, from north


class Bandwidths(_Model):
    """Each in radians a second. Every loop is critically damped."""

    attitude: Positive  # turning
    height: Positive  # up and down
    steering: Positive  # along the ground, by leaning


class Flight(_Model):
    period_us: Annotated[int, Field(gt=0)]  # between two orders
    heading_deg: Annotated[float, Field(ge=0, lt=360)]  # of the rover's front, from north
    free_fall_s: Positive  # before any engine is lit
    warm_up: WarmUp  # engines lit, not yet steering
    turn_s: Positive  # to the attitude the divert starts with
    approach: Approach  # the divert
    deceleration_m_s2: Positive  # while slowing to lower the rover
    lowering_from_m: Positive  # where four engines take over
    lowering_sink_m_s: Positive  # from there until the rover is down
    settle_s: Positive  # on four engines, before the rover is let go
    pay_out: PayOut
    deploy_s: Positive  # from letting go to watching for the ground
    watch: Watch
    fly_away: FlyAway
    alone: Bandwidths  # one body, with or without the rover
    hanging: Bandwidths  # two, with ropes between them
    max_lean_deg: Annotated[float, Field(gt=0, lt=80)]  # it never asks for more

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.approach.sink_m_s <= self.lowering_sink_m_s:
            raise ValueError("the approach must end faster than the rover is lowered")
        if self.slowing_from_m > self.approach.height_m:
            raise ValueError("no height is left to slow down in after the approach")
        if self.deploy_s < self.pay_out.duration_s:
            raise ValueError("deploy_s must outlast paying out the bridles")
        return self

    @property
    def slowing_from_m(self) -> float:
        lost = self.approach.sink_m_s**2 - self.lowering_sink_m_s**2
        return self.lowering_from_m + lost / (2 * self.deceleration_m_s2)


@dataclass(frozen=True)
class Known:
    """What the flight software has been told of its craft."""

    engines: Engines
    inertia_kg_m2: Vector  # of the stage, at `inertia_mass_kg`, and in step with mass
    inertia_mass_kg: float
    rover_mass_kg: float
    rover_inertia_kg_m2: Vector  # about its own centre of mass, stowed
    rover_at_m: Vector  # that centre from the stage's
    gravity_m_s2: float


class Turn:
    """From one attitude to another, starting and ending at rest and with no jolt."""

    def __init__(self, start_s: float, span_s: float, one: Vector, other: Vector):
        self._start, self._span, self._one = start_s, span_s, one
        self._by = turned_from(one, other)

    def at(self, t_s: float) -> tuple[Vector, Vector, Vector]:
        """Attitude, turn rate and how fast that grows, the last two in the turned craft's axes."""
        u = min(max((t_s - self._start) / self._span, 0.0), 1.0)
        share = u**3 * (10 - 15 * u + 6 * u**2)
        rate = 30 * u**2 * (1 - u) ** 2 / self._span
        gathers = 60 * u * (1 - u) * (1 - 2 * u) / self._span**2
        turn = Rotation.from_quat(self._one, scalar_first=True) * Rotation.from_rotvec(
            share * self._by
        )
        return turn.as_quat(scalar_first=True), rate * self._by, gathers * self._by


@dataclass(frozen=True)
class Orders:
    thrust_n: tuple[float, ...]  # each engine
    effective_mass_kg: float  # that this thrust would hold up


@dataclass(frozen=True)
class Aim:
    """Where to point: attitude, turn rate, and how fast that grows, the last two in body axes."""

    quaternion: Vector
    omega_rad_s: Vector
    gathers_rad_s2: Vector


class Computer:
    def __init__(self, config: Flight, known: Known):
        self._c, self._k = config, known
        h = math.radians(config.heading_deg)
        self._ahead = np.array([math.sin(h), math.cos(h), 0.0])
        m, rover = known.inertia_mass_kg, known.rover_mass_kg
        self._offset = known.rover_at_m
        self._joined = m, known.inertia_kg_m2, rover, known.rover_inertia_kg_m2
        self.phase = FREE_FALL
        self.starts: dict[str, float] = {}
        self._plan: Plan | None = None
        self._leg = Point(np.zeros(3), np.zeros(3), np.zeros(3), np.zeros(3))
        self._from = 0.0  # when that leg was laid down
        self._turn: Turn | None = None
        self._share: dict[tuple[bool, bool, int], Share] = {}
        self._seen: deque[float] = deque(
            maxlen=max(1, round(config.watch.window_s * 1e6 / config.period_us))
        )
        self.aim: Aim | None = None  # what it last steered towards
        self.reference: Point | None = None

    # What it carries

    @property
    def mated(self) -> bool:
        return NAMES.index(self.phase) < NAMES.index(DEPLOY)

    @property
    def carrying(self) -> bool:
        """The rover's weight is on the engines, as far as it knows."""
        return NAMES.index(self.phase) < NAMES.index(STOP)

    @property
    def _hanging(self) -> bool:
        return self.phase in (DEPLOY, READY)

    @property
    def _on_four(self) -> bool:
        return NAMES.index(self.phase) >= NAMES.index(THROTTLE_DOWN)

    def _body(self, stage_kg: float) -> tuple[float, Vector, Vector]:
        """Mass, centre of mass from the stage's, and inertia of what the engines turn."""
        whole, inertia, rover, other = self._joined
        own = inertia * stage_kg / whole
        if not self.mated:
            return stage_kg, np.zeros(3), own
        total, r = stage_kg + rover, self._offset
        pair = stage_kg * rover / total * (r @ r * np.eye(3) - np.outer(r, r))
        return total, rover / total * r, own + other + pair

    # When to do what

    def _enter(self, phase: str, t: float, nav: RigidNavigation) -> None:
        c = self._c
        self.phase, self.starts[phase], self._turn = phase, t, None
        here, v = nav.position_m, nav.velocity_m_s
        stay = np.array([0.0, 0.0, here[2]])
        still = np.zeros(3)
        if phase == TURN:
            self._turn = Turn(t, c.turn_s, nav.quaternion, self._facing(-v))
        elif phase == APPROACH:
            z = matrix(nav.quaternion)[:, 2]
            leaning = self._k.gravity_m_s2 * np.array([z[0] / z[2], z[1] / z[2], 0.0])
            a = c.approach
            to = Point(a.height_m * UP, -a.sink_m_s * UP, still, still)
            self._plan = Plan(t, a.duration_s, Point(here, v, leaning, still), to)
        elif phase == CONSTANT_VELOCITY:
            self._leg = Point(stay, -c.approach.sink_m_s * UP, still, still)
        elif phase == CONSTANT_DECELERATION:
            self._leg = Point(stay, -c.approach.sink_m_s * UP, c.deceleration_m_s2 * UP, still)
        elif phase in (THROTTLE_DOWN, DEPLOY, READY):
            at = stay if phase == THROTTLE_DOWN else self._along_leg(t).position_m
            self._leg = Point(at, -c.lowering_sink_m_s * UP, still, still)
        elif phase == STOP:
            self._leg = Point(np.array(here), still, still, still)
        elif phase == BURN:
            b, lean = (math.radians(x) for x in (c.fly_away.bearing_deg, c.fly_away.lean_deg))
            over = np.array([math.sin(b), math.cos(b), 0.0])
            to_q = self._facing(math.sin(lean) * over + math.cos(lean) * UP)
            self._turn = Turn(t, c.fly_away.turn_s, nav.quaternion, to_q)
        self._from = t  # hovering goes on with the leg of the stop, which stands still

    def _along_leg(self, t: float) -> Point:
        s, leg = t - self._from, self._leg
        a = leg.acceleration_m_s2
        return Point(leg.position_m + leg.velocity_m_s * s + a * s**2 / 2,
                     leg.velocity_m_s + a * s, a, np.zeros(3))  # fmt: skip

    def _next(self, t: float, nav: RigidNavigation) -> bool:
        """Whether the phase is over. The clock is compared to the nearest period."""
        c, height = self._c, float(nav.position_m[2])
        past = t - self.starts[self.phase] + c.period_us / 2e6
        lasts = {
            FREE_FALL: c.free_fall_s, WARM_UP: c.warm_up.duration_s, TURN: c.turn_s,
            APPROACH: c.approach.duration_s, THROTTLE_DOWN: c.settle_s, DEPLOY: c.deploy_s,
            STOP: c.fly_away.stop_s, HOVER: c.fly_away.hover_s, BURN: c.fly_away.burn_s,
        }  # fmt: skip
        if self.phase in lasts and not (self.phase == DEPLOY and self._down):
            return past >= lasts[self.phase]
        if self.phase == CONSTANT_VELOCITY:
            return height <= c.slowing_from_m
        if self.phase == CONSTANT_DECELERATION:
            return -float(nav.velocity_m_s[2]) <= c.lowering_sink_m_s
        return self._down

    @property
    def _down(self) -> bool:
        """What the watch says. Until its window is full it says nothing."""
        w, seen = self._c.watch, self._seen
        if len(seen) < (seen.maxlen or 1):
            return False
        return float(np.mean(seen)) < w.mean_kg and float(np.std(seen)) < w.spread_kg

    def _advance(self, t: float, nav: RigidNavigation) -> None:
        if not self.starts:
            self._enter(FREE_FALL, t, nav)
        while self.phase != COAST and self._next(t, nav):
            down = self.phase == DEPLOY and self._down
            following = STOP if down else NAMES[NAMES.index(self.phase) + 1]
            self._enter(following, t, nav)

    # Which way to face

    def _facing(self, up: Vector) -> Vector:
        """The stage's own up along `up`, its front as nearly as may be to the heading."""
        z = up / np.linalg.norm(up)
        y = cross(z, self._ahead)
        y /= np.linalg.norm(y)
        axes = np.array([cross(y, z), y, z]).T
        return np.asarray(Rotation.from_matrix(axes).as_quat(scalar_first=True))

    def _turning(self, to: Point, q: Vector) -> Vector:
        """How fast the planned attitude turns, in its own axes."""
        push = to.acceleration_m_s2 + self._k.gravity_m_s2 * UP
        size = float(np.linalg.norm(push))
        axes = matrix(q)
        z = push / size
        slews = (to.jerk_m_s3 - z * (z @ to.jerk_m_s3)) / size
        # About z it turns so that the front stays over the heading: y stays level across it.
        y = cross(z, self._ahead)
        dy = cross(slews, self._ahead)
        long = float(np.linalg.norm(y))
        y, dy = y / long, dy / long
        dy -= y * (y @ dy)
        x = cross(y, z)
        world = cross(z, slews) + z * float(-x @ dy)
        return np.asarray(axes.T @ world)

    # What it does

    def command(self, nav: RigidNavigation) -> Orders:
        t, c, k = nav.time_ns / NS_PER_S, self._c, self._k
        self._advance(t, nav)
        n = len(k.engines.layout)
        self.aim = self.reference = None
        if self.phase in (FREE_FALL, COAST):
            return Orders((0.0,) * n, 0.0)
        if self.phase == WARM_UP:
            return self._told(np.full(n, c.warm_up.thrust_n), nav)
        body = matrix(nav.quaternion)
        mass, centre, inertia = self._body(nav.mass_kg)
        lifted = nav.mass_kg + (k.rover_mass_kg if self.carrying else 0.0)
        gains = c.hanging if self._hanging else c.alone
        if self._turn is not None:
            aim = Aim(*self._turn.at(t))
            lift = lifted * k.gravity_m_s2 / max(0.5, float(body[2, 2]))
            if self.phase == BURN:
                lift = float(k.engines.pushes[list(k.engines.lowering), 2].sum())
                lift *= c.fly_away.thrust_n
        else:
            assert self.phase != APPROACH or self._plan is not None
            to = self._plan.at(t) if self.phase == APPROACH and self._plan else self._along_leg(t)
            self.reference = to
            off, slip = to.position_m - nav.position_m, to.velocity_m_s - nav.velocity_m_s
            w = np.array([gains.steering, gains.steering, gains.height])
            push = to.acceleration_m_s2 + w**2 * off + 2 * w * slip + k.gravity_m_s2 * UP
            aim = self._leaning(push, to)
            lift = lifted * max(0.0, float(push @ body[:, 2]))
        self.aim = aim
        torque = steering_torque(
            inertia, nav.omega_rad_s, turned_from(nav.quaternion, aim.quaternion),
            aim.omega_rad_s - nav.omega_rad_s, aim.gathers_rad_s2, gains.attitude,
        )  # fmt: skip
        key = self._on_four, self.mated, round(nav.mass_kg) if self.mated else 0
        if key not in self._share:
            used = k.engines.lowering if self._on_four else k.engines.all
            self._share[key] = Share(k.engines, used, centre)
        return self._told(self._share[key](lift, torque), nav)

    def _leaning(self, push: Vector, to: Point) -> Aim:
        up = max(float(push[2]), 0.1 * self._k.gravity_m_s2)
        level = np.array([push[0], push[1], 0.0])
        most = up * math.tan(math.radians(self._c.max_lean_deg))
        level *= min(1.0, most / max(float(np.linalg.norm(level)), 1e-9))
        q = self._facing(level + up * UP)
        return Aim(q, self._turning(to, q), np.zeros(3))

    def _told(self, each: Vector, nav: RigidNavigation) -> Orders:
        world = matrix(nav.quaternion) @ (each @ self._k.engines.pushes)
        holds = float(world[2]) / self._k.gravity_m_s2
        starts = NAMES.index(READY if self._c.watch.starts == "ready" else DEPLOY)
        if starts <= NAMES.index(self.phase) <= NAMES.index(READY):
            self._seen.append(holds)
        return Orders(tuple(float(x) for x in each), holds)

    @property
    def summary(self) -> dict[str, Any]:
        return {f"{k}_starts_s": v for k, v in self.starts.items()}
