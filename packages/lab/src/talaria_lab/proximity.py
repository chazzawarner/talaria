"""Flight software for the last few hundred metres to another craft in orbit: hold, cross, meet.

It sees only navigation and a switch in the docking ring. All its references are for the chaser's
centre of mass in the target's LVLH_ROTATING. Between two holds it either coasts across, on the
linear equations of relative motion, or flies a straight line at a set speed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Annotated, Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial.transform import Rotation
from talaria_contracts import NS_PER_S, RigidNavigation
from talaria_hcw.guidance import transition

from .config import Finite, NonNegative, Positive, Vec3
from .control import lvlh
from .thrusters import Allocator, Thrusters

Vector = NDArray[np.float64]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Phase(_Model):
    """`to_m` is where the chaser's docking plane should get to, from the target's port and along
    the target's axes. A hold keeps it there: that is where the phase before should have ended."""

    name: Annotated[str, Field(pattern=r"^[a-z_0-9]+$")]
    kind: Literal["hold", "transfer", "straight"]
    to_m: Vec3
    duration_s: Positive | None = None  # for a hold or a transfer
    speed_m_s: Positive | None = None  # for a straight line

    @model_validator(mode="after")
    def _one_clock(self) -> Self:
        straight = self.kind == "straight"
        if (self.duration_s is None) != straight or (self.speed_m_s is None) == straight:
            raise ValueError("a straight line needs speed_m_s, and anything else duration_s")
        return self


class Flight(_Model):
    phases: tuple[Phase, ...] = Field(min_length=2)
    acceleration_m_s2: Positive  # in which straight lines gather and lose speed
    bandwidth_rad_s: Positive
    attitude_bandwidth_rad_s: Positive
    # What a real sensor would get wrong about where the port is, along the target's y and z.
    aim_error_m: tuple[Finite, Finite] = (0.0, 0.0)
    # Match how fast the target's turning sweeps its port along, not only where the port is.
    follows_port: bool = False

    @model_validator(mode="after")
    def _starts_and_ends(self) -> Self:
        if self.phases[0].kind != "hold":
            raise ValueError("the first phase must be a hold: it says where the flight starts")
        if self.phases[-1].kind != "straight" or any(self.phases[-1].to_m):
            raise ValueError("the last phase must be a straight line to the port, [0, 0, 0]")
        for before, after in zip(self.phases, self.phases[1:], strict=False):
            if after.kind == "hold" and after.to_m != before.to_m:
                raise ValueError(f"{after.name} must hold where {before.name} ends")
            if after.kind == "straight" and before.to_m == after.to_m:
                raise ValueError(f"{after.name} goes nowhere")
        return self


class AttitudeHold(_Model):
    """How the target keeps still among its own LVLH axes."""

    bandwidth_rad_s: Positive
    max_torque_n_m: NonNegative | None = None  # none: its thrusters set the limit
    # About each axis, an error smaller than this is left alone.
    deadband_deg: NonNegative = 0.0
    deadband_deg_s: NonNegative = 0.0


def tide(r: Vector, v: Vector, n: float) -> Vector:
    """The acceleration a drifting craft shows in LVLH_ROTATING, to first order."""
    x, y, z = 2 * n * v[2], -(n**2) * r[1], 3 * n**2 * r[2] - 2 * n * v[0]
    return np.array([x, y, z])


def departure(start: Vector, end: Vector, n: float, duration_s: float) -> Vector:
    """The velocity that coasts from one place to another in a set time."""
    m = transition(n * duration_s)
    velocity = np.linalg.solve(m[:3, 3:], end - m[:3, :3] @ start)
    return np.asarray(velocity * n)


class Straight:
    """Distance, speed and acceleration along a line. It gathers speed from rest and either stops at
    the end or carries on through it."""

    def __init__(self, length_m: float, speed_m_s: float, acceleration_m_s2: float, stop: bool):
        ramps = 2 if stop else 1
        self._a, self._stop = acceleration_m_s2, stop
        self._v = min(speed_m_s, math.sqrt(2 / ramps * acceleration_m_s2 * length_m))
        self._ramp_s = self._v / self._a
        self.duration_s = (length_m + ramps * self._v * self._ramp_s / 2) / self._v
        self._length_m = length_m

    def at(self, t: float) -> tuple[float, float, float]:
        if t < self._ramp_s:
            return self._a * t**2 / 2, self._a * t, self._a
        left = self.duration_s - t
        if self._stop and left < self._ramp_s:
            left = max(left, 0.0)
            return self._length_m - self._a * left**2 / 2, self._a * left, -self._a * (left > 0)
        return self._v * (t - self._ramp_s / 2), self._v, 0.0


@dataclass(frozen=True)
class Reference:
    """For the chaser's centre of mass, in the target's LVLH_ROTATING."""

    position_m: Vector
    velocity_m_s: Vector
    acceleration_m_s2: Vector


class Pilot:
    """One call per window. It answers with the ticks each thruster is on."""

    def __init__(
        self,
        config: Flight,
        thrusters: Thrusters,
        inertia: Vector,
        face_m: float,
        port_m: Vector,
        mu_m3_s2: float,
        balance_m: Vec3 = (0.0, 0.0, 0.0),
    ):
        """`face_m`: from the chaser's centre of mass forward to its docking plane. `port_m`: from
        the target's centre of mass to its own, along the target's axes. The target's port faces
        its +x, and docked, the two craft's z axes agree.

        A craft whose load moves its centre of mass can be steered by a fixed point instead, whose
        state navigation then gives. `balance_m` is where its centre of mass is from there."""
        self._config, self._inertia, self._mu = config, inertia, mu_m3_s2
        self._face, self._port = face_m, port_m + [0.0, *config.aim_error_m]
        self._window_s = thrusters.window_ms / 1000
        self._allocate = Allocator(thrusters)
        self._allocate.balance_about(np.array(balance_m))
        self.names = [p.name for p in config.phases]
        self._none = (0,) * len(thrusters.layout)
        self._index, self._began_s, self._lasts_s = -1, 0.0, 0.0
        self._leaves = np.zeros(3)
        self._straight: Straight | None = None
        self.starts: dict[str, float] = {}
        self.touched = False

    @property
    def phase(self) -> int:
        return max(self._index, 0)

    def begin(self, turn: Rotation) -> tuple[Vector, Rotation]:
        """Where the first hold is, and which way to face there, among the target's LVLH axes."""
        at = self._place(0, turn)
        return at, self._facing(at, turn)[0]

    def _place(self, k: int, turn: Rotation) -> Vector:
        """Where the centre of mass is when the docking plane is where phase `k` ends."""
        to = np.array(self._config.phases[k].to_m, dtype=float)
        ring = turn.apply(self._port + to)
        back = turn.apply(self._port) - ring
        size = float(np.linalg.norm(back))
        towards = back / size if size > 1e-9 else -turn.apply([1.0, 0.0, 0.0])
        return np.asarray(ring - self._face * towards)

    def _begin(self, t: float, turn: Rotation, n: float) -> None:
        self._index += 1
        k, a = self._index, self._config.acceleration_m_s2
        p = self._config.phases[k]
        self.starts[p.name] = self._began_s = t
        if p.kind == "straight":
            assert p.speed_m_s is not None
            length = float(np.linalg.norm(self._place(k, turn) - self._place(k - 1, turn)))
            last = k == len(self.names) - 1
            self._straight = Straight(length, p.speed_m_s, a, stop=not last)
            lasts = math.inf if last else self._straight.duration_s
        else:
            assert p.duration_s is not None
            lasts = p.duration_s
        self._lasts_s = lasts if math.isinf(lasts) else self._whole(lasts)
        if p.kind == "transfer":
            start, end = self._place(k - 1, turn), self._place(k, turn)
            self._leaves = departure(start, end, n, self._lasts_s)

    def _whole(self, seconds: float) -> float:
        return math.ceil(seconds / self._window_s - 1e-9) * self._window_s

    def reference(self, t: float, turn: Rotation, n: float) -> Reference:
        k, since = self._index, t - self._began_s
        p, still = self._config.phases[k], np.zeros(3)
        if p.kind == "hold":
            return Reference(self._place(k, turn), still, still)
        start = self._place(k - 1, turn)
        if p.kind == "transfer":
            moved = transition(n * since) @ np.concatenate([start, self._leaves / n])
            r, v = moved[:3], moved[3:] * n
            return Reference(r, v, tide(r, v, n))
        assert self._straight is not None
        way = self._place(k, turn) - start
        way /= np.linalg.norm(way)
        s, v_, a = self._straight.at(since)
        return Reference(start + s * way, v_ * way, a * way)

    def command(
        self, own: RigidNavigation, target: RigidNavigation, touched: bool
    ) -> tuple[int, ...]:
        """`touched`: the switch in the ring, which stays set."""
        self.touched |= touched
        t = own.time_ns / NS_PER_S
        axes, turning = lvlh(target.position_m, target.velocity_m_s)
        n = math.sqrt(self._mu / float(np.linalg.norm(target.position_m)) ** 3)
        turn = Rotation.from_matrix(axes) * _attitude(target)  # the target's, among these axes
        while self._index < 0 or t >= self._began_s + self._lasts_s - 1e-6:
            self._begin(t, turn, n)
        if self.touched:
            return self._none
        # Aim for the middle of the window: that is when its pulses are fired.
        ahead = self._window_s / 2
        ref = self.reference(t + ahead, turn, n)
        apart = own.position_m - target.position_m
        r = axes @ apart
        v = axes @ (own.velocity_m_s - target.velocity_m_s - np.cross(turning, apart))
        r, v = r + ahead * v, v + ahead * tide(r, v, n)

        w = self._config.bandwidth_rad_s
        velocity, swept = ref.velocity_m_s, np.zeros(3)
        if self._config.follows_port:
            # How the target turns among these axes. The reference is fixed to it, so turns with it.
            swept = turn.apply(target.omega_rad_s) - axes @ turning
            velocity = velocity + np.cross(swept, ref.position_m)
        wanted = (
            ref.acceleration_m_s2
            + w**2 * (ref.position_m - r)
            + 2 * w * (velocity - v)
            - tide(r, v, n)
        )
        body = _attitude(own)
        impulse = own.mass_kg * self._window_s * body.inv().apply(axes.T @ wanted)
        return self._allocate.ticks(
            impulse,
            self._window_s * self._torque(own, body, ref, turn, axes, turning + axes.T @ swept),
        )

    def _facing(self, at: Vector, turn: Rotation) -> tuple[Rotation, Vector]:
        """The attitude with the nose at the port, and the way there."""
        ahead = turn.apply(self._port) - at
        docked = turn * Rotation.from_euler("z", 180, degrees=True)
        nose, u = turn.apply([-1.0, 0.0, 0.0]), ahead / np.linalg.norm(ahead)
        axis = np.cross(nose, u)
        s = float(np.linalg.norm(axis))
        lean = axis / s * math.atan2(s, float(nose @ u)) if s > 1e-12 else np.zeros(3)
        return Rotation.from_rotvec(lean) * docked, ahead

    def _torque(
        self,
        own: RigidNavigation,
        body: Rotation,
        ref: Reference,
        turn: Rotation,
        axes: Vector,
        turning: Vector,
    ) -> Vector:
        """Towards pointing the nose at the port, by the least turn from how it will dock."""
        face, ahead = self._facing(ref.position_m, turn)
        far = float(np.linalg.norm(ahead))
        wanted = Rotation.from_matrix(axes.T) * face
        # The line to the port swings as the craft moves across it.
        swing = -np.cross(ahead, ref.velocity_m_s) / far**2
        rate = body.inv().apply(turning + axes.T @ swing)
        error = (body.inv() * wanted).as_rotvec()
        w, spin = self._config.attitude_bandwidth_rad_s, own.omega_rad_s
        angular = w**2 * error + 2 * w * (rate - spin)
        gyro = np.cross(spin, self._inertia * spin)
        return np.asarray(self._inertia * angular + gyro)


class TargetHold:
    """The target's own control: a smooth torque, as gyroscopes give."""

    def __init__(self, config: AttitudeHold, inertia: Vector, attitude: Rotation):
        """`inertia` is the whole matrix. `attitude` is the one to keep, from body to LVLH axes."""
        self._config, self._inertia, self._attitude = config, inertia, attitude

    def torque(self, own: RigidNavigation) -> Vector:
        axes, turning = lvlh(own.position_m, own.velocity_m_s)
        body = _attitude(own)
        error = (body.inv() * Rotation.from_matrix(axes.T) * self._attitude).as_rotvec()
        c, spin = self._config, own.omega_rad_s
        w, slow = c.bandwidth_rad_s, body.inv().apply(turning) - spin
        error = _beyond(error, math.radians(c.deadband_deg))
        slow = _beyond(slow, math.radians(c.deadband_deg_s))
        angular = w**2 * error + 2 * w * slow
        torque = self._inertia @ angular + np.cross(spin, self._inertia @ spin)
        size, most = float(np.linalg.norm(torque)), c.max_torque_n_m
        if most is None or size == 0:
            return np.asarray(torque)
        return np.asarray(torque * min(1.0, most / size))


def _beyond(error: Vector, deadband: float) -> Vector:
    """What is left of an error outside its deadband."""
    if deadband == 0:
        return error
    return np.asarray(np.sign(error) * np.maximum(np.abs(error) - deadband, 0.0))


class PairFlight(_Model):
    """What two joined craft do, steered by one of them: rest, turn once about one line, rest."""

    holder: Literal["chaser", "target"]
    # Whether the holder steers the pair, or goes on as though it flew alone.
    told: bool = True
    bandwidth_rad_s: Positive
    rest_s: Positive
    turn_deg: Vec3  # a rotation vector among the target's own axes as it should lie when level
    rate_deg_s: Positive
    acceleration_deg_s2: Positive
    after_s: Positive

    @model_validator(mode="after")
    def _turns(self) -> Self:
        if not any(self.turn_deg):
            raise ValueError("turn_deg must turn the pair")
        return self


PAIR_STAGES = ("pair_resting", "pair_turning", "pair_steadying")


@dataclass(frozen=True)
class Solid:
    """One craft as its own flight software knows it."""

    mass_kg: float
    inertia: Vector  # the whole matrix
    thrusters: Thrusters
    bandwidth_rad_s: float  # with which it holds its attitude when it flies alone


class PairPilot:
    """Holds and turns two joined craft with the thrusters of one of them. One call per window.

    It only asks for torque, so its thrusters fire in couples and leave the orbit alone. The
    attitude it steers is the target's among its LVLH axes, which starts level.
    """

    def __init__(self, config: PairFlight, chaser: Solid, target: Solid, joined_s: float):
        self._config, self._chaser, self._target = config, chaser, target
        self._holder = chaser if config.holder == "chaser" else target
        self._allocate = Allocator(self._holder.thrusters)
        self._window_s = self._holder.thrusters.window_ms / 1000
        size = float(np.linalg.norm(config.turn_deg))
        self._axis = np.array(config.turn_deg) / size
        self._turn = Straight(size, config.rate_deg_s, config.acceleration_deg_s2, stop=True)
        ends = joined_s + np.cumsum([0.0, config.rest_s, self._turn.duration_s])
        self.starts = {name: float(at) for name, at in zip(PAIR_STAGES, ends, strict=True)}
        self.ends_s = self.starts["pair_steadying"] + config.after_s

    def stage(self, t: float) -> int:
        return sum(t >= at - 1e-6 for at in self.starts.values()) - 1

    def wanted(self, t: float) -> tuple[Rotation, Vector, Vector]:
        """The target's attitude among its LVLH axes, how fast it should turn, and gather speed."""
        since = t - self.starts["pair_turning"]
        since = min(max(since, 0.0), self._turn.duration_s)
        angle, rate, gathers = self._turn.at(since)
        if since == 0:
            gathers = 0.0
        turned = Rotation.from_rotvec(self._axis * math.radians(angle))
        return turned, self._axis * math.radians(rate), self._axis * math.radians(gathers)

    def error(self, target: RigidNavigation) -> Vector:
        """How far the target has still to turn, in its own axes."""
        axes, _ = lvlh(target.position_m, target.velocity_m_s)
        wanted = Rotation.from_matrix(axes.T) * self.wanted(target.time_ns / NS_PER_S)[0]
        return np.asarray((_attitude(target).inv() * wanted).as_rotvec())

    def inertia(self, chaser: RigidNavigation, target: RigidNavigation) -> Vector:
        """Of the pair about its centre of mass, in the holder's axes."""
        own = chaser if self._config.holder == "chaser" else target
        back, parts = _attitude(own).inv(), []
        for solid, seen in ((self._chaser, chaser), (self._target, target)):
            m = (back * _attitude(seen)).as_matrix()
            at = back.apply(seen.position_m - own.position_m)
            parts.append((solid.mass_kg, at, m @ solid.inertia @ m.T))
        return joined(parts)[2]

    def command(self, chaser: RigidNavigation, target: RigidNavigation) -> tuple[int, ...]:
        """Ticks for each of the holder's thrusters."""
        c, t = self._config, target.time_ns / NS_PER_S + self._window_s / 2
        own = chaser if c.holder == "chaser" else target
        axes, turning = lvlh(target.position_m, target.velocity_m_s)
        body, other = _attitude(own), _attitude(target)
        _, rate, gathers = self.wanted(t)
        w = c.bandwidth_rad_s if c.told else self._holder.bandwidth_rad_s
        spin = own.omega_rad_s
        error = body.inv().apply(other.apply(self.error(target)))
        slow = body.inv().apply(turning + axes.T @ rate) - spin
        inertia = self.inertia(chaser, target) if c.told else self._holder.inertia
        torque = steering_torque(inertia, spin, error, slow, body.inv().apply(axes.T @ gathers), w)
        return self._allocate.ticks(np.zeros(3), self._window_s * torque)


def steering_torque(
    inertia: Vector, spin: Vector, error: Vector, slow: Vector, gathers: Vector, bandwidth: float
) -> Vector:
    """What turns a body so that it follows an attitude which itself moves, and closes in on it as
    quickly about every axis. All in body axes: how far it has to turn, how much too slowly it does,
    and how fast the turning it follows gathers speed."""
    angular = bandwidth**2 * error + 2 * bandwidth * slow + gathers
    return np.asarray(inertia @ angular + np.cross(spin, inertia @ spin))


def joined(parts: list[tuple[float, Vector, Vector]]) -> tuple[float, Vector, Vector]:
    """Mass, centre of mass and inertia about it of solid parts, each given the same way."""
    mass = sum(m for m, _, _ in parts)
    centre = sum((m * r for m, r, _ in parts), np.zeros(3)) / mass
    inertia = np.zeros((3, 3))
    for m, r, own in parts:
        d = r - centre
        inertia += own + m * (d @ d * np.eye(3) - np.outer(d, d))
    return mass, centre, inertia


def _attitude(state: RigidNavigation) -> Rotation:
    return Rotation.from_quat(state.quaternion, scalar_first=True)
