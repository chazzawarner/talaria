"""Flight software for a lunar lander steered by pulsed engines: when to do what, and which to fire.

It sees only navigation and its foot sensors. Engines are fixed to the body: it leans the whole
craft to push sideways, and turns it by firing some engines longer than others.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial.transform import Rotation
from talaria_contracts import NS_PER_S, STANDARD_GRAVITY_M_S2, RigidNavigation
from talaria_dsouza import Arrival, acceleration, time_to_go

from .config import NonNegative, Positive, Vec3
from .moon import OnMap, Site

Vector = NDArray[np.float64]
UP = np.array([0.0, 0.0, 1.0])
LANDING, SHUT_DOWN = "landing", "shut_down"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Engine(_Model):
    thrust_n: Positive
    isp_s: Positive

    @property
    def flow_kg_s(self) -> float:
        return self.thrust_n / (self.isp_s * STANDARD_GRAVITY_M_S2)


class Pulsed(Engine):
    """Fixed engines that push straight up the body, each fully on or off."""

    positions_m: tuple[tuple[float, float], ...] = Field(min_length=3)  # body x and y
    window_ms: Annotated[int, Field(gt=0)]  # each fires at most once in this long
    tick_ms: Annotated[int, Field(gt=0)]  # and for a whole number of these

    @model_validator(mode="after")
    def _whole(self) -> Self:
        if self.window_ms % self.tick_ms:
            raise ValueError("window_ms must be a whole number of ticks")
        x, y = np.array(self.positions_m).T
        if max(abs(x.sum()), abs(y.sum()), abs(x @ y)) > 1e-9 or not (x @ x and y @ y):
            raise ValueError("the engines must be spread evenly about both axes")
        return self


class Retarget(_Model):
    """A hazard seen: from this height down, aim somewhere else."""

    altitude_m: Positive
    target_m: tuple[float, float]  # east and north


class Phase(_Model):
    """Fly to a place and velocity by D'Souza's law, in a set time or the one that costs least."""

    name: Annotated[str, Field(pattern=r"^[a-z_]+$")]
    main_engine: bool  # whether it burns as well as the small ones
    target_m: Vec3  # east and north over the ground, and the height of the soles
    velocity_m_s: Vec3
    duration_s: Positive | None = None  # how long to take; give this or the next
    # price of time against effort, which then sets how long
    time_weight_m2_s4: Positive | None = None
    retargets: tuple[Retarget, ...] = ()

    @model_validator(mode="after")
    def _one_clock(self) -> Self:
        if (self.duration_s is None) == (self.time_weight_m2_s4 is None):
            raise ValueError("give either duration_s or time_weight_m2_s4")
        return self


class Landing(_Model):
    descent_speed_m_s: Positive
    slow_from_m: Positive  # height of the soles; from here the speed falls in step with height
    touchdown_speed_m_s: Positive  # what it would reach at the ground
    speed_gain_per_s: Positive
    position_bandwidth_rad_s: Positive
    max_lean_deg: Positive  # to steer sideways
    weight_held: Annotated[float, Field(ge=0, lt=1)]  # share, from then until engines off
    feet_to_stop: Annotated[int, Field(ge=1, le=4)]  # how many must touch before the engines stop
    confirm_s: NonNegative  # from when that many have touched to engines off

    @model_validator(mode="after")
    def _slows(self) -> Self:
        if self.touchdown_speed_m_s > self.descent_speed_m_s:
            raise ValueError("touchdown_speed_m_s must not be above descent_speed_m_s")
        return self

    def sink(self, height_m: float) -> tuple[float, float]:
        """The speed downwards to hold at a height, and the upward acceleration that keeps to it."""
        fast, slow = self.descent_speed_m_s, self.touchdown_speed_m_s
        if height_m >= self.slow_from_m:
            return fast, 0.0
        if height_m <= 0:
            return slow, 0.0
        per_metre = (fast - slow) / self.slow_from_m
        speed = slow + per_metre * height_m
        return speed, per_metre * speed


class Flight(_Model):
    law: Literal["dsouza_1997"] = "dsouza_1997"
    phases: tuple[Phase, ...] = Field(min_length=1)
    landing: Landing
    # The law divides by the time to go. This close to the end its last answer is flown out.
    commit_s: Positive = 2.0
    attitude_bandwidth_rad_s: Positive
    max_turn_rate_deg_s: Positive


@dataclass(frozen=True)
class Orders:
    """For one window: ticks each pulsed engine is on, the main engine, and torque about z."""

    ticks: tuple[int, ...]
    main_on: bool
    yaw_n_m: float


class Allocator:
    """Shares a push and a torque among the pulsed engines. Torque comes first."""

    def __init__(self, rcs: Pulsed):
        self._rcs, self._n = rcs, rcs.window_ms // rcs.tick_ms
        self._x, self._y = np.array(rcs.positions_m).T
        self._owed = np.zeros(len(rcs.positions_m))

    def ticks(self, thrust_n: float, torque_x: float, torque_y: float) -> tuple[int, ...]:
        x, y, most = self._x, self._y, self._rcs.thrust_n
        turning = torque_x * y / (y @ y) - torque_y * x / (x @ x)
        spread = float(turning.max() - turning.min())
        if spread > most:
            turning *= most / spread
        level = float(np.clip(thrust_n / len(x), -turning.min(), most - turning.max()))
        wanted = (level + turning) / most * self._n + self._owed
        whole = np.clip(np.round(wanted), 0, self._n)
        self._owed = np.clip(wanted - whole, -0.5, 0.5)  # the rest of a tick is paid back later
        return tuple(int(v) for v in whole)


class Computer:
    """One call per pulse window."""

    def __init__(
        self,
        config: Flight,
        rcs: Pulsed,
        main: Engine,
        yaw_n_m: float,
        inertia: Vector,
        site: Site,
        sole_m: float,
    ):
        self._config, self._rcs, self._main, self._yaw = config, rcs, main, yaw_n_m
        self._inertia, self._site, self._sole = inertia, site, sole_m
        self._allocate = Allocator(rcs)
        self._window_s = rcs.window_ms / 1000
        self._index, self._arrive_s = -1, 0.0
        self._target = np.zeros(3)
        self._last: tuple[float, float, Vector, Vector] | None = None
        self._down_since: float | None = None
        self.starts: dict[str, float] = {}
        self.names = [*(p.name for p in config.phases), LANDING, SHUT_DOWN]
        self.phase = self.names[0]

    @property
    def target_m(self) -> Vector:
        return self._target

    def _next_phase(self, t: float, here: OnMap, soles: Vector) -> None:
        self._index += 1
        self._last = None
        self.phase = self.names[self._index]
        self.starts[self.phase] = t
        if self._index == len(self._config.phases):
            return
        p = self._config.phases[self._index]
        self._target = np.array(p.target_m)
        to = Arrival(self._target, np.array(p.velocity_m_s))
        if p.duration_s is not None:
            left = p.duration_s
        else:
            assert p.time_weight_m2_s4 is not None
            v = here.velocity_m_s
            left = time_to_go(soles, v, to, here.drift_m_s2, p.time_weight_m2_s4)
        self._arrive_s = t + round(left / self._window_s) * self._window_s

    def _by_law(self, t: float, here: OnMap, soles: Vector) -> tuple[Vector, Vector]:
        """D'Souza's acceleration for the middle of the coming window, and for when the craft will
        have turned: its attitude trails what it is told by about two over the bandwidth."""
        p = self._config.phases[self._index]
        for r in p.retargets:
            if soles[2] <= r.altitude_m:
                self._target = np.array([*r.target_m, p.target_m[2]])
        left = self._arrive_s - t
        if self._last is None or left >= self._config.commit_s:
            to = Arrival(self._target, np.array(p.velocity_m_s))
            now = acceleration(soles, here.velocity_m_s, to, left)
            # The law's acceleration is a straight line in time, and this is its other end.
            gap = to.position_m - soles
            end = (2 * here.velocity_m_s + 4 * to.velocity_m_s) / left - 6 * gap / left**2
            self._last = (t, left, now, end)
        start, span, now, end = self._last

        def at(ahead: float) -> Vector:
            return np.asarray(now + (end - now) * min(1.0, (t - start + ahead) / span))

        return at(self._window_s / 2), at(2 / self._config.attitude_bandwidth_rad_s)

    def _straight_down(self, here: OnMap, soles: Vector) -> Vector:
        c = self._config.landing
        w, v = c.position_bandwidth_rad_s, here.velocity_m_s
        out = w**2 * (self._target - soles) - 2 * w * v
        most = self._site.gravity_m_s2 * math.tan(math.radians(c.max_lean_deg))
        level = float(np.hypot(out[0], out[1]))
        out *= min(1.0, most / level) if level else 1.0
        sink, slowing = c.sink(float(soles[2]))
        out[2] = slowing + c.speed_gain_per_s * (-sink - v[2])
        return np.asarray(out)

    def command(self, nav: RigidNavigation, pressed: list[bool]) -> Orders:
        """`pressed`: each foot's switch, which stays set once the foot has touched."""
        t, c = nav.time_ns / NS_PER_S, self._config
        here = self._site.on_map(nav.position_m, nav.velocity_m_s)
        soles = here.position_m - self._sole * UP
        while self._index < len(c.phases) and (
            self._index < 0 or t >= self._arrive_s - self._window_s / 2
        ):
            self._next_phase(t, here, soles)
        if self.phase in (LANDING, SHUT_DOWN):
            if self._down_since is None and sum(pressed) >= c.landing.feet_to_stop:
                self._down_since = t
            since = self._down_since
            down = since is not None and t - since >= c.landing.confirm_s
            if down and self.phase == LANDING:
                self.phase = SHUT_DOWN
                self.starts[SHUT_DOWN] = t
            if self.phase == SHUT_DOWN:
                return Orders((0,) * len(self._rcs.positions_m), False, 0.0)
            if since is not None:
                # Down. Holding a speed now would bounce it; hold up part of its weight instead.
                rest = c.landing.weight_held * nav.mass_kg * self._site.gravity_m_s2
                return Orders(self._allocate.ticks(rest, 0.0, 0.0), False, 0.0)
            wanted, main_on = self._straight_down(here, soles), False
            soon = wanted
        else:
            wanted, soon = self._by_law(t, here, soles)
            main_on = c.phases[self._index].main_engine
        # What the engines must give, in site axes.
        push, next_push = (here.axes @ ((a - here.drift_m_s2) / here.scale) for a in (wanted, soon))

        body = Rotation.from_quat(nav.quaternion, scalar_first=True)
        size = float(np.linalg.norm(next_push))
        aim = next_push / size if size > 0.1 else here.axes[:, 2]
        torque = self._turn(body, aim, nav.omega_rad_s)
        # Leaning the wrong way, push only as hard as helps.
        thrust = nav.mass_kg * max(0.0, float(push @ body.apply(UP)))
        if main_on:
            thrust -= self._main.thrust_n
        yaw = float(np.clip(torque[2], -self._yaw, self._yaw))
        return Orders(self._allocate.ticks(thrust, torque[0], torque[1]), main_on, yaw)

    def _turn(self, body: Rotation, aim: Vector, omega: Vector) -> Vector:
        """Torque towards the least turn from upright and north-facing that points z along `aim`."""
        axis = np.cross(UP, aim)
        s, cosine = float(np.linalg.norm(axis)), float(aim[2])
        by = axis / s * math.atan2(s, cosine) if s > 1e-12 else np.zeros(3)
        error = (body.inv() * Rotation.from_rotvec(by)).as_rotvec()
        w = self._config.attitude_bandwidth_rad_s
        # Damped, so a steady error of e is closed at w e / 2. Cap that at the turn rate allowed.
        most = 2 * math.radians(self._config.max_turn_rate_deg_s) / w
        size = float(np.linalg.norm(error))
        if size > most:
            error *= most / size
        return np.asarray(self._inertia * (w**2 * error - 2 * w * omega))

    @property
    def summary(self) -> dict[str, Any]:
        return {f"{k}_starts_s": v for k, v in self.starts.items()}
