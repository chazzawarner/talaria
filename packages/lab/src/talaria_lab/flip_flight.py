"""Flight software for a craft that falls belly first, flips and comes down on its engines.

It sees navigation and a switch on each catch pin. Flaps steer the fall. Then engines light, turn
the craft upright, and D'Souza's law takes it from waypoint to waypoint on fewer and fewer of them.

It works in the axes of the place it is going: along the tower's arms, across them, and up. Lengths
are to where the craft's catch pins would be if it stood upright.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Annotated, Any, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial.transform import Rotation
from talaria_contracts import NS_PER_S, RigidNavigation
from talaria_dsouza import Arrival, acceleration

from .air import Air, Shape, Surfaces
from .config import NonNegative, Positive, Vec3
from .gimbal import Cluster, point
from .turning import cross

Vector = NDArray[np.float64]
UP = np.array([0.0, 0.0, 1.0])
FALL, FLIP, CAPTURE, SHUT_DOWN = "fall", "flip", "capture", "shut_down"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Fall(_Model):
    """Belly down and nose along the arms, leaning a little to steer."""

    along_speed_m_s: float  # to hold, and
    along_at_ignition_m: float  # where to be when the engines light
    position_bandwidth_rad_s: Positive
    attitude_bandwidth_rad_s: Positive
    max_tilt_deg: Positive


class Flip(_Model):
    ignition_height_m: Positive  # of the pins above the arms
    light_every_s: NonNegative  # the engines start one after another
    begin_s: NonNegative  # from the first engine lit to the turn's start
    duration_s: Positive  # of the turn
    past_upright_deg: Annotated[float, Field(ge=0, le=45)]  # leaning back, to lose speed along
    throttle: Annotated[float, Field(gt=0, le=1)]


class Phase(_Model):
    """Fly to a place and velocity by D'Souza's law, on so many engines, in a set time."""

    name: Annotated[str, Field(pattern=r"^[a-z_]+$")]
    engines: Annotated[int, Field(ge=1)]
    # Along, across and above the arms. Along may be left out: then it is wherever the craft gets to
    # with the least jerk.
    target_m: tuple[float | None, float, float]
    velocity_m_s: Vec3
    push_m_s2: tuple[float, float] = (0.0, 0.0)  # to be speeding up by at the end, along and across
    duration_s: Positive


class Capture(_Model):
    engines: Annotated[int, Field(ge=1)]
    descent_speed_m_s: Positive
    speed_gain_per_s: Positive
    position_bandwidth_rad_s: Positive
    max_lean_deg: Positive
    # The most it may take, from the first touch, to stand up and stop turning on its last engine.
    steady_s: Positive


class Flight(_Model):
    period_ms: Annotated[int, Field(gt=0)]
    fall: Fall
    flip: Flip
    phases: tuple[Phase, ...] = Field(min_length=1)
    capture: Capture
    # With which a phase's plan is followed: along the ground by leaning, and upward by throttle.
    position_bandwidth_rad_s: Positive
    height_bandwidth_rad_s: Positive
    max_lean_deg: Positive
    attitude_bandwidth_rad_s: Positive
    roll_bandwidth_rad_s: Positive  # engines near the axis roll a craft slowly
    max_turn_rate_deg_s: Positive  # outside the flip

    @model_validator(mode="after")
    def _phases_differ(self) -> Self:
        names = [p.name for p in self.phases]
        if len(set(names)) < len(names) or {FALL, FLIP, CAPTURE, SHUT_DOWN} & set(names):
            raise ValueError("each phase needs a name of its own, and none of the built-in ones")
        return self


@dataclass(frozen=True)
class Known:
    """What the flight software has been told of its craft and where it is going."""

    shape: Shape
    air: Air
    engines: Cluster
    centre_of_mass_m: float  # from the tail, as are the pins
    pins_m: float
    inertia_kg_m2: tuple[float, float, float]  # at `inertia_mass_kg`, and in step with mass
    inertia_mass_kg: float
    roll_torque_n_m: float
    arms_m: Vector  # the middle of the rails
    along: Vector  # which way the arms point
    gravity_m_s2: float


@dataclass(frozen=True)
class Orders:
    lit: tuple[int, ...]
    throttle: float
    swivel_rad: tuple[tuple[float, float], ...]
    folds_rad: tuple[float, ...]
    roll_n_m: float


@dataclass(frozen=True)
class Point:
    position_m: Vector
    velocity_m_s: Vector
    acceleration_m_s2: Vector
    jerk_m_s3: Vector


class Plan:
    """The flight of one phase, laid down as it starts, by D'Souza's law upward and by least jerk
    along the ground.

    Thrust answers at once, so upward the acceleration may jump and D'Souza's law, a straight line
    in time, is flown as it stands. A lean takes time to come and go. Least jerk starts from the
    acceleration that the present lean gives and ends with the one asked for."""

    def __init__(self, start_s: float, span_s: float, now: Point, to: Point):
        self._start, self._span = start_s, span_s
        here, v, there, w = (now.position_m, now.velocity_m_s, to.position_m, to.velocity_m_s)
        self._law = np.zeros((6, 3))  # position as a polynomial in time, lowest power first
        self._law[:3] = [here, v, now.acceleration_m_s2 / 2]
        s = span_s
        gap = there - here - v * s - now.acceleration_m_s2 * s**2 / 2
        slip = w - v - now.acceleration_m_s2 * s
        more = to.acceleration_m_s2 - now.acceleration_m_s2
        self._law[3] = (10 * gap - 4 * slip * s + more * s**2 / 2) / s**3
        self._law[4] = (-15 * gap + 7 * slip * s - more * s**2) / s**4
        self._law[5] = (6 * gap - 3 * slip * s + more * s**2 / 2) / s**5
        first = acceleration(here, v, Arrival(there, w), span_s)
        last = (2 * v + 4 * w) / s - 6 * (there - here) / s**2
        self._law[2:, 2] = [first[2] / 2, (last - first)[2] / (6 * s), 0.0, 0.0]

    def at(self, t_s: float) -> Point:
        x = min(max(t_s - self._start, 0.0), self._span)
        out, law = [], self._law
        for _ in range(4):
            out.append(np.asarray(x ** np.arange(len(law)) @ law))
            law = law[1:] * np.arange(1, len(law))[:, None]
        return Point(*out)


class Computer:
    def __init__(self, config: Flight, known: Known):
        self._c, self._k = config, known
        self._surfaces = Surfaces(known.shape, known.centre_of_mass_m)
        across = np.cross(UP, known.along)
        self.axes = np.array([known.along, across, UP])  # one a row
        self.names = [FALL, FLIP, *(p.name for p in config.phases), CAPTURE, SHUT_DOWN]
        self.phase = FALL
        self.starts: dict[str, float] = {}
        self._plan: Plan | None = None
        self._arrive_s = 0.0
        self._from = 0.0
        below = known.centre_of_mass_m - known.engines.pivot_height_m
        self._last_nose = self._standing(config.capture.engines)[1].apply(UP)
        self._still_m = known.inertia_kg_m2[1] / known.inertia_mass_kg / below
        self._thrust_n, self._line = 0.0, UP
        pairs = (known.shape.forward, known.shape.aft)
        self._most = np.radians([p.folded_deg for p in pairs for _ in range(2)])
        self._folds = self._most / 2
        self._first_touch_s: float | None = None

    # Where it is

    def _here(self, nav: RigidNavigation) -> tuple[Vector, Vector]:
        """Where the pins would be if it stood as it will on the arms, and how fast that moves.

        Once the engines steer, it is reckoned from the point on the axis that a push at the engines
        does not move sideways at first: it swings the tail out and the nose in, and here they
        cancel. A craft steered by its centre of mass starts every correction the wrong way."""
        k = self._k
        ahead, nose = 0.0, UP
        if self.phase not in (FALL, FLIP):
            ahead, nose = self._still_m, self._last_nose
        body = Rotation.from_quat(nav.quaternion, scalar_first=True)
        point = nav.position_m + ahead * body.apply(UP)
        moving = nav.velocity_m_s + body.apply(cross(nav.omega_rad_s, ahead * UP))
        up_to_pins = (k.pins_m - k.centre_of_mass_m - ahead) * nose
        return self.axes @ (point - k.arms_m) + up_to_pins, self.axes @ moving

    def _standing(self, engines: int) -> tuple[Vector, Rotation]:
        """The line that so many engines push along when nothing turns the craft, in body axes: from
        their middle through the centre of mass. And the turn that brings that line upright."""
        middle = np.mean(self._k.engines.positions_m[:engines], axis=0)
        line = np.array([*-middle, self._k.centre_of_mass_m - self._k.engines.pivot_height_m])
        line /= np.linalg.norm(line)
        about = np.cross(line, UP)
        size = float(np.linalg.norm(about))
        return line, Rotation.from_rotvec(about * (math.asin(size) / max(size, 1e-12)))

    def _enter(self, phase: str, t: float) -> None:
        self.phase, self.starts[phase], self._plan = phase, t, None

    def _advance(self, t: float, here: Vector, pressed: tuple[bool, ...]) -> None:
        c, half = self._c, self._c.period_ms / 2000
        if not self.starts:
            self._enter(FALL, t)
        if self.phase == FALL and here[2] <= c.flip.ignition_height_m:
            self._enter(FLIP, t)
            self._arrive_s = t + c.flip.begin_s + c.flip.duration_s
        while self.phase not in (FALL, CAPTURE, SHUT_DOWN) and t >= self._arrive_s - half:
            self._enter(self.names[self.names.index(self.phase) + 1], t)
            if self.phase != CAPTURE:
                self._arrive_s += self._flying.duration_s
        if self.phase == CAPTURE:
            if self._first_touch_s is None and any(pressed):
                self._first_touch_s = t
            # Even if it has bounced clear just then: the time runs from the first touch.
            if self._first_touch_s is not None and t - self._first_touch_s > c.capture.steady_s:
                self._enter(SHUT_DOWN, t)

    @property
    def _flying(self) -> Phase:
        return self._c.phases[self.names.index(self.phase) - 2]

    @property
    def _engines_next(self) -> int:
        k = self.names.index(self.phase) - 1
        return self._c.phases[k].engines if k < len(self._c.phases) else self._c.capture.engines

    # What it wants

    def _planned(self, t: float, here: Vector, v: Vector, leaning: Vector) -> Point:
        """Where the craft should be now, and how it should be moving. Laid down once, as the phase
        starts, and then flown with feedback: asked again and again, a law calls for ever more as
        its time runs out, faster than a craft this slow to turn can follow."""
        p, zero = self._flying, np.zeros(3)
        if self._plan is None:
            left = self._arrive_s - t
            speed, push = np.array(p.velocity_m_s), np.array([*p.push_m_s2, 0.0])
            free = here + (v + speed) / 2 * left + (leaning - push) * left**2 / 12
            there = [free[0] if p.target_m[0] is None else p.target_m[0], *p.target_m[1:]]
            to = Point(np.array(there), speed, push, zero)
            self._plan = Plan(t, left, Point(here, v, leaning, zero), to)
        return self._plan.at(t)

    def _wanted(self, here: Vector, v: Vector, leaning: Vector, to: Point) -> Vector:
        """The acceleration to ask for. Thrust answers at once. A lean takes time to come, so level
        flight is steered by its rate of change, from the acceleration the present lean gives."""
        c = self._c
        w = (
            c.capture.position_bandwidth_rad_s
            if self.phase == CAPTURE
            else c.position_bandwidth_rad_s
        )
        late = 2 / c.attitude_bandwidth_rad_s
        off, slip = to.position_m - here, to.velocity_m_s - v
        high = c.height_bandwidth_rad_s
        out = to.acceleration_m_s2 + high**2 * off + 2 * high * slip
        jerk = (
            to.jerk_m_s3 + 3 * w * (to.acceleration_m_s2 - leaning) + 3 * w**2 * slip + w**3 * off
        )
        out[:2] = (leaning + late * jerk)[:2]
        if self.phase == CAPTURE:
            out[2] = c.capture.speed_gain_per_s * slip[2]
        return np.asarray(out)

    def _capped(self, level: Vector, lean_deg: float, up: float) -> Vector:
        most = up * math.tan(math.radians(lean_deg))
        return level * min(1.0, most / max(float(np.linalg.norm(level)), 1e-9))

    def _facing(self, nose: Vector) -> Rotation:
        """Nose along `nose`, and the belly as nearly as may be away from the tower."""
        z = nose / np.linalg.norm(nose)
        y = cross(z, self.axes[0])
        y /= np.linalg.norm(y)
        return Rotation.from_matrix(np.array([cross(y, z), y, z]).T)

    def _pitched(self, angle: float, bank: float = 0.0) -> Rotation:
        """Belly down with the nose along the arms at 0, upright at a quarter turn, then rolled
        about the line it flies along."""
        along, _, up = self.axes
        z = math.cos(angle) * along + math.sin(angle) * up
        x = math.sin(angle) * along - math.cos(angle) * up
        level = Rotation.from_matrix(np.array([x, cross(z, x), z]).T)
        return Rotation.from_rotvec(bank * along) * level

    # What it does

    def command(self, nav: RigidNavigation, pressed: tuple[bool, ...]) -> Orders:
        t, c, k = nav.time_ns / NS_PER_S, self._c, self._k
        here, v = self._here(nav)
        self._advance(t, here, pressed)
        here, v = self._here(nav)
        body = Rotation.from_quat(nav.quaternion, scalar_first=True)
        wind = body.inv().apply(nav.velocity_m_s - np.array(k.air.wind_m_s))
        density = k.air.density(float(nav.position_m[2]))
        inertia = np.array(k.inertia_kg_m2) * nav.mass_kg / k.inertia_mass_kg
        n = len(k.engines.positions_m)

        if self.phase == SHUT_DOWN:
            return Orders((), 0.0, ((0.0, 0.0),) * n, tuple(self._most), 0.0)
        if self.phase == FALL:
            torque = self._turn(body, self._steer(here, v, density, nav.mass_kg), nav, inertia,
                                bandwidth=c.fall.attitude_bandwidth_rad_s)  # fmt: skip
            self._trim(density, wind, nav.omega_rad_s, torque)
            return Orders((), 0.0, ((0.0, 0.0),) * n, tuple(self._folds), 0.0)

        # Nose up: the forward flaps spread and the aft ones fold. Then all fold.
        spread = (
            self.phase == FLIP and t - self.starts[FLIP] < c.flip.begin_s + c.flip.duration_s / 2
        )
        self._folds = np.where([spread, spread, False, False], 0.0, self._most)
        push, drag_turn = self._surfaces.load(density, wind, nav.omega_rad_s, self._folds)
        lit = tuple(range(n))
        below = k.centre_of_mass_m - k.engines.pivot_height_m
        if self.phase == FLIP:
            since = t - self.starts[FLIP]
            lit = tuple(i for i in range(n) if since >= i * c.flip.light_every_s - 1e-9)
            x = float(np.clip((since - c.flip.begin_s) / c.flip.duration_s, 0, 1))
            if since < c.period_ms / 2000:
                self._from = math.asin(float(np.clip(body.apply(UP) @ UP, -1, 1)))
            sweep = math.pi / 2 + math.radians(c.flip.past_upright_deg) - self._from
            # A turn that speeds up and slows down as a sine does: gentle at both ends.
            angle = self._from + sweep * (1 - math.cos(math.pi * x)) / 2
            rate = sweep * math.pi / 2 * math.sin(math.pi * x) / c.flip.duration_s
            gain = sweep * math.pi**2 / 2 * math.cos(math.pi * x) / c.flip.duration_s**2
            moving = 0 < x < 1
            # Turning nose up is about minus the across axis.
            about = -self.axes[1]
            torque = self._turn(
                body, self._pitched(angle), nav, inertia,
                rate=rate * about * moving, gain=gain * about * moving,
            )  # fmt: skip
            thrust = c.flip.throttle * len(lit) * k.engines.thrust_n
        else:
            zero, gravity = np.zeros(3), k.gravity_m_s2 * UP
            # The engines hold against the air's turning, and that too pushes the craft sideways.
            hold = np.array([drag_turn[1], -drag_turn[0], 0.0]) / below
            air = self.axes @ body.apply(push + hold) / nav.mass_kg
            leaning = self._thrust_n / nav.mass_kg * (self.axes @ body.apply(self._line)) + air
            if self.phase == CAPTURE:
                to = Point(zero, np.array([0.0, 0.0, -c.capture.descent_speed_m_s]), zero, zero)
                engines, lean = c.capture.engines, c.capture.max_lean_deg
            else:
                to = self._planned(t, here, v, leaning)
                engines, lean = self._flying.engines, c.max_lean_deg
            lit = lit[:engines]
            # The craft leans to stand on engines that are to one side.
            # It starts to lean for the next phase's engines a little before the others go out.
            soon = engines
            if self.phase != CAPTURE and self._arrive_s - t < 1 / c.attitude_bandwidth_rad_s:
                soon = self._engines_next
            line, stand = self._standing(soon)
            push_line, self._line = self.axes @ body.apply(line), line
            wanted = self._wanted(here, v, leaning, to)
            aim = wanted + gravity - air
            # Engines push no less than so much and no more: lean by what they will really give.
            most = len(lit) * k.engines.thrust_n / nav.mass_kg
            aim[2] = np.clip(aim[2], k.engines.least_throttle * most, most)
            aim[:2] = self._capped(aim[:2], lean, aim[2])
            torque = self._turn(body, self._facing(self.axes.T @ aim) * stand, nav, inertia)
            if self._first_touch_s is not None:
                # The arms have it now. Stand up and stop turning, or it hangs there and swings.
                torque = self._turn(body, self._facing(UP), nav, inertia)
            thrust = nav.mass_kg * float((wanted + gravity - air) @ push_line)
        torque -= drag_turn
        throttle, swivels = point(k.engines, below, list(lit), thrust, torque)
        self._thrust_n = throttle * len(lit) * k.engines.thrust_n
        roll = 0.0
        if len(lit) == 1:
            roll = float(np.clip(torque[2], -k.roll_torque_n_m, k.roll_torque_n_m))
        return Orders(
            lit, throttle, tuple((float(a), float(b)) for a, b in swivels), tuple(self._folds), roll
        )

    def _steer(self, here: Vector, v: Vector, density: float, mass_kg: float) -> Rotation:
        """Lean so that the air, which pushes out of the back, pushes towards the line to fly.
        Pitch does it well. A bank does little: it turns the flaps, but a round hull banked is the
        same."""
        c = self._c.fall
        left = max(0.0, (here[2] - self._c.flip.ignition_height_m) / max(-v[2], 1.0))
        line = np.array([c.along_at_ignition_m - c.along_speed_m_s * left, 0.0])
        w = c.position_bandwidth_rad_s
        out = w**2 * (line - here[:2]) + 2 * w * (np.array([c.along_speed_m_s, 0.0]) - v[:2])
        # Less what the air, and any wind, would do to it lying level.
        level = self._pitched(0.0)
        through = level.inv().apply(self.axes.T @ v - np.array(self._k.air.wind_m_s))
        push = self._surfaces.load(density, through, np.zeros(3), self._folds)[0]
        out -= (self.axes @ level.apply(push))[:2] / mass_kg
        out = self._capped(out, c.max_tilt_deg, self._k.gravity_m_s2) / self._k.gravity_m_s2
        return self._pitched(-math.atan(out[0]), -math.atan(out[1]))

    def _trim(self, density: float, wind: Vector, omega: Vector, torque: Vector) -> None:
        """Move the flaps from where they are to where they give the torque: one Newton step a call,
        and of the ways to do it the one that keeps them nearest half folded."""
        s, folds, step = self._surfaces, self._folds, 1e-3
        now = s.load(density, wind, omega, folds)[1]
        alone = s.flaps(density, wind, omega, folds)
        slopes = ((s.flaps(density, wind, omega, folds + step) - alone) / step).T  # 3 by 4
        scale = 1e6
        a = np.vstack([slopes / scale, 0.3 * np.eye(4)])
        b = np.r_[(torque - now) / scale, 0.3 * 0.1 * (self._most / 2 - folds)]
        self._folds = np.clip(folds + np.linalg.lstsq(a, b, rcond=None)[0], 0.0, self._most)

    def _turn(
        self, body: Rotation, to: Rotation, nav: RigidNavigation, inertia: Vector,
        bandwidth: float | None = None, rate: Vector | None = None, gain: Vector | None = None,
    ) -> Vector:  # fmt: skip
        """The torque that turns the craft to an attitude, or along with one that moves."""
        w = bandwidth or self._c.attitude_bandwidth_rad_s
        error = (body.inv() * to).as_rotvec()
        most = 2 * math.radians(self._c.max_turn_rate_deg_s) / w
        error *= min(1.0, most / max(float(np.linalg.norm(error)), 1e-9))
        zero = np.zeros(3)
        ahead = body.inv().apply(np.stack([zero if x is None else x for x in (rate, gain)]))
        omega = nav.omega_rad_s
        each = np.array([w, w, min(w, self._c.roll_bandwidth_rad_s)])
        wanted = each**2 * error + 2 * each * (ahead[0] - omega) + ahead[1]
        return np.asarray(inertia * wanted + cross(omega, inertia * omega))

    @property
    def summary(self) -> dict[str, Any]:
        return {f"{k}_starts_s": v for k, v in self.starts.items()}
