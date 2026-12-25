"""A whole Moon landing: from orbital speed to a rigid lander standing on crushed legs.

Flown in two pieces. Down to the last metres it is one body falling round a point-mass Moon, burning
propellant. Then it is a body on four legs over a sloping plane, where the ground can push back. The
second starts from exactly the state the first ended in.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial.transform import Rotation
from talaria_basilisk import BASILISK_COMMIT, RigidCraft, Scene
from talaria_contracts import ICRF, MOON_SITE_ENU, NS_PER_S, RigidTruth
from talaria_dsouza import Arrival, acceleration

from ..config import Positive
from ..control import ideal_rigid_navigation
from ..lunar_flight import LANDING, SHUT_DOWN, Computer, Engine, Flight, Orders, Pulsed
from ..moon import Site
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..verification import Check

LEGS = 4
QUARTERS = ((1, 1), (-1, 1), (-1, -1), (1, -1))  # which way each leg points in x and y
Vector = NDArray[np.float64]
UP = np.array([0.0, 0.0, 1.0])

CONTACT_TIME_S = 0.01  # as in touchdown: MuJoCo's stiff spring settles over this
SENSED_M = 1e-3  # a pad whose lowest point is this close to the ground presses its sensor
PAD_HALF_M = 0.02
TIPPED_LEAN_DEG = 60.0

# What the checks allow.
REST_SPEED_TOL_M_S = 1e-3
WEIGHT_TOL = 1e-3
ENERGY_TOL = 1e-3  # of the kinetic energy at first contact
PLAN_TOL_M = 0.5  # between the flown height and the cubic the law promised at the phase's start
HALF_STEP_POSITION_TOL_M = 5e-3
HALF_STEP_STROKE_TOL = 1e-2


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Legs(_Model):
    """Rigid tripods. Below each, a piston on a ball-jointed pad slides up the strut's own line,
    crushing honeycomb: a steady force, and it stays crushed."""

    pad_offset_m: Positive  # from the axis to each pad's ball joint, along x and along y
    joint_height_m: Positive  # of the ball joint above the sole
    pad_radius_m: Positive
    strut_top_m: tuple[Positive, Positive]  # offset along x and y, and height above the soles
    crush_force_n: Positive  # along the strut
    travel_m: Positive  # how far it can crush
    piston_mass_kg: Positive
    pad_mass_kg: Positive

    @property
    def mass_kg(self) -> float:
        return self.piston_mass_kg + self.pad_mass_kg

    @property
    def lean_rad(self) -> float:
        """Of the crushing line from vertical."""
        top, height = self.strut_top_m
        return math.atan2(math.sqrt(2) * (self.pad_offset_m - top), height - self.joint_height_m)


class Lander(_Model):
    dry_mass_kg: Positive
    inertia_kg_m2: tuple[Positive, Positive, Positive]  # held constant as propellant burns
    centre_of_mass_height_m: Positive  # above the soles
    main: Engine
    rcs: Pulsed
    yaw_torque_n_m: Positive  # cold gas, taken as smooth
    legs: Legs
    visual: Literal["blue_ghost"] | None = None  # which model a viewer may draw


class Ground(_Model):
    """A plane through the target, fitted to measured terrain."""

    rises_east: float  # metres up for each metre east
    rises_north: float  # the same, north
    friction: Positive

    @property
    def normal(self) -> Vector:
        n = np.array([-self.rises_east, -self.rises_north, 1.0])
        return np.asarray(n / np.linalg.norm(n))


class Place(_Model):
    name: str
    latitude_deg: Annotated[float, Field(ge=-90, le=90)]
    longitude_deg: float
    radius_m: Positive  # of the ground there, from the Moon's centre
    mu_m3_s2: Positive  # the Moon's gravitational parameter

    @property
    def site(self) -> Site:
        return Site(self.latitude_deg, self.radius_m, self.mu_m3_s2)


class Start(_Model):
    """Over the ground track; it begins pointing its engines straight along the flight."""

    downrange_m: Positive  # west of the target, along the surface
    altitude_m: Positive  # of the soles
    speed_m_s: Positive  # over the ground, level and eastwards
    mass_kg: Positive  # propellant included


class Truth(_Model):
    substeps: Annotated[int, Field(ge=1)] = 1  # per engine tick, in flight
    # of the simulation, once the legs are in it
    contact_step_us: Annotated[int, Field(gt=0, le=5000)] = 1000
    contact_from_m: Positive = 2.0  # height of the soles where the legs come into the model
    settle_s: Positive = 8.0  # flown on after the engines stop
    give_up_s: Positive = 1000.0  # ends the run if it has not landed


class Reference(_Model):
    """Height by the real lander's altimeter against time before its touchdown signal."""

    source: str
    sensor_height_m: float  # reading when standing on the ground
    altitude: tuple[tuple[float, float], ...] = Field(min_length=2)

    @model_validator(mode="after")
    def _reaches_the_ground(self) -> Self:
        if min(reading for _, reading in self.altitude) > self.sensor_height_m:
            raise ValueError("the real heights must go down to the ground")
        return self


class Gates(_Model):
    sink_rate_m_s: Positive  # fastest first touch, downwards
    drift_m_s: Positive  # and sideways
    miss_m: Positive  # from the last place it aimed for
    rest_tilt_deg: Positive  # most lean at rest
    altitude_rms_m: Positive  # against the reference
    last_half_metre_s: Positive  # difference from the reference in the time it takes


class Scenario(ScenarioBase):
    schema_: Literal["talaria.lunar_landing/1"] = Field(alias="schema")
    frame: Literal["moon_site_enu"]
    place: Place
    ground: Ground
    lander: Lander
    initial: Start
    flight: Flight
    truth: Truth = Truth()
    gates: Gates
    reference: Reference | None = None

    @model_validator(mode="after")
    def _starts_full(self) -> Self:
        if self.initial.mass_kg <= self.lander.dry_mass_kg:
            raise ValueError("the lander starts with no propellant")
        return self


def _numbers(values: Any) -> str:
    return " ".join(repr(float(v)) for v in values)


def _model(s: Scenario, start: RigidTruth) -> str:
    """The lander on its legs over the ground. The body origin is the craft's centre of mass."""
    lander, legs, h = s.lander, s.lander.legs, s.lander.centre_of_mass_height_m
    joints = np.array(
        [
            [a * legs.pad_offset_m, b * legs.pad_offset_m, legs.joint_height_m - h]
            for a, b in QUARTERS
        ]
    )
    tops = np.array(
        [[a * legs.strut_top_m[0], b * legs.strut_top_m[0], legs.strut_top_m[1] - h]
         for a, b in QUARTERS]
    )  # fmt: skip
    low = PAD_HALF_M - legs.joint_height_m  # the pad's middle, from its joint
    # The legs' moving parts are part of the whole: take them out of the rest.
    mass = start.mass_kg - LEGS * legs.mass_kg
    offset = np.zeros(3)
    inertia = np.array(lander.inertia_kg_m2)
    for joint in joints:
        for m, at in ((legs.piston_mass_kg, joint), (legs.pad_mass_kg, joint + low * UP)):
            offset -= m * at / mass
            inertia -= m * (at @ at - at**2)
    inertia -= mass * (offset @ offset - offset**2)
    if mass <= 0 or inertia.min() <= 0:
        raise ValueError("the lander is lighter than its own legs")
    turn, _ = Rotation.align_vectors([s.ground.normal], [UP])
    small = 1e-2  # about a pad's own axes; its real value hardly matters next to the ground
    struts = "".join(
        f"""
    <body name="piston_{k}" pos="{_numbers(joint)}">
      <joint name="stroke_{k}" type="slide" axis="{_numbers(line)}" range="0 {legs.travel_m!r}"
        limited="true" frictionloss="{legs.crush_force_n!r}"/>
      <inertial pos="0 0 0" mass="{legs.piston_mass_kg!r}" diaginertia="{small} {small} {small}"/>
      <body name="pad_{k}">
        <joint name="ball_{k}" type="ball" stiffness="2" damping="1"/>
        <inertial pos="0 0 {low!r}" mass="{legs.pad_mass_kg!r}" diaginertia="0.04 0.04 0.07"/>
        <geom type="cylinder" pos="0 0 {low!r}" size="{legs.pad_radius_m!r} {PAD_HALF_M!r}"/>
      </body>
    </body>"""
        for k, (joint, line) in enumerate(
            zip(
                joints,
                (tops - joints) / np.linalg.norm(tops - joints, axis=1)[:, None],
                strict=True,
            )
        )
    )
    # A frictionloss is soft by default and would creep under the lander's weight.
    return f"""<mujoco><compiler angle="radian" inertiafromgeom="auto"/>
<default><geom contype="1" conaffinity="0" friction="{s.ground.friction!r} 0.005 0.0001"
  solref="{CONTACT_TIME_S!r} 1"/>
  <joint solreffriction="0.004 1" solimpfriction="0.9999 0.9999 0.001 0.5 2"/></default>
<option cone="elliptic" impratio="10" tolerance="1e-14" iterations="200"/>
<worldbody>
  <geom name="ground" type="plane" size="0 0 1" contype="0" conaffinity="1"
    quat="{_numbers(turn.as_quat(scalar_first=True))}"/>
  <body name="lander" pos="{_numbers(start.position_m)}" quat="{_numbers(start.quaternion)}">
    <freejoint/>
    <inertial pos="{_numbers(offset)}" mass="{mass!r}" diaginertia="{_numbers(inertia)}"/>
    <site name="centre"/>
    <geom type="cylinder" pos="0 0 {1.15 - h!r}" size="1.1 0.7" mass="0"/>
    {struts}
  </body>
</worldbody></mujoco>"""


class _Descent:
    """One landing at one choice of step lengths, and what it left behind. Given another's orders it
    repeats them blindly: rounding a pulse the other way would make it a different flight."""

    def __init__(self, s: Scenario, finer: int = 1, repeat: _Descent | None = None):
        self.orders: list[tuple[Orders, str]] = []
        self._repeat = repeat.orders if repeat else None
        self.s, self.site = s, s.place.site
        self._finer = finer
        lander = s.lander
        self.log: dict[str, list[Any]] = {}
        self.computer = Computer(
            s.flight, lander.rcs, lander.main, lander.yaw_torque_n_m,
            np.array(lander.inertia_kg_m2), self.site, lander.centre_of_mass_height_m,
        )  # fmt: skip
        self.names = self.computer.names
        n = len(lander.rcs.positions_m)
        self._x, self._y = np.array(lander.rcs.positions_m).T
        self._fired = np.zeros(n)  # share of the time since the last row, each engine
        self._main_fired = 0.0
        self._row_ns = 0
        self.main_n_s, self.rcs_n_s = 0.0, 0.0
        self.feet = [False] * LEGS
        self.pressed = [False] * LEGS  # the same, but it stays set
        self.contact_s: float | None = None
        self.contact_velocity_m_s = np.zeros(3)
        self.contact_energy_j = self.energy_gain_j = 0.0
        self.peak_force_n = self.peak_lean_deg = 0.0
        self.strokes = [0.0] * LEGS
        self.peak_stroke_m = 0.0
        self.empty = False
        self.weight_error_n = math.nan

        before = self._orbit()
        if before is not None:
            self._ground(before)

    def _ask(self, seen: RigidTruth) -> Orders:
        """The orders for the next window."""
        if self._repeat is None:
            orders = self.computer.command(ideal_rigid_navigation(seen), self.pressed)
        else:
            k = min(len(self.orders), len(self._repeat) - 1)
            orders, self.computer.phase = self._repeat[k]
        self.orders.append((orders, self.computer.phase))
        return orders

    # In flight: one body, in ICRF.

    def _seen(self, truth: RigidTruth) -> RigidTruth:
        """The craft as seen from the site, which turns with the Moon."""
        t = truth.time_ns / NS_PER_S
        r, v = self.site.from_icrf(truth.position_m, truth.velocity_m_s, t)
        to_site = self.site.axes(t).T
        body = to_site @ Rotation.from_quat(truth.quaternion, scalar_first=True).as_matrix()
        q = Rotation.from_matrix(body).as_quat(scalar_first=True)
        omega = self.site.rate_in_site(truth.omega_rad_s, body)
        return RigidTruth(truth.time_ns, r, v, q, omega, truth.mass_kg, MOON_SITE_ENU)

    def _start(self) -> RigidTruth:
        i, site, sole = self.s.initial, self.site, self.s.lander.centre_of_mass_height_m
        angle = -i.downrange_m / site.radius_m
        east, up = np.array([math.cos(angle), 0, -math.sin(angle)]), np.zeros(3)
        up[[0, 2]] = math.sin(angle), math.cos(angle)
        r = (site.radius_m + i.altitude_m + sole) * up - site.radius_m * UP
        r, v = site.to_icrf(r, i.speed_m_s * east, 0.0)
        # The least turn from upright that points the engines along the flight.
        axis = np.cross(UP, -east)
        by = axis / np.linalg.norm(axis) * math.acos(float(-east @ UP))
        body = Rotation.from_rotvec(by).as_matrix()
        q = Rotation.from_matrix(site.axes(0.0) @ body).as_quat(scalar_first=True)
        omega = site.rate_in_site(np.zeros(3), body, 1)
        return RigidTruth(0, r, v, q, omega, i.mass_kg, ICRF)

    def _orbit(self) -> RigidTruth | None:
        s, lander, rcs = self.s, self.s.lander, self.s.lander.rcs
        craft = RigidCraft(
            self._start(), dry_mass_kg=lander.dry_mass_kg, inertia_kg_m2=lander.inertia_kg_m2,
            planet_mu_m3_s2=s.place.mu_m3_s2,
        )  # fmt: skip
        n, tick_ns = rcs.window_ms // rcs.tick_ms, rcs.tick_ms * 1_000_000
        parts = s.truth.substeps * self._finer
        orders = Orders((0,) * len(rcs.positions_m), False, 0.0)
        while craft.state.time_ns < s.truth.give_up_s * NS_PER_S:
            seen = self._seen(craft.state)
            fine = len(self.names) - 3 <= self.names.index(self.computer.phase)
            if not fine or not self.log:
                self._note(seen, orders)
            if self._soles_m(seen) <= s.truth.contact_from_m:
                return seen
            orders = self._ask(seen)
            for tick in range(n):
                on, main = self._fire(orders, tick, tick_ns)
                push = float(on.sum()) * rcs.thrust_n + main * lander.main.thrust_n
                torque = self._torque(on, orders)
                flow = float(on.sum()) * rcs.flow_kg_s + main * lander.main.flow_kg_s
                start_ns = craft.state.time_ns
                if craft.state.mass_kg - flow * tick_ns / NS_PER_S <= lander.dry_mass_kg:
                    self.empty = True
                    return None
                for part in range(1, parts + 1):
                    craft.step(
                        start_ns + tick_ns * part // parts, (0, 0, push), torque.tolist(), flow
                    )
                if fine and tick % 5 == 4:
                    self._note(self._seen(craft.state), orders)
        return None

    def _fire(self, orders: Orders, tick: int, tick_ns: int) -> tuple[Vector, bool]:
        rcs = self.s.lander.rcs
        # Pulses sit mid-window. Fired at its start, they would leave the speed at each window's
        # end, which is all the computer sees, always 0.1 m/s below the average, and the craft high.
        n = rcs.window_ms // rcs.tick_ms
        on = np.array([(n - k) // 2 <= tick < (n - k) // 2 + k for k in orders.ticks], dtype=float)
        dt = tick_ns / NS_PER_S
        self._fired += on * dt
        self._main_fired += orders.main_on * dt
        self.rcs_n_s += float(on.sum()) * rcs.thrust_n * dt
        self.main_n_s += orders.main_on * self.s.lander.main.thrust_n * dt
        return on, orders.main_on

    def _torque(self, on: Vector, orders: Orders) -> Vector:
        f = self.s.lander.rcs.thrust_n
        return np.array([f * float(on @ self._y), -f * float(on @ self._x), orders.yaw_n_m])

    def _soles_m(self, seen: RigidTruth) -> float:
        up = float(self.site.on_map(seen.position_m, seen.velocity_m_s).position_m[2])
        return up - self.s.lander.centre_of_mass_height_m

    # At the ground: the lander on its legs, in the site's axes.

    def _ground(self, start: RigidTruth) -> None:
        s, rcs = self.s, self.s.lander.rcs
        g, step_ns = self.site.gravity_m_s2, s.truth.contact_step_us * 1000 // self._finer
        scene = Scene(
            _model(s, start), gravity_m_s2=(0.0, 0.0, -g), step_ns=step_ns, sites=["centre"]
        )
        scene.set_velocity("lander", start.velocity_m_s.tolist(), start.omega_rad_s.tolist())
        mass, begun = start.mass_kg, start.time_ns
        n, tick_ns = rcs.window_ms // rcs.tick_ms, rcs.tick_ms * 1_000_000
        end_ns, lowest = begun + round(60 * NS_PER_S), math.inf

        def now() -> RigidTruth:
            b = scene.body("lander")
            q = np.array(b.quaternion)
            return RigidTruth(
                begun + scene.time_ns, np.array(b.position_m), np.array(b.velocity_m_s),
                q / np.linalg.norm(q), np.array(b.omega_rad_s), mass, MOON_SITE_ENU,
            )  # fmt: skip

        truth, orders = start, Orders((0,) * len(rcs.positions_m), False, 0.0)
        while truth.time_ns < end_ns:
            orders = self._ask(truth)
            stopped = self.computer.phase == SHUT_DOWN
            if stopped:
                end_ns = min(end_ns, truth.time_ns + round(s.truth.settle_s * NS_PER_S))
            for tick in range(n):
                on, _ = self._fire(orders, tick, tick_ns)
                push = [0.0, 0.0, float(on.sum()) * rcs.thrust_n]
                until = scene.time_ns + tick_ns
                torque = self._torque(on, orders).tolist()
                while scene.time_ns < until:
                    scene.push("centre", push, torque)
                    scene.advance(min(scene.time_ns + step_ns, until))
                    t = scene.totals()
                    self.peak_force_n = max(self.peak_force_n, t.normal_force_n)
                    if stopped:  # nothing is left to add energy, so it can only fall
                        energy = t.kinetic_j + t.potential_j
                        lowest = min(lowest, energy)
                        self.energy_gain_j = max(self.energy_gain_j, energy - lowest)
                truth = now()
                self._feel(scene)
                if any(self.feet) and self.contact_s is None:
                    self.contact_s = truth.time_ns / NS_PER_S
                    self.contact_velocity_m_s = np.array(self.log["velocity_m_s"][-1])
                    self.contact_energy_j = (
                        0.5 * mass * float(self.contact_velocity_m_s @ self.contact_velocity_m_s)
                    )
                lean = _lean_deg(truth, s.ground.normal)
                self.peak_lean_deg = max(self.peak_lean_deg, lean)
                if tick % (5 if stopped else 2) == 0:
                    self._note(truth, orders, scene)
        t = scene.totals()
        self.weight_error_n = float(np.linalg.norm(np.array(t.contact_force_n) - [0, 0, mass * g]))

    def _feel(self, scene: Scene) -> None:
        legs, n = self.s.lander.legs, self.s.ground.normal
        for k in range(LEGS):
            pad = scene.body(f"pad_{k}")
            q = np.array(pad.quaternion)
            axis = Rotation.from_quat(q, scalar_first=True).apply(UP)
            sole = np.array(pad.position_m) - legs.joint_height_m * axis
            edge = legs.pad_radius_m * math.sqrt(max(0.0, 1 - float(axis @ n) ** 2))
            self.feet[k] = float(sole @ n) - edge <= SENSED_M
            self.pressed[k] |= self.feet[k]
            self.strokes[k] = scene.joint(f"stroke_{k}")
        self.peak_stroke_m = max(self.peak_stroke_m, *self.strokes)

    def _pads(self, truth: RigidTruth, scene: Scene | None) -> list[float]:
        """How far each pad has turned on its ball, about the body's x and then its y."""
        if scene is None:
            return [0.0] * (2 * LEGS)
        body = Rotation.from_quat(truth.quaternion, scalar_first=True).inv()
        out: list[float] = []
        for k in range(LEGS):
            pad = Rotation.from_quat(scene.body(f"pad_{k}").quaternion, scalar_first=True)
            out += np.degrees((body * pad).as_rotvec())[:2].tolist()
        return out

    def _note(self, truth: RigidTruth, orders: Orders, scene: Scene | None = None) -> None:
        span = (truth.time_ns - self._row_ns) / NS_PER_S
        rcs, main = (
            self._fired / span if span else self._fired,
            self._main_fired / span if span else 0,
        )
        lander = self.s.lander
        row: dict[str, Any] = dict(
            time_s=truth.time_ns / NS_PER_S,
            position_m=truth.position_m,
            velocity_m_s=truth.velocity_m_s,
            quaternion=truth.quaternion,
            omega_rad_s=truth.omega_rad_s,
            mass_kg=truth.mass_kg,
            altitude_m=self._soles_m(truth),
            map_m=self.site.on_map(truth.position_m, truth.velocity_m_s).position_m[:2],
            target_m=self.computer.target_m[:2],
            phase=self.names.index(self.computer.phase),
            thrust_n=main * lander.main.thrust_n + float(np.sum(rcs)) * lander.rcs.thrust_n,
            main_share=main,
            rcs_share=rcs,
            yaw_torque_n_m=orders.yaw_n_m,
            stroke_m=self.strokes,
            pad_tilt_deg=self._pads(truth, scene),
            foot_contact=self.feet,
            contact_force_n=np.array(scene.totals().contact_force_n if scene else [0.0, 0.0, 0.0]),
        )
        for key, value in row.items():
            # Ten decimals: a tenth of a nanometre. Saves a third of the file.
            self.log.setdefault(key, []).append(np.round(np.asarray(value, float), 10).tolist())
        self._fired = np.zeros_like(self._fired)
        self._main_fired, self._row_ns = 0.0, truth.time_ns


def _lean_deg(truth: RigidTruth, away_from: Vector) -> float:
    axis = Rotation.from_quat(truth.quaternion, scalar_first=True).apply(UP)
    return math.degrees(math.acos(float(np.clip(axis @ away_from, -1, 1))))


def real_heights(s: Scenario, log: dict[str, list[Any]]) -> tuple[Vector, Vector]:
    """The real lander's times on this run's clock, and its soles' heights.

    The real touchdown signal came some unknown time after contact, so the clocks are set by where
    both landers pass the height at which guidance hands over to the final descent.
    """
    assert s.reference is not None
    before, reading = np.array(s.reference.altitude).T
    real, at = reading - s.reference.sensor_height_m, s.flight.phases[-1].target_m[2]
    t, flown = np.array(log["time_s"]), np.array(log["altitude_m"])
    k = int(np.flatnonzero(flown >= at)[-1])
    here = float(np.interp(-at, -flown[k : k + 2], t[k : k + 2]))
    return here + float(np.interp(-at, -real, before)) - before, real


def _held_by_ground_j(mass_kg: float, site: Site) -> float:
    """Energy MuJoCo's springy ground holds under the resting craft, and can give back: the energies
    recorded leave it out. The spring gives way by g t^2, t being the time it settles over."""
    return 0.5 * mass_kg * (site.gravity_m_s2 * CONTACT_TIME_S) ** 2


def last_half_metre(
    s: Scenario, log: dict[str, list[Any]], contact_s: float
) -> tuple[float, float]:
    """How long the last half metre of descent took, here and in the real flight. Unlike the
    heights, it does not depend on how the two clocks are matched."""
    assert s.reference is not None
    t, real = real_heights(s, log)
    flown, times = np.array(log["altitude_m"]), np.array(log["time_s"])
    k = int(np.flatnonzero(flown >= 0.5)[-1])
    here = contact_s - float(np.interp(-0.5, -flown[k : k + 2], times[k : k + 2]))
    down = int(np.flatnonzero(real <= 1e-9)[0])
    return here, float(t[down] - np.interp(-0.5, -real[: down + 1], t[: down + 1]))


def against_reference(s: Scenario, log: dict[str, list[Any]]) -> Vector:
    """Flown height minus the real lander's, at each of its readings."""
    t, real = real_heights(s, log)
    return np.asarray(np.interp(t, log["time_s"], log["altitude_m"]) - real)


def off_the_plan(s: Scenario, log: dict[str, list[Any]], starts: dict[str, float]) -> float:
    """The last guided phase should be one cubic in height. How far the flight strays from it."""
    phase, following = s.flight.phases[-1], LANDING
    t = np.array(log["time_s"])
    a, b = starts[phase.name], starts[following]
    rows = np.flatnonzero((t >= a - 1e-6) & (t <= b + 1e-6))
    k = rows[0]
    h, v = float(log["altitude_m"][k]), float(log["velocity_m_s"][k][2])
    to = Arrival(np.array([phase.target_m[2]]), np.array([phase.velocity_m_s[2]]))
    span = b - t[k]
    now = float(acceleration(np.array([h]), np.array([v]), to, span)[0])
    end = (2 * v + 4 * to.velocity_m_s[0]) / span - 6 * (to.position_m[0] - h) / span**2
    x = t[rows] - t[k]
    plan = h + v * x + now * x**2 / 2 + (end - now) * x**3 / (6 * span)
    return float(np.abs(np.array(log["altitude_m"])[rows] - plan).max())


def execute(s: Scenario) -> Record:
    run = _Descent(s)
    lander = s.lander
    record = Record(
        "lunar_landing",
        s,
        "out_of_propellant" if run.empty else "never_touched",
        False,
        [],
        backend=dict(
            backend="basilisk",
            commit=BASILISK_COMMIT,
            integrator="Basilisk svIntegratorRK4; over MuJoCo 3.17.0 for the last metres",
            step_ns=lander.rcs.tick_ms * 1_000_000 // s.truth.substeps,
            contact_step_ns=s.truth.contact_step_us * 1000,
            phases=run.names,
            equations=[
                "one rigid body around a point-mass Moon that turns, with propellant flow",
                "then rigid body, four sliding pistons and ball-jointed pads, as MuJoCo computes",
                "piston force = crush force against motion, none back",
                "each engine: full thrust or none, for whole ticks",
            ],
            assumptions=[
                "inertia and centre of mass stay put as propellant burns; none sloshes",
                "mass is constant once the legs are in the model",
                "engines start and stop at once; thrust runs up the body's axis",
                "yaw comes from cold gas taken as smooth and weightless",
                "the Moon is a sphere at the site's radius, and the ground there a smooth plane",
                "no plume on the ground, no dust, no sensor error",
            ],
        ),
        telemetry=run.log,
    )
    used = s.initial.mass_kg - run.log["mass_kg"][-1]
    record.results = dict(
        propellant_used_kg=used,
        propellant_left_kg=run.log["mass_kg"][-1] - lander.dry_mass_kg,
        **run.computer.summary,
    )
    if run.contact_s is None:
        return record

    end = {k: v[-1] for k, v in run.log.items()}
    half = _Descent(s, finer=2, repeat=run)
    moved = float(np.linalg.norm(np.array(end["position_m"]) - half.log["position_m"][-1]))
    down, stopped = run.contact_velocity_m_s, float(np.linalg.norm(end["velocity_m_s"]))
    target = np.array(run.computer.target_m[:2])
    miss = float(np.linalg.norm(np.array(end["map_m"]) - target))
    up = Rotation.from_quat(end["quaternion"], scalar_first=True).apply(UP)[2]
    tilt = math.degrees(math.acos(min(1.0, float(up))))
    record.results |= dict(
        contact_time_s=run.contact_s,
        contact_sink_rate_m_s=-float(down[2]),
        contact_drift_m_s=float(np.linalg.norm(down[:2])),
        feet_down=float(sum(run.feet)),
        peak_stroke_m=run.peak_stroke_m,
        peak_ground_force_n=run.peak_force_n,
        miss_m=miss,
        rest_tilt_deg=tilt,
        main_engine_impulse_n_s=run.main_n_s,
        rcs_impulse_n_s=run.rcs_n_s,
    )
    unflown = [
        p for p in (*(x.name for x in s.flight.phases), LANDING) if p not in run.computer.starts
    ]
    record.checks = [
        Check("contact: sink rate", -float(down[2]), s.gates.sink_rate_m_s, "m/s"),
        Check("contact: drift", float(np.linalg.norm(down[:2])), s.gates.drift_m_s, "m/s"),
        Check("rest: distance from target", miss, s.gates.miss_m, "m"),
        Check("rest: tilt", tilt, s.gates.rest_tilt_deg, "deg"),
        Check("rest: speed", stopped, REST_SPEED_TOL_M_S, "m/s"),
        Check(
            "rest: ground force minus weight",
            run.weight_error_n,
            WEIGHT_TOL * run.log["mass_kg"][-1] * run.site.gravity_m_s2,
            "N",
        ),
        Check("legs: peak stroke", run.peak_stroke_m, lander.legs.travel_m, "m"),
        Check(
            "contact: energy gained once shut down",
            run.energy_gain_j,
            ENERGY_TOL * run.contact_energy_j + _held_by_ground_j(run.log["mass_kg"][-1], run.site),
            "J",
        ),
        Check("guidance: phases never reached", float(len(unflown)), 0.0, ""),
        Check("half step: resting place moves", moved, HALF_STEP_POSITION_TOL_M, "m"),
        Check(
            "half step: peak stroke changes",
            abs(run.peak_stroke_m - half.peak_stroke_m),
            HALF_STEP_STROKE_TOL * run.peak_stroke_m,
            "m",
        ),
    ]
    if not unflown:
        off_plan = off_the_plan(s, run.log, run.computer.starts)
        record.checks.append(Check("guidance: height off its plan", off_plan, PLAN_TOL_M, "m"))
    if s.reference is not None:
        off = against_reference(s, run.log)
        rms = float(np.sqrt(np.mean(off**2)))
        record.results["reference_altitude_worst_m"] = float(np.abs(off).max())
        record.checks.append(
            Check("real flight: height, rms difference", rms, s.gates.altitude_rms_m, "m")
        )
        took, real = last_half_metre(s, run.log, run.contact_s)
        record.results["last_half_metre_s"] = took
        record.results["real_last_half_metre_s"] = real
        record.checks.append(
            Check(
                "real flight: last half metre, time difference",
                abs(took - real),
                s.gates.last_half_metre_s,
                "s",
            )
        )
    if run.peak_lean_deg > TIPPED_LEAN_DEG:
        record.outcome = "tipped_over"
    elif stopped > REST_SPEED_TOL_M_S:
        record.outcome = "still_moving"
    elif run.peak_stroke_m > lander.legs.travel_m:
        record.outcome = "legs_bottomed_out"
    else:
        record.outcome, record.achieved = "landed", True
    return record


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, TRUTH, grid, plt

    log = {k: np.array(v) for k, v in record.telemetry.items()}
    s = record.scenario
    assert isinstance(s, Scenario)
    t = log["time_s"] - record.results.get("contact_time_s", log["time_s"][-1])
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{s.name} | {record.outcome}")
    axes[0, 0].plot(t, log["altitude_m"] / 1e3, color=TRUTH)
    axes[0, 0].set(title="Height of the soles", ylabel="km")
    axes[0, 1].plot(t, np.linalg.norm(log["velocity_m_s"], axis=1), color=TRUTH)
    axes[0, 1].set(title="Speed", ylabel="m/s")
    axes[0, 2].plot(t, log["mass_kg"], color=TRUTH)
    axes[0, 2].axhline(s.lander.dry_mass_kg, ls="--", color=LIMIT)
    axes[0, 2].set(title="Mass", ylabel="kg")
    late = t > -40
    axes[1, 0].plot(t[late], log["altitude_m"][late], color=TRUTH, label="flown here")
    if s.reference:
        when, real = real_heights(s, record.telemetry)
        when = when - log["time_s"][0] + t[0]
        axes[1, 0].plot(when, real, "o", ms=3, color=LIMIT, label="real altimeter")
    axes[1, 0].set(title="The last 40 s", ylabel="m")
    axes[1, 0].legend()
    axes[1, 1].plot(t[late], log["thrust_n"][late], color=TRUTH, lw=0.6)
    axes[1, 1].set(title="Thrust, pulsed", ylabel="N")
    last = t > -3
    axes[1, 2].plot(
        t[last], log["stroke_m"][last] * 1e3, label=[f"leg {k + 1}" for k in range(LEGS)]
    )
    axes[1, 2].set(title="Honeycomb crushed", ylabel="mm")
    axes[1, 2].legend()
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def _sums(d: dict[str, Any]) -> dict[str, float]:
    s = d["scenario"]
    lander, pull = s["lander"], s["place"]["mu_m3_s2"] / s["place"]["radius_m"] ** 2
    wet, rcs = s["initial"]["mass_kg"], lander["rcs"]
    return dict(
        surface_gravity_m_s2=pull,
        starting_propellant_kg=wet - lander["dry_mass_kg"],
        main_thrust_over_starting_weight=lander["main"]["thrust_n"] / (wet * pull),
        thrusters_over_dry_weight=len(rcs["positions_m"])
        * rcs["thrust_n"]
        / (lander["dry_mass_kg"] * pull),
    )


ABOUT = About(
    goal="Take a lander from orbital speed to standing on the Moon, as Blue Ghost did on 2 March "
    "2025: brake, pitch over, move away from hazards, and set down on legs that crush.",
    equations=(
        Equation(
            "minimise",
            "Effort and time, each phase",
            r"\int_0^{t_{go}} \left(\Gamma + \tfrac{1}{2}\lVert a - g \rVert^2\right) dt",
        ),
        Equation("over", "Acceleration", r"a(t), \quad t_{go}"),
        Equation(
            "dynamics",
            "Motion",
            r"\ddot r = -\frac{\mu\, r}{\lVert r \rVert^3} + \frac{T}{m}",
            (r"\mu",),
        ),
        Equation(
            "dynamics",
            "Each leg",
            r"F = F_{\text{crush}}, \quad \dot s \ge 0",
            (r"F_{\text{crush}}",),
        ),
        Equation(
            "control", "Each pulse", r"a = \frac{6\,(r_f - r)}{t_{go}^2} - \frac{4v + 2v_f}{t_{go}}"
        ),
        Equation("limits", "Main engine", r"T \in \{0,\, T_{\text{main}}\}", (r"T_{\text{main}}",)),
        Equation(
            "limits", "Each thruster", r"T_i \in \{0,\, T_{\text{small}}\}", (r"T_{\text{small}}",)
        ),
        Equation(
            "limits",
            "Turn rate",
            r"\lVert \omega \rVert \le \omega_{\text{max}}",
            (r"\omega_{\text{max}}",),
        ),
        Equation("limits", "Leg stroke", r"0 \le s \le s_{\text{max}}", (r"s_{\text{max}}",)),
        Equation("start", "Distance", r"R\,\varphi(0) = d_0", ("R", "d_0")),
        Equation("start", "Height", "h(0) = h_0", ("h_0",)),
        Equation("start", "Speed", r"\lVert v(0) \rVert = v_0", ("v_0",)),
        Equation("start", "Mass", "m(0) = m_0", ("m_0",)),
        Equation("succeeds", "Sink rate", r"-v_z \le w_{\text{max}}", (r"w_{\text{max}}",)),
        Equation(
            "succeeds", "Drift", r"\lVert v_{xy} \rVert \le u_{\text{max}}", (r"u_{\text{max}}",)
        ),
        Equation(
            "succeeds", "Miss", r"\lVert r - r_f \rVert \le r_{\text{max}}", (r"r_{\text{max}}",)
        ),
        Equation(
            "succeeds",
            "Tilt at rest",
            r"\alpha_{\text{rest}} \le \alpha_{\text{max}}",
            (r"\alpha_{\text{max}}",),
        ),
    ),
    symbols=(
        Symbol("d_0", "Starting distance, over the ground", "scenario.initial.downrange_m"),
        Symbol("h_0", "Starting height", "scenario.initial.altitude_m"),
        Symbol("v_0", "Starting speed", "scenario.initial.speed_m_s"),
        Symbol("m_0", "Starting mass", "scenario.initial.mass_kg"),
        Symbol(r"\mu", "The Moon's pull", "scenario.place.mu_m3_s2"),
        Symbol("R", "The Moon's radius there", "scenario.place.radius_m"),
        Symbol(r"T_{\text{main}}", "Main engine", "scenario.lander.main.thrust_n"),
        Symbol(r"T_{\text{small}}", "Each thruster", "scenario.lander.rcs.thrust_n"),
        Symbol(r"\omega_{\text{max}}", "Fastest turn", "scenario.flight.max_turn_rate_deg_s"),
        Symbol(r"F_{\text{crush}}", "Crush force", "scenario.lander.legs.crush_force_n"),
        Symbol(r"s_{\text{max}}", "Leg travel", "scenario.lander.legs.travel_m"),
        Symbol(r"w_{\text{max}}", "Most sink rate", "scenario.gates.sink_rate_m_s"),
        Symbol(r"u_{\text{max}}", "Most drift", "scenario.gates.drift_m_s"),
        Symbol(r"r_{\text{max}}", "Most miss", "scenario.gates.miss_m"),
        Symbol(r"\alpha_{\text{max}}", "Most tilt at rest", "scenario.gates.rest_tilt_deg"),
    ),
    evidence=(
        "The real lander's altimeter over its last 49 m, from NASA's cameras",
        "Firefly's published times and heights",
    ),
    craft=("lander",),
    sums=_sums,
)

PROBLEM = Problem("lunar_landing", Scenario, execute, plot, ABOUT)
