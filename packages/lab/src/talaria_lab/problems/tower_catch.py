"""A ship that falls belly first, flips, and comes to rest on the arms of its launch tower.

One MuJoCo scene all the way, from the fall to the rest: the ship in air, burning propellant, over
two rails on springs. The arms wait where they are told to. Nothing here steers them.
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
from talaria_contracts import EARTH_SITE_ENU, NS_PER_S, RigidTruth

from ..air import Air, Shape, Surfaces
from ..config import Finite, NonNegative, Positive
from ..control import ideal_rigid_navigation
from ..flip_flight import FLIP, SHUT_DOWN, Computer, Flight, Known, Orders
from ..gimbal import Cluster, Nozzles
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..turning import cross, matrix
from ..verification import Check

Vector = NDArray[np.float64]
UP = np.array([0.0, 0.0, 1.0])
CONTACT_TIME_S = 0.01  # MuJoCo's stiff spring between pin and rail settles over this
SENSED_M = 1e-3  # a pin this close above a rail presses its switch
CONTACT_FROM_M = 1.0  # height of the pins above the rails from which steps are short
RAIL_HALF_THICK_M = 0.5
MOST_LATE_S = 2.0  # a webcast's display behind its picture

# What the checks allow, fixed before the first flight. Reasons are in docs/starship.md.
STEADY_FALL_TOL = 0.02  # of weight, between the air's push and what a steady fall needs
REST_SPEED_TOL_M_S = 5e-3
WEIGHT_TOL = 2e-3
AIR_TOL = 1e-6  # of weight, between Basilisk's push of the air and our own sum
SPEED_BOOKS_TOL_M_S = 0.1  # between the speed lost and what the forces account for
HALF_STEP_TOL_M = 0.05  # at the first touch
FLIP_TOL_DEG = 10.0  # between nose and orders when the flip should be over


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Pins(_Model):
    """Flat steel pads under two fairings, one each side."""

    height_m: Positive  # of their undersides, from the tail
    inner_m: Positive  # from the axis
    outer_m: Positive
    width_m: Positive  # along the arms

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.inner_m >= self.outer_m:
            raise ValueError("inner_m must be less than outer_m")
        return self


class Ship(_Model):
    dry_mass_kg: Positive
    inertia_kg_m2: tuple[
        Positive, Positive, Positive
    ]  # at the starting mass; falls in step with it
    centre_of_mass_m: Positive  # from the tail; stays put
    shape: Shape
    engines: Cluster
    roll_torque_n_m: NonNegative  # cold gas, used when one engine is left
    pins: Pins
    visual: Literal["starship"] | None = None  # which model a viewer may draw


class Tower(_Model):
    name: str
    bearing_deg: Annotated[float, Field(ge=0, lt=360)]  # which way the arms point, from north
    catch_m: Positive  # from the tower's middle out to the middle of the ship
    rail_height_m: Positive
    rail_inner_m: Positive  # from the middle line between the arms
    rail_width_m: Positive
    rail_length_m: Positive  # centred on the catch
    stiffness_n_m: Positive  # each arm
    damping_n_s_m: Positive
    travel_m: Positive
    moving_mass_kg: Positive  # each arm
    friction: Positive
    rocking_m: NonNegative  # moment that resists the ship's rocking on its pins, over the load

    @property
    def along(self) -> Vector:
        b = math.radians(self.bearing_deg)
        return np.array([math.sin(b), math.cos(b), 0.0])

    @property
    def middle_m(self) -> Vector:
        return np.asarray(self.catch_m * self.along + self.rail_height_m * UP)


class Start(_Model):
    """Belly down, nose along the arms. Positions are of the pins as if upright, from the arms."""

    along_m: Finite
    across_m: Finite
    above_m: Positive
    along_m_s: Finite
    across_m_s: Finite
    sink_m_s: NonNegative
    mass_kg: Positive


class Truth(_Model):
    step_ms: Annotated[int, Field(gt=0, le=20)] = 10
    contact_step_us: Annotated[int, Field(gt=0, le=2000)] = 500
    settle_s: Positive = 10.0
    give_up_s: Positive = 120.0
    # Engines that never light. The flight software is not told.
    dead_engines: tuple[Annotated[int, Field(ge=0)], ...] = ()
    # The real air's density over what the flight software believes. It is not told this either.
    thicker_air: Positive = 1.0


class Gates(_Model):
    """What a catch may ask of the arms and the ship."""

    sink_rate_m_s: Positive
    drift_m_s: Positive
    along_m: Positive
    across_m: Positive
    lean_deg: Positive
    twist_deg: Positive  # of the pins about the vertical, from square to the arms
    peak_load: Positive  # on both arms, in weights
    flip_rate_deg_s: Positive = 60.0
    altitude_rms_m: Positive = 20.0
    burn_time_s: Positive = 1.0


class Reference(_Model):
    """A real landing, on a clock that stops when its last engine does."""

    source: str
    # When the altitude shown changed, and the altitude at which it does.
    altitude: tuple[tuple[Positive, Positive], ...] = Field(min_length=3)
    first_engine_s: Positive  # before the last engine stopped


class Scenario(ScenarioBase):
    frame: Literal["earth_site_enu"]
    gravity_m_s2: Positive
    air: Air
    ship: Ship
    tower: Tower
    initial: Start
    flight: Flight
    truth: Truth = Truth()
    gates: Gates
    reference: Reference | None = None

    @model_validator(mode="after")
    def _fits(self) -> Self:
        n = len(self.ship.engines.positions_m)
        used = [p.engines for p in self.flight.phases] + [self.flight.capture.engines]
        if max(used) > n:
            raise ValueError(f"a phase uses more than the ship's {n} engines")
        if any(k >= n for k in self.truth.dead_engines):
            raise ValueError("a dead engine is not one of the ship's")
        if self.initial.mass_kg < self.ship.dry_mass_kg:
            raise ValueError("the ship starts lighter than when dry")
        if self.initial.above_m <= self.flight.flip.ignition_height_m:
            raise ValueError("the ship must start above the height at which its engines light")
        if self.flight.period_ms % self.truth.step_ms:
            raise ValueError("period_ms must be a whole number of steps")
        if not self.tower.rail_inner_m < self.ship.pins.outer_m:
            raise ValueError("the pins do not reach the rails")
        if self.ship.visual == "starship" and n != 3:
            raise ValueError("the model of Starship has 3 engines: leave out visual to fly others")
        return self


def _numbers(v: Any) -> str:
    return " ".join(repr(float(x)) for x in v)


def _model(s: Scenario, position: Vector, quaternion: Vector) -> str:
    ship, tower, pins = s.ship, s.tower, s.ship.pins
    com = ship.centre_of_mass_m
    out, half = (pins.inner_m + pins.outer_m) / 2, (pins.outer_m - pins.inner_m) / 2
    across = np.cross(UP, tower.along)
    turn = Rotation.from_matrix(np.array([tower.along, across, UP]).T).as_quat(scalar_first=True)
    engines = "".join(
        f'<site name="engine_{k}" pos="{x!r} {y!r} {ship.engines.pivot_height_m - com!r}"/>'
        for k, (x, y) in enumerate(ship.engines.positions_m)
    )
    sides = (1, -1)
    pads = "".join(
        f"""<geom type="box" pos="0 {side * out!r} {pins.height_m + 0.05 - com!r}"
          size="{pins.width_m / 2!r} {half!r} 0.05" mass="0"/>"""
        for side in sides
    )
    # Each arm hangs still under its own weight at zero travel.
    sag = tower.moving_mass_kg * s.gravity_m_s2 / tower.stiffness_n_m
    rail = tower.rail_inner_m + tower.rail_width_m / 2
    rails = tower.middle_m - RAIL_HALF_THICK_M * UP
    arms = "".join(
        f"""<body name="arm_{k}" pos="{_numbers(rails + side * rail * across)}"
        quat="{_numbers(turn)}">
      <joint name="give_{k}" type="slide" axis="0 0 1" stiffness="{tower.stiffness_n_m!r}"
        damping="{tower.damping_n_s_m!r}" springref="{sag!r}"/>
      <inertial pos="0 0 0" mass="{tower.moving_mass_kg!r}" diaginertia="1e4 1e4 1e4"/>
      <geom type="box" size="{tower.rail_length_m / 2!r} {tower.rail_width_m / 2!r}
        {RAIL_HALF_THICK_M!r}" mass="0" contype="0" conaffinity="1"/>
    </body>"""
        for k, side in enumerate(sides)
    )  # fmt: skip
    return f"""<mujoco><compiler angle="radian" inertiafromgeom="false"/>
<default><geom contype="1" conaffinity="0" condim="6"
  friction="{tower.friction!r} 0.005 {tower.rocking_m!r}"
  solref="{CONTACT_TIME_S!r} 1"/></default>
<option cone="elliptic" impratio="10" tolerance="1e-14" iterations="200"/>
<worldbody>
  <body name="ship" pos="{_numbers(position)}" quat="{_numbers(quaternion)}">
    <freejoint/>
    <inertial pos="0 0 0" mass="{s.initial.mass_kg!r}"
      diaginertia="{_numbers(ship.inertia_kg_m2)}"/>
    <site name="centre"/>{engines}{pads}
  </body>
  {arms}
</worldbody></mujoco>"""


class _Catch:
    """One flight at one choice of step, and what it left behind. Given another's orders it repeats
    them blindly, so that what differs is the arithmetic and not the decisions."""

    def __init__(self, s: Scenario, finer: int = 1, repeat: _Catch | None = None):
        self.s, self._finer = s, finer
        self._repeat = repeat.orders if repeat else None
        self.orders: list[tuple[Orders, str]] = []
        ship, tower = s.ship, s.tower
        self.surfaces = Surfaces(ship.shape, ship.centre_of_mass_m)
        self.computer = Computer(
            s.flight,
            Known(
                ship.shape, s.air, ship.engines, ship.centre_of_mass_m, ship.pins.height_m,
                ship.inertia_kg_m2, s.initial.mass_kg, ship.roll_torque_n_m,
                tower.middle_m, tower.along, s.gravity_m_s2,
            ),
        )  # fmt: skip
        self.names = self.computer.names
        self.axes = np.array([tower.along, np.cross(UP, tower.along), UP])  # one a row
        self.log: dict[str, list[Any]] = {}
        self.nozzles = Nozzles(ship.engines)
        self.folds = np.radians([p.folded_deg / 2 for p in (ship.shape.forward,) * 2]
                                + [p.folded_deg / 2 for p in (ship.shape.aft,) * 2])  # fmt: skip
        self._fold_rate = np.radians(
            [ship.shape.forward.rate_deg_s] * 2 + [ship.shape.aft.rate_deg_s] * 2
        )
        self.roll_n_m = 0.0
        self.pressed = [False, False]
        self.contact: dict[str, Any] | None = None  # how it was just before it touched
        self.peak_load_n = self.peak_travel_m = 0.0
        self.empty = False
        self.touch_position_m: Vector | None = None
        self.books_m_s = np.zeros(3)  # what engines, air and gravity add to the velocity

        i = s.initial
        upright = tower.middle_m + self.axes.T @ [i.along_m, i.across_m, i.above_m]
        position = upright - (ship.pins.height_m - ship.centre_of_mass_m) * UP
        # Belly down, nose along the arms.
        body = np.array([-UP, self.axes[1], self.axes[0]]).T
        q = Rotation.from_matrix(body).as_quat(scalar_first=True)
        self._mass_kg = i.mass_kg
        sites = ["centre", *(f"engine_{k}" for k in range(len(ship.engines.positions_m)))]
        self.scene = Scene(
            _model(s, position, q), gravity_m_s2=(0.0, 0.0, -s.gravity_m_s2),
            step_ns=self._step_ns(), sites=sites,
        )  # fmt: skip
        self.air = s.air.model_copy(
            update=dict(density_kg_m3=s.air.density_kg_m3 * s.truth.thicker_air)
        )
        self.scene.fly_in("centre", *self.surfaces.for_basilisk(self.air))
        velocity = self.axes.T @ [i.along_m_s, i.across_m_s, -i.sink_m_s]
        self.scene.set_velocity("ship", velocity.tolist(), [0.0] * 3)
        for k, fold in enumerate(self.folds):
            self.scene.set_plate(k, float(fold))
        self._fly()

    def _step_ns(self, contact: bool = False) -> int:
        t = self.s.truth
        return (t.contact_step_us * 1000 if contact else t.step_ms * 1_000_000) // self._finer

    def _truth(self) -> RigidTruth:
        b = self.scene.body("ship")
        q = np.array(b.quaternion)
        return RigidTruth(
            self.scene.time_ns, np.array(b.position_m), np.array(b.velocity_m_s),
            q / np.linalg.norm(q), np.array(b.omega_rad_s), self._mass_kg, EARTH_SITE_ENU,
        )  # fmt: skip

    def _pins(self, truth: RigidTruth) -> tuple[Vector, Vector]:
        """The undersides of the pins, one a row, and the middle's velocity, in the arms' axes."""
        pins, com = self.s.ship.pins, self.s.ship.centre_of_mass_m
        out = (pins.inner_m + pins.outer_m) / 2
        body = matrix(truth.quaternion)
        at = np.array([[0, side * out, pins.height_m - com] for side in (1, -1)])
        where = truth.position_m + at @ body.T - self.s.tower.middle_m
        spin = body @ cross(truth.omega_rad_s, [0.0, 0.0, pins.height_m - com])
        return where @ self.axes.T, self.axes @ (truth.velocity_m_s + spin)

    def _over_rails(self, pins: Vector) -> list[bool]:
        t, p = self.s.tower, self.s.ship.pins
        half = (p.outer_m - p.inner_m) / 2
        return [
            abs(a) < t.rail_length_m / 2
            and t.rail_inner_m - half < side * b < t.rail_inner_m + t.rail_width_m + half
            for (a, b, _), side in zip(pins, (1, -1), strict=True)
        ]

    def _feel(self, truth: RigidTruth) -> None:
        pins, _ = self._pins(truth)
        over = self._over_rails(pins)
        # The pad's lowest corner, for a ship that leans.
        p = self.s.ship.pins
        lean = np.abs(self.axes @ self._nose(truth))
        lowest = lean[0] * p.width_m / 2 + lean[1] * (p.outer_m - p.inner_m) / 2
        for k in range(2):
            gap = pins[k, 2] - self.scene.joint(f"give_{k}") - lowest
            self.pressed[k] = over[k] and -0.1 < gap <= SENSED_M

    @staticmethod
    def _nose(truth: RigidTruth) -> Vector:
        return matrix(truth.quaternion)[:, 2]

    def _ask(self, truth: RigidTruth) -> Orders:
        if self._repeat is None:
            orders = self.computer.command(
                ideal_rigid_navigation(truth), (self.pressed[0], self.pressed[1])
            )
        else:
            k = min(len(self.orders), len(self._repeat) - 1)
            orders, self.computer.phase = self._repeat[k]
        self.orders.append((orders, self.computer.phase))
        return orders

    def _fly(self) -> None:
        s, scene, ship = self.s, self.scene, self.s.ship
        dead = set(s.truth.dead_engines)
        tick_ns = s.truth.step_ms * 1_000_000
        ticks = s.flight.period_ms // s.truth.step_ms
        end_ns = round(s.truth.give_up_s * NS_PER_S)
        truth = self._truth()
        self._note(truth)
        close = False
        while truth.time_ns < end_ns:
            orders = self._ask(truth)
            if self.computer.phase == SHUT_DOWN:
                end_ns = min(end_ns, self._stopped_ns(truth) + round(s.truth.settle_s * NS_PER_S))
            lit = [k for k in orders.lit if k not in dead]
            for _ in range(ticks):
                dt = tick_ns / NS_PER_S
                self.nozzles.follow(lit, orders.throttle, np.array(orders.swivel_rad), dt)
                most = self._fold_rate * dt
                self.folds = self.folds + np.clip(
                    np.array(orders.folds_rad) - self.folds, -most, most
                )
                for k, fold in enumerate(self.folds):
                    scene.set_plate(k, float(fold))
                self.roll_n_m = orders.roll_n_m
                forces = self.nozzles.forces_n
                for k, force in enumerate(forces):
                    scene.push(f"engine_{k}", force.tolist(), [0.0] * 3)
                scene.push("centre", [0.0] * 3, [0.0, 0.0, self.roll_n_m])
                flow = float(np.linalg.norm(forces, axis=1).sum()) * ship.engines.flow_per_newton
                scene.burn("ship", flow)
                if self._mass_kg - flow * dt < ship.dry_mass_kg:
                    self.empty = True
                    return
                pins, _ = self._pins(truth)
                if not close and pins[:, 2].min() < CONTACT_FROM_M:
                    close = True
                    scene.set_step(self._step_ns(contact=True))
                before, step = truth, self._step_ns(contact=True)
                if self.contact is None:
                    pushed = self._pushed(truth, forces.sum(0))
                until = scene.time_ns + tick_ns
                while scene.time_ns < until:
                    scene.advance(min(scene.time_ns + (step if close else tick_ns), until))
                    if close:
                        t = scene.totals()
                        self.peak_load_n = max(self.peak_load_n, t.normal_force_n)
                        if t.contacts and self.contact is None:
                            self._touch(before)
                self._mass_kg = scene.totals().mass_kg - 2 * s.tower.moving_mass_kg
                truth = self._truth()
                if self.contact is None:
                    self.books_m_s += (pushed + self._pushed(truth, forces.sum(0))) / 2 * dt
                if close:
                    self._feel(truth)
                    self.peak_travel_m = max(
                        self.peak_travel_m, *(-scene.joint(f"give_{k}") for k in (0, 1))
                    )
                    if self.computer.phase != SHUT_DOWN or scene.time_ns % (5 * tick_ns) == 0:
                        self._note(truth)
                if self._pins(truth)[0][:, 2].max() < -5.0:
                    return  # past the arms
                if self._repeat is not None and self.contact is not None:
                    return
            if not close:
                self._note(truth)

    def _pushed(self, truth: RigidTruth, engines_n: Vector) -> Vector:
        """The acceleration that engines, our own sum of the air's push, and gravity give."""
        body = matrix(truth.quaternion)
        force = engines_n + self._own_air(truth, body)
        return np.asarray(body @ force / truth.mass_kg - self.s.gravity_m_s2 * UP)

    def _own_air(self, truth: RigidTruth, body: Vector) -> Vector:
        air = self.air
        through = (truth.velocity_m_s - np.array(air.wind_m_s)) @ body
        density = air.density(float(truth.position_m[2]))
        return self.surfaces.load(density, through, truth.omega_rad_s, self.folds.tolist())[0]

    def air_gap(self, rows: NDArray[np.bool_]) -> float:
        """The most by which Basilisk's push of the air differs from our own sum."""
        worst = 0.0
        for k in np.flatnonzero(rows)[1:]:
            q, v = np.array(self.log["quaternion"][k]), np.array(self.log["velocity_m_s"][k])
            body = Rotation.from_quat(q, scalar_first=True)
            height = self.log["position_m"][k][2]
            own = self.surfaces.load(
                self.air.density(height),
                body.inv().apply(v - np.array(self.s.air.wind_m_s)),
                np.array(self.log["omega_rad_s"][k]),
                np.radians(self.log["flap_deg"][k]).tolist(),
            )[0]
            gap = np.linalg.norm(body.apply(own) - self.log["air_force_n"][k])
            worst = max(worst, float(gap))
        return worst

    def _stopped_ns(self, truth: RigidTruth) -> int:
        at = self.computer.starts.get(SHUT_DOWN)
        return truth.time_ns if at is None else round(at * NS_PER_S)

    def _touch(self, before: RigidTruth) -> None:
        pins, v = self._pins(before)
        nose = self.axes @ self._nose(before)
        reach = pins[0] - pins[1]
        self.touch_position_m = np.array(before.position_m)
        self.speed_at_touch_m_s = np.array(before.velocity_m_s)
        self.contact = dict(
            time_s=before.time_ns / NS_PER_S,
            sink_m_s=-float(v[2]),
            drift_m_s=float(np.hypot(v[0], v[1])),
            along_m=float(pins[:, 0].mean()),
            across_m=float(pins[:, 1].mean()),
            lean_deg=math.degrees(math.acos(float(np.clip(nose[2], -1, 1)))),
            twist_deg=math.degrees(math.atan2(-float(reach[0]), float(reach[1]))),
        )

    def _note(self, truth: RigidTruth) -> None:
        s, scene = self.s, self.scene
        pins, _ = self._pins(truth)
        upright = truth.position_m + (s.ship.pins.height_m - s.ship.centre_of_mass_m) * UP
        body = Rotation.from_quat(truth.quaternion, scalar_first=True)
        force, turn = scene.air_load()
        through = body.inv().apply(truth.velocity_m_s - np.array(s.air.wind_m_s))
        nose = self.axes @ body.apply(UP)
        speed = float(np.linalg.norm(through))
        row: dict[str, Any] = dict(
            time_s=truth.time_ns / NS_PER_S,
            position_m=truth.position_m,
            velocity_m_s=truth.velocity_m_s,
            quaternion=truth.quaternion,
            omega_rad_s=truth.omega_rad_s,
            mass_kg=truth.mass_kg,
            above_arms_m=(upright - s.tower.middle_m)[2],
            pins_m=np.ravel(pins),
            phase=self.names.index(self.computer.phase),
            pitch_deg=math.degrees(math.atan2(nose[2], nose[0])),
            angle_of_attack_deg=math.degrees(math.acos(float(through[2]) / max(speed, 1e-9))),
            throttle=self.nozzles.throttle,
            gimbal_deg=np.degrees(self.nozzles.swivel_rad).ravel(),
            thrust_n=np.linalg.norm(self.nozzles.forces_n, axis=1).sum(),
            roll_torque_n_m=self.roll_n_m,
            flap_deg=np.degrees(self.folds),
            air_force_n=body.apply(force),
            air_torque_n_m=turn,
            arm_travel_m=[-scene.joint(f"give_{k}") for k in (0, 1)],
            pin_contact=self.pressed,
            # On the arms: MuJoCo gives it for the later of the two bodies in the scene.
            arm_force_n=scene.totals().contact_force_n,
        )  # fmt: skip
        for key, value in row.items():
            self.log.setdefault(key, []).append(np.round(np.asarray(value, float), 9).tolist())


def _angle_deg(a: Vector, b: Vector) -> Vector:
    """Between directions, one a row."""
    cosine = (a * b).sum(-1) / np.linalg.norm(a, axis=-1) / np.linalg.norm(b, axis=-1)
    return np.asarray(np.degrees(np.arccos(np.clip(cosine, -1, 1))))


def against_reference(
    s: Scenario, log: dict[str, list[Any]], stopped_s: float
) -> tuple[Vector, float, float]:
    """Flown height minus the real ship's at each of its readings, the height added to the readings,
    and how late they are taken to be. What the display measures its height from, and how far behind
    the picture it runs, are not known. Both are fitted: height freely, the delay up to 2 s."""
    assert s.reference is not None
    before, reading = np.array(s.reference.altitude).T
    best: tuple[float, Vector, float, float] | None = None
    for late in np.linspace(0, MOST_LATE_S, 81):
        at = stopped_s - before - late
        off = np.interp(at, log["time_s"], log["above_arms_m"]) - reading
        rms = float(off.std())
        if at[0] >= log["time_s"][0] and (best is None or rms < best[0]):
            best = rms, np.asarray(off - off.mean()), float(off.mean()), float(late)
    if best is None:
        raise ValueError("the flight starts after the first real reading")
    return best[1:]


def _flown(run: _Catch, s: Scenario) -> tuple[list[Check], dict[str, float]]:
    """What can be said of any flight that reached the end of its flip."""
    log, starts = run.log, run.computer.starts
    t = np.array(log["time_s"])
    lit = int(np.searchsorted(t, starts[FLIP] - 1e-6))
    flip = s.flight.flip
    done = int(np.searchsorted(t, starts[s.flight.phases[0].name] - 1e-6))
    weight = log["mass_kg"][lit] * s.gravity_m_s2
    push = float(log["air_force_n"][lit][2]) / weight
    rate = np.degrees(np.linalg.norm(np.array(log["omega_rad_s"][lit : done + 1]), axis=1))
    lean = float(log["pitch_deg"][done]) - 90 - flip.past_upright_deg
    results = dict(
        fall_speed_m_s=-float(log["velocity_m_s"][lit][2]),
        fall_push_in_weights=push,
        fall_angle_of_attack_deg=float(log["angle_of_attack_deg"][lit]),
        ignition_height_m=float(log["above_arms_m"][lit]),
        flip_peak_rate_deg_s=float(rate.max()),
        flip_error_deg=lean,
        height_lost_in_flip_m=float(log["above_arms_m"][lit] - log["above_arms_m"][done]),
    )
    # Falling into thicker air, a craft at its steady speed is always slowing down a little.
    steady = 1 + results["fall_speed_m_s"] ** 2 / (2 * s.gravity_m_s2 * s.air.scale_height_m)
    checks = [
        Check("fall: air's push minus a steady fall's, in weights", abs(push - steady),
              STEADY_FALL_TOL, ""),
        Check("flip: angle from the one ordered at its end", abs(lean), FLIP_TOL_DEG, "deg"),
        Check("flip: peak turn rate", results["flip_peak_rate_deg_s"],
              s.gates.flip_rate_deg_s, "deg/s"),
    ]  # fmt: skip
    return checks, results


def execute(s: Scenario) -> Record:
    run = _Catch(s)
    ship, tower, gates, log = s.ship, s.tower, s.gates, run.log
    starts = run.computer.starts
    record = Record(
        "tower_catch",
        s,
        "out_of_propellant" if run.empty else "missed_the_arms",
        False,
        [],
        backend=dict(
            backend="basilisk",
            commit=BASILISK_COMMIT,
            integrator="Basilisk svIntegratorRK4 over MuJoCo 3.17.0",
            step_ns=s.truth.step_ms * 1_000_000,
            contact_step_ns=s.truth.contact_step_us * 1000,
            phases=run.names,
            equations=[
                "one rigid body in flat gravity, with propellant flow",
                "air: Jorgensen's slender body in 40 slices, a flat plate for each flap",
                "each arm a mass on a spring and damper, up and down only; friction at the pins",
            ],
            assumptions=[
                "inertia falls in step with mass; the centre of mass stays put; nothing sloshes",
                "engines light at least throttle at once and stop at once",
                "the air's push does not depend on Mach number or on the engines' exhaust",
                "only the pins can touch the tower: hull and arms pass through each other",
                "flat ground, no Earth rotation, no sensor error, wind as told",
            ],
        ),
        results=dict(
            propellant_used_kg=s.initial.mass_kg - log["mass_kg"][-1],
            propellant_left_kg=log["mass_kg"][-1] - ship.dry_mass_kg,
            **run.computer.summary,
        ),
        telemetry=log,
    )
    if s.flight.phases[0].name in starts:
        record.checks, results = _flown(run, s)
        record.results |= results
    if run.contact is None or SHUT_DOWN not in starts:
        return record

    c, end = run.contact, {k: np.array(v[-1]) for k, v in log.items()}
    weight = float(end["mass_kg"]) * s.gravity_m_s2
    speed = float(np.linalg.norm(end["velocity_m_s"]))
    burn = starts[SHUT_DOWN] - starts[FLIP]
    # By the arms' springs. The push at one instant flickers by 2% as MuJoCo's points of contact
    # come and go under a pin lying nearly flat, while the ship itself stays still.
    on = abs(float(end["arm_travel_m"].sum()) * tower.stiffness_n_m / weight - 1)
    gap = run.air_gap(np.array(log["time_s"]) <= c["time_s"])
    books = run.speed_at_touch_m_s - np.array(log["velocity_m_s"][0]) - run.books_m_s
    half = _Catch(s, finer=2, repeat=run)
    moved = (
        math.inf
        if half.touch_position_m is None or run.touch_position_m is None
        else float(np.linalg.norm(half.touch_position_m - run.touch_position_m))
    )
    record.results |= {f"contact_{k}": v for k, v in c.items()} | dict(
        burn_s=burn,
        peak_arm_load_n=run.peak_load_n,
        peak_arm_travel_m=run.peak_travel_m,
        rest_speed_m_s=speed,
        rest_lean_deg=float(abs(90 - end["pitch_deg"])),
        half_step_moves_m=moved,
    )
    record.checks += [
        Check("contact: sink rate", c["sink_m_s"], gates.sink_rate_m_s, "m/s"),
        Check("contact: drift", c["drift_m_s"], gates.drift_m_s, "m/s"),
        Check("contact: off the catch along the arms", abs(c["along_m"]), gates.along_m, "m"),
        Check("contact: off the middle of the arms", abs(c["across_m"]), gates.across_m, "m"),
        Check("contact: lean", c["lean_deg"], gates.lean_deg, "deg"),
        Check("contact: twist", abs(c["twist_deg"]), gates.twist_deg, "deg"),
        Check("arms: peak load, in weights", run.peak_load_n / weight, gates.peak_load, ""),
        Check("arms: peak travel", run.peak_travel_m, tower.travel_m, "m"),
        Check("rest: speed", speed, REST_SPEED_TOL_M_S, "m/s"),
        Check("rest: arms' springs against the weight, in weights", on, WEIGHT_TOL, ""),
        Check("rest: pins off the arms", 2.0 - float(end["pin_contact"].sum()), 0.0, ""),
        Check("air: Basilisk's push against our own, in weights", gap / weight, AIR_TOL, ""),
        Check("books: velocity not accounted for", float(np.linalg.norm(books)),
              SPEED_BOOKS_TOL_M_S, "m/s"),
        Check("half step: first touch moves", moved, HALF_STEP_TOL_M, "m"),
    ]  # fmt: skip
    if s.reference is not None:
        off, added, late = against_reference(s, log, starts[SHUT_DOWN])
        rms = float(np.sqrt(np.mean(off**2)))
        record.results |= dict(
            reference_altitude_worst_m=float(np.abs(off).max()),
            reference_height_added_m=added,
            reference_late_s=late,
        )
        record.checks += [
            Check("real flight: height, rms difference", rms, gates.altitude_rms_m, "m"),
            Check("real flight: time from first engine lit to last out, difference",
                  abs(burn - s.reference.first_engine_s), gates.burn_time_s, "s"),
        ]  # fmt: skip
    if speed > REST_SPEED_TOL_M_S or not end["pin_contact"].all():
        record.outcome = "not_at_rest"
    elif run.peak_travel_m > tower.travel_m:
        record.outcome = "arms_bottomed_out"
    else:
        record.outcome, record.achieved = "caught", True
    return record


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, TRUTH, grid, plt

    log = {k: np.array(v) for k, v in record.telemetry.items()}
    s = record.scenario
    assert isinstance(s, Scenario)
    stopped = record.results.get(f"{SHUT_DOWN}_starts_s", float(log["time_s"][-1]))
    t = log["time_s"] - stopped
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{s.name} | {record.outcome}")
    axes[0, 0].plot(t, log["above_arms_m"], color=TRUTH, label="flown here")
    if s.reference:
        before, real = np.array(s.reference.altitude).T
        added = record.results.get("reference_height_added_m", 0.0)
        late = record.results.get("reference_late_s", 0.0)
        axes[0, 0].plot(-before - late, real + added, "o", ms=3, color=LIMIT, label="webcast")
        axes[0, 0].legend()
    axes[0, 0].set(title="Height of the pins above the arms", ylabel="m")
    axes[0, 1].plot(t, -log["velocity_m_s"][:, 2], color=TRUTH)
    axes[0, 1].set(title="Rate of descent", ylabel="m/s")
    axes[0, 2].plot(t, log["pitch_deg"], color=TRUTH)
    axes[0, 2].set(title="Nose above level", ylabel="deg")
    axes[1, 0].plot(
        t, log["throttle"], label=[f"engine {k + 1}" for k in range(log["throttle"].shape[1])]
    )
    axes[1, 0].set(title="Throttle", ylabel="share")
    axes[1, 0].legend()
    axes[1, 1].plot(t, log["flap_deg"], label=["forward +y", "forward -y", "aft +y", "aft -y"])
    axes[1, 1].set(title="Flaps folded", ylabel="deg")
    axes[1, 1].legend()
    pins = log["pins_m"].reshape(-1, 2, 3)
    axes[1, 2].plot(t, pins[:, 0, 0], label="along the arms")
    axes[1, 2].plot(t, pins.mean(1)[:, 1], label="across")
    axes[1, 2].set(title="Pins from the catch", ylabel="m")
    axes[1, 2].legend()
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def _sums(d: dict[str, Any]) -> dict[str, float]:
    s = d["scenario"]
    wet, engines = s["initial"]["mass_kg"], s["ship"]["engines"]
    one = engines["thrust_n"] / (wet * s["gravity_m_s2"])
    return dict(
        starting_propellant_kg=wet - s["ship"]["dry_mass_kg"],
        most_thrust_over_starting_weight=one * len(engines["positions_m"]),
        least_thrust_over_starting_weight=one * engines["least_throttle"],
    )


ABOUT = About(
    goal="Bring a ship down from a fall on its belly: light its engines, turn it upright, and "
    "lower it onto the arms of its launch tower.",
    equations=(
        Equation(
            "dynamics",
            "Motion",
            r"m\,\ddot r = T + F_{\text{air}} + F_{\text{arms}} - m\,g\,\hat z",
            (r"g",),
        ),
        Equation(
            "dynamics",
            "Air",
            r"\rho(h) = \rho_0\, e^{-h/H}",
            (
                r"\rho_0",
                r"H",
            ),
        ),
        Equation(
            "dynamics", "Propellant", r"\dot m = -\lVert T \rVert / (I_{sp}\, g_0)", (r"I_{sp}",)
        ),
        Equation(
            "dynamics",
            "Each arm",
            r"F = -k\,s - c\,\dot s",
            (
                r"k",
                r"c",
            ),
        ),
        Equation("control", "Engines light", r"h = h_i", (r"h_i",)),
        Equation("control", "Turn upright", r"\theta: 90^\circ \to 0 \text{ in } t_f", (r"t_f",)),
        Equation(
            "control",
            "Height",
            r"a_z = a_{\text{ref}} + \omega_h^2\, e + 2\,\omega_h\, \dot e",
            (r"\omega_h",),
        ),
        Equation("control", "Last metres", r"v_z \to -v_c", (r"v_c",)),
        Equation(
            "limits",
            "Each engine",
            r"\eta_{\text{min}}\, T_e \le T \le T_e",
            (
                r"\eta_{\text{min}}",
                r"T_e",
            ),
        ),
        Equation("limits", "Swivel", r"\delta \le \delta_{\text{max}}", (r"\delta_{\text{max}}",)),
        Equation(
            "limits", "Lean while landing", r"\phi \le \phi_{\text{max}}", (r"\phi_{\text{max}}",)
        ),
        Equation("limits", "Arm travel", r"s \le s_{\text{max}}", (r"s_{\text{max}}",)),
        Equation("start", "Height above the arms", r"h(0) = h_0", (r"h_0",)),
        Equation("start", "Along the arms", r"x(0) = x_0", (r"x_0",)),
        Equation("start", "Sink rate", r"-v_z(0) = w_0", (r"w_0",)),
        Equation("start", "Mass", r"m(0) = m_0", (r"m_0",)),
        Equation("succeeds", "Sink rate", r"-v_z \le w_{\text{max}}", (r"w_{\text{max}}",)),
        Equation(
            "succeeds", "Drift", r"\lVert v_{xy} \rVert \le u_{\text{max}}", (r"u_{\text{max}}",)
        ),
        Equation(
            "succeeds",
            "Off the catch, along",
            r"\lvert x \rvert \le x_{\text{max}}",
            (r"x_{\text{max}}",),
        ),
        Equation(
            "succeeds",
            "Off the middle, across",
            r"\lvert y \rvert \le y_{\text{max}}",
            (r"y_{\text{max}}",),
        ),
        Equation("succeeds", "Lean at contact", r"\phi \le \phi_c", (r"\phi_c",)),
        Equation(
            "succeeds",
            "Load on the arms",
            r"F \le n_{\text{max}}\, m\, g",
            (
                r"n_{\text{max}}",
                r"g",
            ),
        ),
    ),
    symbols=(
        Symbol(r"h_0", "Starting height above the arms", "scenario.initial.above_m"),
        Symbol(r"x_0", "Start, along the arms", "scenario.initial.along_m"),
        Symbol(r"w_0", "Starting sink rate", "scenario.initial.sink_m_s"),
        Symbol(r"m_0", "Starting mass", "scenario.initial.mass_kg"),
        Symbol(r"g", "Gravity", "scenario.gravity_m_s2"),
        Symbol(r"\rho_0", "Air density on the ground", "scenario.air.density_kg_m3"),
        Symbol(r"H", "Height over which it thins", "scenario.air.scale_height_m"),
        Symbol(r"T_e", "Each engine", "scenario.ship.engines.thrust_n"),
        Symbol(r"\eta_{\text{min}}", "Least throttle", "scenario.ship.engines.least_throttle"),
        Symbol(r"I_{sp}", "Specific impulse", "scenario.ship.engines.isp_s"),
        Symbol(r"\delta_{\text{max}}", "Most swivel", "scenario.ship.engines.gimbal_deg"),
        Symbol(r"h_i", "Height at which engines light", "scenario.flight.flip.ignition_height_m"),
        Symbol(r"t_f", "Time to turn upright", "scenario.flight.flip.duration_s"),
        Symbol(r"\omega_h", "Height bandwidth", "scenario.flight.height_bandwidth_rad_s"),
        Symbol(r"\phi_{\text{max}}", "Most lean", "scenario.flight.max_lean_deg"),
        Symbol(r"v_c", "Last sink rate aimed for", "scenario.flight.capture.descent_speed_m_s"),
        Symbol(r"k", "Arm stiffness", "scenario.tower.stiffness_n_m"),
        Symbol(r"c", "Arm damping", "scenario.tower.damping_n_s_m"),
        Symbol(r"s_{\text{max}}", "Arm travel", "scenario.tower.travel_m"),
        Symbol(r"w_{\text{max}}", "Most sink rate", "scenario.gates.sink_rate_m_s"),
        Symbol(r"u_{\text{max}}", "Most drift", "scenario.gates.drift_m_s"),
        Symbol(r"x_{\text{max}}", "Most off, along", "scenario.gates.along_m"),
        Symbol(r"y_{\text{max}}", "Most off, across", "scenario.gates.across_m"),
        Symbol(r"\phi_c", "Most lean at contact", "scenario.gates.lean_deg"),
        Symbol(r"n_{\text{max}}", "Most load on the arms, in weights", "scenario.gates.peak_load"),
    ),
    evidence=(
        "Heights shown on the webcast of Starship's landing, read frame by frame",
        "Basilisk's push of the air, against a sum of our own",
        "The same orders flown at half the time step",
    ),
    craft=("ship", "tower"),
    sums=_sums,
)

PROBLEM = Problem("tower_catch", Scenario, execute, plot, ABOUT)
