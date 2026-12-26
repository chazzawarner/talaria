"""Flight software for a craft that must meet, and then stop, another that tumbles.

It sees only navigation. It works out how the other will turn, flies a smooth path to a place that
turns with it, closes in along a line fixed to it, and once the two are held together brings them to
rest.
Vectors here are along axes that do not turn, and places are from the middle of the other craft, the
client, unless it says otherwise. The client's x axis points at whoever comes for it, and the two
meet as docked craft do: noses together, z axes the same way.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Self

import numpy as np
from numpy.polynomial import Polynomial
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, model_validator
from talaria_contracts import NS_PER_S, RigidNavigation

from .config import NonNegative, Positive, Vec3
from .control import lvlh
from .proximity import Straight, joined, steering_torque
from .thrusters import Allocator, Thrusters
from .turning import cross, matrix

Vector = NDArray[np.float64]
FACING = np.diag([-1.0, -1.0, 1.0])  # half a turn about z: noses meet, z axes agree
AHEAD = np.array([1.0, 0.0, 0.0])
PLAN_STEP_S = 0.5  # between the moments at which a path is looked at
LEAST_LOOKS = 60  # however short it is, to add up its push
STAGES = ("holding", "meeting", "closing_in")
STOPPING, STEADYING = "stopping", "steadying"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Meeting(_Model):
    """A smooth way from the hold to a place that turns with the client. When to arrive is chosen
    for the least pushing."""

    earliest_s: Positive
    latest_s: Positive
    keep_out_m: Positive  # between centres, all the way
    acceleration_m_s2: Positive  # the most that it may ask for
    renew_s: Positive = 10.0  # a tumble is only roughly foreseen, so the path is redrawn this often

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.latest_s < self.earliest_s:
            raise ValueError("latest_s must not come before earliest_s")
        return self


class TumbleFlight(_Model):
    hold_m: Vec3  # the servicer from the client, in the client's LVLH_ROTATING
    hold_s: Positive
    meeting: Meeting
    # Between the servicer's deck and the client's near face.
    final_m: Positive  # where the meeting ends and the straight way in starts
    trigger_m: Positive  # where the arms start to close,
    envelope_m: Positive  # if the client is no further than this off the way in
    speed_m_s: Positive  # on the way in
    acceleration_m_s2: Positive  # in which it is gathered
    bandwidth_rad_s: Positive
    attitude_bandwidth_rad_s: Positive
    # From the trigger until the client is touched. The real one lets go at the trigger.
    steers_while_enclosing: bool = False

    @model_validator(mode="after")
    def _comes_closer(self) -> Self:
        if self.final_m <= self.trigger_m:
            raise ValueError("final_m must be further out than trigger_m")
        return self


class StopFlight(_Model):
    """What the pair does once held: slows evenly to rest among its LVLH axes, and stays so."""

    rest_s: NonNegative  # first, untouched
    slowing_deg_s2: Positive
    bandwidth_rad_s: Positive
    steady_s: Positive


@dataclass(frozen=True)
class Body:
    """A craft as flight software believes it to be."""

    mass_kg: float
    inertia: Vector  # the whole matrix


def gathers(spin: Vector, inertia: Vector) -> Vector:
    """How the turn rate of a body that nothing pushes changes, by Euler's equation, in its axes."""
    return np.asarray(np.linalg.solve(inertia, -cross(spin, inertia @ spin)))


def turn_by(rotvec: Vector) -> Vector:
    """The matrix of a turn about one line."""
    angle = math.sqrt(float(rotvec @ rotvec))
    if angle < 1e-12:
        return np.eye(3)
    u, s = rotvec / angle, math.sin(angle / 2)
    return matrix([math.cos(angle / 2), *(u * s)])


def least_turn(a: Vector, b: Vector) -> Vector:
    """The matrix of the smallest turn that takes one direction to another."""
    axis = cross(a, b)
    s = math.sqrt(float(axis @ axis))
    return turn_by(axis / s * math.atan2(s, float(a @ b))) if s > 1e-12 else np.eye(3)


def turn_between(one: Vector, other: Vector) -> Vector:
    """What turns the first attitude into the second, as a rotation vector in the first's axes."""
    m = one.T @ other
    axis = np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]]) / 2
    s, c = math.sqrt(float(axis @ axis)), (float(np.trace(m)) - 1) / 2
    if s < 1e-6 and c < 0:  # half a turn, either way round: the line is all that is left to find
        square = (m + np.eye(3)) / 2
        line = square[int(np.argmax(np.diag(square)))]
        return np.asarray(math.pi * line / math.sqrt(float(line @ line)))
    return np.asarray(axis * (math.atan2(s, c) / s)) if s > 1e-12 else axis


def foresee(turn: Vector, spin: Vector, inertia: Vector, span_s: float) -> tuple[Vector, Vector]:
    """How a body that nothing pushes is turned, and turns, after a time."""
    steps = max(1, math.ceil(span_s / PLAN_STEP_S))
    dt, back = span_s / steps, np.linalg.inv(inertia)

    def slope(w: Vector) -> Vector:
        return np.asarray(back @ -cross(w, inertia @ w))

    for _ in range(steps):
        a = slope(spin)
        b = slope(spin + dt / 2 * a)
        c = slope(spin + dt / 2 * b)
        d = slope(spin + dt * c)
        end = spin + dt / 6 * (a + 2 * b + 2 * c + d)
        halfway = (spin + end) / 2 + dt / 8 * (a - d)
        # Magnus: the mean rate, and what the change in its direction adds.
        turn = turn @ turn_by(dt / 6 * (spin + 4 * halfway + end) + dt**2 / 12 * cross(spin, end))
        spin = end
    return turn, spin


class Quintic:
    """The smoothest curve from one place, velocity and acceleration to others in a set time."""

    def __init__(self, start: tuple[Vector, Vector, Vector], end: tuple[Vector, Vector, Vector],
                 lasts_s: float):  # fmt: skip
        (p, v, a), (p1, v1, a1), t = start, end, lasts_s
        self._lasts = t
        left = p1 - p - v * t - a * t**2 / 2
        speed, push = (v1 - v - a * t) * t, (a1 - a) * t**2
        self._c = np.array([
            p, v, a / 2,
            (10 * left - 4 * speed + push / 2) / t**3,
            (-15 * left + 7 * speed - push) / t**4,
            (6 * left - 3 * speed + push / 2) / t**5,
        ])  # fmt: skip

    def at(self, t: float) -> tuple[Vector, Vector, Vector]:
        c = self._c
        place = c.T @ [1, t, t**2, t**3, t**4, t**5]
        speed = c[1:].T @ [1, 2 * t, 3 * t**2, 4 * t**3, 5 * t**4]
        return place, speed, c[2:].T @ [2, 6 * t, 12 * t**2, 20 * t**3]

    def sample(self, t: Vector) -> tuple[Vector, Vector]:
        """Places and accelerations, one a row."""
        powers = np.vander(t, 6, increasing=True)
        push = powers[:, :4] * [2, 6, 12, 20]
        return powers @ self._c, push @ self._c[2:]

    def extremes(self) -> tuple[float, float]:
        """How near it comes to where places are measured from, and the most it pushes. Both lie at
        an end or where a square stops changing, so nothing between two looks is missed."""
        scaled = self._c * self._lasts ** np.arange(6)[:, None]  # with time from 0 to 1
        out = []
        for order in (0, 2):
            axes = [Polynomial(c).deriv(order) for c in scaled.T]
            square = sum((axis**2 for axis in axes), Polynomial([0.0]))
            still = square.deriv().roots()
            # A double root may stray off the real line. A look too many does no harm.
            at = np.clip(still.real[np.abs(still.imag) < 1e-3], 0, 1)
            out.append(np.sqrt(np.maximum(square(np.array([0.0, 1.0, *at])), 0.0)))
        return float(out[0].min()), float(out[1].max()) / self._lasts**2


@dataclass(frozen=True)
class Wanted:
    """Where the servicer should be, how it should be turned, and how both change."""

    position: Vector
    velocity: Vector
    acceleration: Vector
    turn: Vector  # the matrix from its axes
    rate: Vector
    gathers: Vector


class Path:
    """From a hold to a place that turns with the client. The nose points at the client all the way,
    and the craft rolls about it so as to arrive turned as it must be."""

    def __init__(self, start_s: float, end_s: float, start: Wanted, end: Wanted):
        self.start_s, self.end_s = start_s, end_s
        lasts = end_s - start_s
        self._way = Quintic((start.position, start.velocity, start.acceleration),
                            (end.position, end.velocity, end.acceleration), lasts)  # fmt: skip
        # Carry the starting attitude along by the least turns that keep the nose on the client.
        self._carried = [start.turn]
        self._steps = max(1, math.ceil(lasts / PLAN_STEP_S))
        self._dt = lasts / self._steps
        for k in range(1, self._steps + 1):
            before = self._carried[-1]
            nose = -self._way.at(k * self._dt)[0]
            self._carried.append(least_turn(before[:, 0], nose) @ before)
        last = self._carried[-1]
        roll = float(turn_between(last, end.turn)[0])

        def about_nose(w: Wanted) -> tuple[Vector, Vector]:
            nose = w.turn[:, 0]
            return np.array([w.rate @ nose]), np.array([w.gathers @ nose])

        self._roll = Quintic((np.zeros(1), *about_nose(start)),
                             (np.array([roll]), *about_nose(end)), lasts)  # fmt: skip

    def at(self, t: float) -> Wanted:
        since = min(max(t - self.start_s, 0.0), self.end_s - self.start_s)
        p, v, a = self._way.at(since)
        # The nose, a direction, and how it changes.
        far = math.sqrt(float(p @ p))
        nose = -p / far
        opens = float(p @ v) / far
        swing = -(v + nose * opens) / far
        curve = -(a + nose * ((float(v @ v) + float(p @ a) - opens**2) / far)) / far
        curve = curve - 2 * opens / far * swing
        roll, rolls, rolls_on = (float(x[0]) for x in self._roll.at(since))
        carried = self._carried[min(int(since / self._dt), self._steps)]
        turn = turn_by(nose * roll) @ least_turn(carried[:, 0], nose) @ carried
        return Wanted(
            p, v, a, turn, cross(nose, swing) + rolls * nose,
            cross(nose, curve) + rolls_on * nose + rolls * swing,
        )  # fmt: skip

    def pushing(self) -> tuple[float, float, float]:
        """The sum of all it asks for, the most it asks for at once, and how near it comes."""
        steps = max(self._steps, LEAST_LOOKS)
        t = np.linspace(0, self.end_s - self.start_s, steps + 1)
        _, pushes = self._way.sample(t)
        size = np.linalg.norm(pushes, axis=1)
        near, most = self._way.extremes()
        total = float((size[1:] + size[:-1]).sum() / 2 * t[1])
        return total, most, near


class Follower:
    """One call per window. It answers with the ticks each thruster is on.

    `face_m`: from the servicer's centre of mass forward to its deck. `half_m`: from the middle of
    the client to the face that is approached.
    """

    def __init__(self, config: TumbleFlight, thrusters: Thrusters, own: Body, client: Body,
                 face_m: float, half_m: float, mu_m3_s2: float):  # fmt: skip
        self._config, self._own, self._client, self._mu = config, own, client, mu_m3_s2
        self._reach = face_m + half_m
        self._window_s = thrusters.window_ms / 1000
        self._allocate = Allocator(thrusters)
        self.none = (0,) * len(thrusters.layout)
        self.stage = 0
        self.starts: dict[str, float] = {}
        self.path: Path | None = None
        self.lost = False  # there is no way in that keeps to the limits
        self._in = Straight(config.final_m - config.trigger_m, config.speed_m_s,
                            config.acceleration_m_s2, stop=False)  # fmt: skip
        self._renewed_s = 0.0

    def begin(self) -> tuple[Vector, Vector]:
        """Where the hold is among the client's LVLH axes, and how the servicer is turned there:
        nose at the client, z as near to the planet's way as that leaves."""
        at = np.array(self._config.hold_m)
        nose = -at / np.linalg.norm(at)
        side = np.cross([0.0, 0.0, 1.0], nose)
        if np.linalg.norm(side) < 1e-6:
            side = np.array([0.0, 1.0, 0.0])
        side = side / np.linalg.norm(side)
        return at, np.array([nose, side, np.cross(nose, side)]).T

    def _holding(self, axes: Vector, turning: Vector) -> Wanted:
        at, turn = self.begin()
        place = axes.T @ at
        swept = cross(turning, place)
        none = np.zeros(3)
        return Wanted(place, swept, cross(turning, swept), axes.T @ turn, turning, none)

    def _beside(self, turn: Vector, spin: Vector, gap: tuple[float, float, float]) -> Wanted:
        """At a gap from the client's face, which changes, turning as the client turns. `gap` is its
        size, speed and acceleration."""
        size, opens, opening = gap
        arm = (self._reach + size) * AHEAD
        change = gathers(spin, self._client.inertia)
        swept = cross(spin, arm)
        velocity = swept + opens * AHEAD
        acceleration = (
            cross(change, arm) + cross(spin, swept) + 2 * cross(spin, opens * AHEAD)
            + opening * AHEAD
        )  # fmt: skip
        return Wanted(turn @ arm, turn @ velocity, turn @ acceleration, turn @ FACING,
                      turn @ spin, turn @ change)  # fmt: skip

    def _arrival(self, client: RigidNavigation, end_s: float) -> Wanted:
        turn, spin = matrix(client.quaternion), client.omega_rad_s
        ahead = end_s - client.time_ns / NS_PER_S
        turn, spin = foresee(turn, spin, self._client.inertia, ahead)
        return self._beside(turn, spin, (self._config.final_m, 0.0, 0.0))

    def _plan(self, t: float, start: Wanted, client: RigidNavigation) -> Path | None:
        c, best = self._config.meeting, None
        for lasts in np.arange(c.earliest_s, c.latest_s + 1e-9, 4 * self._window_s):
            whole = self._whole(float(lasts))
            if whole > c.latest_s + 1e-9:
                break
            end_s = t + whole
            path = Path(t, end_s, start, self._arrival(client, end_s))
            total, most, near = path.pushing()
            if most <= c.acceleration_m_s2 and near >= c.keep_out_m:
                if best is None or total < best[0]:
                    best = total, path
        return best[1] if best else None

    def _whole(self, seconds: float) -> float:
        return math.ceil(seconds / self._window_s - 1e-9) * self._window_s

    def gap(self, own: RigidNavigation, client: RigidNavigation) -> tuple[float, float]:
        """From the deck to the client's near face, along the way in, and how far off that line."""
        apart = (own.position_m - client.position_m) @ matrix(client.quaternion)
        return float(apart[0]) - self._reach, math.hypot(float(apart[1]), float(apart[2]))

    def wanted(self, t: float, own: RigidNavigation, client: RigidNavigation) -> Wanted:
        axes, turning = lvlh(client.position_m, client.velocity_m_s)
        ahead = t - own.time_ns / NS_PER_S
        if self.stage == 0:
            still = self._holding(axes, turning)
            return replace(
                still,
                position=still.position + ahead * still.velocity,
                velocity=still.velocity + ahead * still.acceleration,
            )
        if self.stage == 1:
            assert self.path is not None
            return self.path.at(t)
        since = t - self.starts[STAGES[2]]
        gone, speed, gathering = self._in.at(max(since, 0.0))
        turn, spin = matrix(client.quaternion), client.omega_rad_s
        gap = self._config.final_m - gone, -speed, -gathering
        return self._beside(turn @ turn_by(ahead * spin), spin, gap)

    def _advance(self, t: float, own: RigidNavigation, client: RigidNavigation) -> None:
        if not self.starts:
            self.starts[STAGES[0]] = t
        if self.stage == 0 and t >= self.starts[STAGES[0]] + self._config.hold_s - 1e-6:
            self.path = None if self.lost else self._plan(t, self.wanted(t, own, client), client)
            self.lost = self.path is None
            if self.path is not None:
                self.stage, self.starts[STAGES[1]], self._renewed_s = 1, t, t
        if self.stage == 1:
            assert self.path is not None
            if t >= self.path.end_s - 1e-6:
                self.stage, self.starts[STAGES[2]] = 2, t
            elif (
                t >= self._renewed_s + self._config.meeting.renew_s - 1e-6
                and self.path.end_s - t > 2 * self._window_s
            ):
                end_s = self.path.end_s
                self.path = Path(t, end_s, self.path.at(t), self._arrival(client, end_s))
                self._renewed_s = t

    def command(self, own: RigidNavigation, client: RigidNavigation) -> tuple[int, ...]:
        t = own.time_ns / NS_PER_S
        self._advance(t, own, client)
        # Aim for the middle of the window: that is when its pulses are fired.
        ahead = self._window_s / 2
        want = self.wanted(t + ahead, own, client)
        pull = [-self._mu / float(np.linalg.norm(r)) ** 3 * r
                for r in (own.position_m, client.position_m)]  # fmt: skip
        tide = pull[0] - pull[1]
        v = own.velocity_m_s - client.velocity_m_s
        r = own.position_m - client.position_m + ahead * v
        w = self._config.bandwidth_rad_s
        push = (
            want.acceleration
            - tide
            + w**2 * (want.position - r)
            + 2 * w * (want.velocity - v - ahead * tide)
        ) / (1 + 2 * w * ahead)  # by then half of this push has changed its speed as well
        turn = matrix(own.quaternion)
        torque = steer(turn @ turn_by(ahead * own.omega_rad_s), own.omega_rad_s, self._own.inertia,
                       want, self._config.attitude_bandwidth_rad_s)  # fmt: skip
        impulse = own.mass_kg * self._window_s * (push @ turn)
        return self._allocate.ticks(impulse, self._window_s * torque)


def steer(turn: Vector, spin: Vector, inertia: Vector, want: Wanted, bandwidth: float) -> Vector:
    """The torque, in a craft's own axes, that brings it to an attitude which itself moves."""
    error = turn_between(turn, want.turn)
    slow = want.rate @ turn - spin
    return steering_torque(inertia, spin, error, slow, want.gathers @ turn, bandwidth)


class Stopper:
    """Brings two craft, held together, to rest among their LVLH axes, by the servicer's thrusters.

    It only asks for torque, so its thrusters fire in couples and leave the orbit alone. The rest
    that it ends in is wherever slowing evenly takes it. One call per window.
    """

    def __init__(self, config: StopFlight, thrusters: Thrusters, own: Body, client: Body,
                 held: RigidNavigation):  # fmt: skip
        self._config, self._own, self._client = config, own, client
        self._window_s = thrusters.window_ms / 1000
        self._allocate = Allocator(thrusters)
        axes, turning = lvlh(held.position_m, held.velocity_m_s)
        began = held.time_ns / NS_PER_S + config.rest_s
        turn, spin = foresee(matrix(held.quaternion), held.omega_rad_s, own.inertia, config.rest_s)
        # Near enough how the pair turns by itself while it rests. The difference is steered out.
        self._axes, self._turn = axes, axes @ turn
        excess = axes @ (turn @ spin - turning)
        self._rate = math.sqrt(float(excess @ excess))
        self._about = excess / self._rate if self._rate > 0 else excess
        self._slowing = math.radians(config.slowing_deg_s2)
        self.lasts_s = self._rate / self._slowing
        self.starts = {STOPPING: began, STEADYING: began + self.lasts_s}
        self.ends_s = began + self.lasts_s + config.steady_s

    def stage(self, t: float) -> int:
        return int(t >= self.starts[STEADYING] - 1e-6)

    def wanted(self, t: float, own: RigidNavigation) -> Wanted:
        axes, turning = lvlh(own.position_m, own.velocity_m_s)
        since = min(t - self.starts[STOPPING], self.lasts_s)
        slowing = self._slowing if 0 < since < self.lasts_s else 0.0
        if since < 0:  # not yet slowing: it turns on as it is
            rate, angle = self._rate, self._rate * since
        else:
            rate = self._rate - self._slowing * since
            angle = self._rate * since - self._slowing * since**2 / 2
        turn = axes.T @ turn_by(self._about * angle) @ self._turn
        nothing = np.zeros(3)
        return Wanted(nothing, nothing, nothing, turn, turning + axes.T @ (rate * self._about),
                      -axes.T @ (slowing * self._about))  # fmt: skip

    def inertia(self, own: RigidNavigation, client: RigidNavigation) -> Vector:
        """Of the pair about its centre of mass, in the servicer's axes, as it is believed to be."""
        back = matrix(own.quaternion).T
        m = back @ matrix(client.quaternion)
        at = back @ (client.position_m - own.position_m)
        return joined([
            (self._own.mass_kg, np.zeros(3), self._own.inertia),
            (self._client.mass_kg, at, m @ self._client.inertia @ m.T),
        ])[2]  # fmt: skip

    def error(self, own: RigidNavigation) -> Vector:
        """How far the servicer has still to turn, in its own axes."""
        return turn_between(matrix(own.quaternion), self.wanted(own.time_ns / NS_PER_S, own).turn)

    def command(self, own: RigidNavigation, client: RigidNavigation) -> tuple[int, ...]:
        t = own.time_ns / NS_PER_S
        if t < self.starts[STOPPING] - 1e-6:
            return self._allocate.ticks(np.zeros(3), np.zeros(3))
        ahead = self._window_s / 2
        want = self.wanted(t + ahead, own)
        turn = matrix(own.quaternion) @ turn_by(ahead * own.omega_rad_s)
        torque = steer(turn, own.omega_rad_s, self.inertia(own, client), want,
                       self._config.bandwidth_rad_s)  # fmt: skip
        return self._allocate.ticks(np.zeros(3), self._window_s * torque)
