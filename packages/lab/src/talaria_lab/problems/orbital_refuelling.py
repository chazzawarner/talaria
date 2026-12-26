"""Refuelling in orbit: one ship docks with another of its kind, side to side, and fills its tanks.

Both are free bodies falling round a planet, in one scene from start to finish, steered by pulsed
thrusters alone. In each, two liquids slide along their tanks. Four probes on one sprung frame meet
the target's drogues, latch, and bring the two to rest. Then the pair is locked and flies as one: it
pushes along its long axis so that the liquid lies over the outlets, and opens the valves.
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

from ..config import NonNegative, Positive
from ..control import ideal_rigid_navigation, lvlh
from ..proximity import AttitudeHold, Flight, Pilot, TargetHold
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..tanks import FACING, STAGES, StackFlight, StackOrders, StackPilot, Tanker, joined
from ..thrusters import Allocator
from ..turning import cross, matrix
from ..verification import Check
from .docking import (
    CONTACT_TIME_S,
    REST_SPEED_TOL_M_S,
    SLIP_TOL_DEG,
    SLIP_TOL_M,
    Limits,
    Relative,
    capture_checks,
    relative,
)
from .orbital_docking import Orbit, _Grip, _numbers, _runs

Vector = NDArray[np.float64]

NEAR_M = 1.0  # between docking planes: from here every step is watched for contact
CHUNK_NS = 100_000_000  # and otherwise the flight is looked at this often
STILL_M_S = 1e-4  # the locks close once the two hardly move
STILL_DEG_S = 1e-3
WAIT_S = 200.0  # for that, at most
TIP_M, DROGUE_M = 0.1, 0.3  # radii of a probe's round tip, and of the plate that it meets
OVER_M = 0.05  # liquid this close to the bottom of its tank covers the outlet

# What the checks allow. Momentum is judged against all that the thrusters gave.
MOMENTUM_TOL = 1e-6
MASS_TOL_KG = 1e-3
MOVED_TOL = 5e-3  # of what was to move
END_RATE_TOL_DEG_S = 0.01
HALF_STEP_TIME_TOL_S = 0.05
HALF_STEP_ATTITUDE_TOL_DEG = 0.5
HALF_STEP_MOVED_TOL = 1e-3

KINDS = ("oxygen", "methane")
SHIPS = ("chaser", "target")
PHASE_AT_REST = "coming_to_rest"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Ship(Tanker):
    """Both ships are this one. See tanks.py for its axes."""

    visual: Literal["starship"] | None = None  # how to draw it; the dynamics ignore it
    port_m: Positive  # out from the long axis to the docking plane
    connection_m: Positive  # the station where propellant crosses, on the docking side


class Load(_Model):
    propellant_kg: Positive
    # How far up its tanks the liquid floats at first: 0 lies at the bottom, 1 at the top.
    afloat: Annotated[float, Field(ge=0, le=1)] = 0.5


class Target(Load):
    """It keeps its docking side to the planet and its nose along the orbit."""

    attitude_bandwidth_rad_s: Positive


class Mechanism(_Model):
    """Probes on the chaser: one frame on springs and dampers that give every way."""

    tips_m: tuple[tuple[float, float], ...] = Field(min_length=3)  # y, and station
    mass_kg: Positive
    inertia_kg_m2: Positive  # about every axis, with what its actuators' gearing adds
    travel_m: Positive
    stiffness_n_m: Positive
    damping_n_s_m: NonNegative
    tilt_stiffness_n_m_rad: Positive
    tilt_damping_n_m_s_rad: NonNegative
    lock_s: Positive  # after capture, before the two may be locked
    peak_load_n: Positive  # neither the probes nor the locks may pass more than this


class Truth(_Model):
    step_ms: Annotated[int, Field(gt=0, le=20)] = 20
    contact_step_us: Annotated[int, Field(gt=0, le=10_000)] = 5000
    parted_s: Positive = 30.0  # flown on after a contact that did not hold
    give_up_s: Positive  # to be docked by


class Gates(_Model):
    hold_m: Positive = 0.5  # off its place when a hold ends
    corridor_deg: Positive = 10.0  # either side of the docking axis, on straight lines
    attitude_deg: Positive = 5.0  # off, at worst, once joined


class Scenario(ScenarioBase):
    schema_: Literal["talaria.orbital_refuelling/1"] = Field(alias="schema")
    frame: Literal["LVLH_ROTATING"]
    orbit: Orbit
    ship: Ship
    chaser: Load
    target: Target
    mechanism: Mechanism
    capture_limits: Limits
    flight: Flight
    stack: StackFlight
    truth: Truth
    gates: Gates = Gates()

    @model_validator(mode="after")
    def _it_fits_together(self) -> Self:
        ship, moved = self.ship, self.stack.moved_kg
        if ship.thrusters.tick_ms % self.truth.step_ms:
            raise ValueError("a thruster's tick must be a whole number of steps")
        if self.truth.contact_step_us * 2 > CONTACT_TIME_S * 1e6:
            raise ValueError("contact_step_us is too long for the contact model")
        if moved >= self.chaser.propellant_kg:
            raise ValueError("the chaser has less propellant than it is to give")
        if not (
            ship.holds(self.chaser.propellant_kg) and ship.holds(self.target.propellant_kg + moved)
        ):
            raise ValueError("the propellant does not fit in the ship's tanks")
        if ship.port_m <= max(t.radius_m for t in ship.tanks):
            raise ValueError("port_m must be outside the tanks")
        if min(self.stack.rest_s, self.stack.settle_s) * 1000 < ship.thrusters.window_ms:
            raise ValueError("rest_s and settle_s must each last a thruster window")
        return self


TARGET_ATTITUDE = Rotation.from_matrix([[0, 0, 1], [0, -1, 0], [1, 0, 0]])  # body to LVLH axes


def _frame(s: Scenario) -> tuple[Vector, Vector]:
    """The middle of the probes' tips in body axes, and each tip from there."""
    tips = np.array(
        [[s.ship.port_m, y, z - s.ship.centre_of_mass_m] for y, z in s.mechanism.tips_m]
    )
    middle = tips.mean(axis=0)
    return middle, tips - middle


def _hull(s: Scenario) -> tuple[float, Vector, Vector]:
    """The chaser's structure without the probes, which the ship's own figures count in."""
    m, whole = s.mechanism, np.diag(s.ship.inertia_kg_m2)
    mass, at = s.ship.dry_mass_kg - m.mass_kg, _frame(s)[0]
    if mass <= 0:
        raise ValueError("the probes are too heavy for their ship")
    offset = -m.mass_kg * at / mass
    none = np.zeros((3, 3))
    _, _, apart = joined([(mass, offset, none), (m.mass_kg, at, none)])
    inertia = whole - m.inertia_kg_m2 * np.eye(3) - apart
    if np.linalg.eigvalsh(inertia)[0] <= 0:
        raise ValueError("the probes are too heavy for their ship")
    return mass, offset, inertia


def _model(s: Scenario, places: dict[str, tuple[Vector, Rotation]]) -> str:
    ship, probes = s.ship, s.mechanism

    def pose(name: str) -> str:
        at, turn = places[name]
        return f'pos="{_numbers(at)}" quat="{_numbers(turn.as_quat(scalar_first=True))}"'

    def inertial(mass: float, at: Vector, i: Vector) -> str:
        full = _numbers([i[0, 0], i[1, 1], i[2, 2], i[0, 1], i[0, 2], i[1, 2]])
        return f'<inertial pos="{_numbers(at)}" mass="{mass!r}" fullinertia="{full}"/>'

    def inside(name: str, load: Load) -> str:
        out = [f'<site name="{name}_thrusters"/>']
        connection = ship.connection_m - ship.centre_of_mass_m
        out.append(f'<site name="{name}_connection" pos="{ship.port_m!r} 0 {connection!r}"/>')
        for kind, tank, kg in zip(KINDS, ship.tanks, ship.split(load.propellant_kg), strict=True):
            half = kg / tank.kg_per_m / 2
            low, high = tank.bottom_m + half, tank.top_m - half
            at = low + load.afloat * (high - low) - ship.centre_of_mass_m
            outlet = tank.bottom_m - ship.centre_of_mass_m
            out.append(f"""<site name="{name}_{kind}_outlet" pos="0 0 {outlet!r}"/>
    <body name="{name}_{kind}" pos="0 0 {at!r}">
      <joint name="{name}_{kind}" type="slide" axis="0 0 1" limited="true"
        ref="{at + ship.centre_of_mass_m!r}" range="{low!r} {high!r}" solreflimit="1 1"/>
      {inertial(kg, np.zeros(3), np.diag(tank.turning(kg)))}
    </body>""")
        return "\n".join(out)

    middle, tips = _frame(s)
    back = np.array([TIP_M, 0, 0])
    k, c = probes.stiffness_n_m, probes.damping_n_s_m
    spring = f'type="slide" stiffness="{k!r}" damping="{c!r}"'
    drogue = f'type="cylinder" size="{DROGUE_M!r} 0.05" euler="0 {math.pi / 2!r} 0"'
    plates = [FACING.apply(middle + tip) + [2 * ship.port_m - 0.05, 0, 0] for tip in tips]
    return f"""<mujoco><compiler angle="radian"/>
<option tolerance="1e-14" iterations="200"/>
<default><geom solref="{CONTACT_TIME_S!r} 1" friction="0.2 0.005 0.0001" mass="0"/></default>
<worldbody>
  <body name="target" {pose("target")}><freejoint/>
    {inertial(ship.dry_mass_kg, np.zeros(3), np.diag(ship.inertia_kg_m2))}
    {"".join(f'<geom {drogue} pos="{_numbers(p)}"/>' for p in plates)}
    {inside("target", s.target)}
  </body>
  <body name="chaser" {pose("chaser")}><freejoint/>
    {inertial(*_hull(s))}
    {inside("chaser", s.chaser)}
    <body name="probes" pos="{_numbers(middle)}">
      <joint name="stroke" axis="-1 0 0" range="{-probes.travel_m!r} {probes.travel_m!r}"
        limited="true" {spring}/>
      <joint name="slide_y" axis="0 1 0" {spring}/>
      <joint name="slide_z" axis="0 0 1" {spring}/>
      <joint name="tilt" type="ball" stiffness="{probes.tilt_stiffness_n_m_rad!r}"
        damping="{probes.tilt_damping_n_m_s_rad!r}"/>
      {inertial(probes.mass_kg, np.zeros(3), probes.inertia_kg_m2 * np.eye(3))}
      {"".join(f'<geom size="{TIP_M!r}" pos="{_numbers(tip - back)}"/>' for tip in tips)}
    </body>
  </body>
</worldbody>
<equality>
  <weld name="latch" body1="probes" body2="target" active="false" solref="0.04 1"/>
  <weld name="locks" body1="chaser" body2="target" active="false" solref="0.04 1"/>
</equality></mujoco>"""


def _attitude(state: RigidTruth) -> Rotation:
    return Rotation.from_quat(state.quaternion, scalar_first=True)


class _Valve:
    """One propellant's way across. What it passes ramps up and down, and it passes no liquid while
    none lies over the outlet."""

    def __init__(self, scene: Scene, kind: str, most_kg_s: float, ramp_ns: int):
        self._scene, self._most, self._ramp_ns = scene, most_kg_s, ramp_ns
        self._from, self._to, self._began_ns, self._over_ns = 0.0, 0.0, 0, 1
        through = [f"{a}_{b}" for a, b in (
            ("chaser", f"{kind}_outlet"), ("chaser", "connection"),
            ("target", "connection"), ("target", f"{kind}_outlet"),
        )]  # fmt: skip
        self._pipe = scene.pipe(f"chaser_{kind}", f"target_{kind}", through)
        self.through = through

    @property
    def flow_kg_s(self) -> float:
        share = min(1.0, (self._scene.time_ns - self._began_ns) / self._over_ns)
        return self._from + share * (self._to - self._from)

    def set(self, flowing: bool) -> None:
        to = self._most if flowing else 0.0
        if to == self._to:
            return
        self._from, self._to = self.flow_kg_s, to
        self._began_ns, self._over_ns = self._scene.time_ns, self._ramp_ns
        self._scene.pump(self._pipe, to, self._ramp_ns)


class _Books:
    """What momentum everything should have, from where it was and what acted on it since.

    That is the planet's pull on each body less its pull on the origin, the thrusters, and what the
    burnt propellant took with it. What is in the pipes counts too: liquid crossing from one ship
    to the other has momentum, and the scene's own totals leave it out. Turning is reckoned about
    where the centre of mass was when each interval began, since the pair flies kilometres from the
    origin.
    """

    def __init__(self, flown: _Flown):
        self._f = flown
        self.linear = self.angular = 0.0
        self._off_p, self._off_l = np.zeros(3), np.zeros(3)
        self.open()

    def _held(self) -> tuple[Vector, Vector]:
        """Momentum, and angular momentum about the interval's point."""
        t = self._f.scene.totals()
        p, turning = np.array(t.momentum_n_s), np.array(t.angular_momentum_n_m_s)
        for kind, valve in self._f.valves.items():
            w = valve.flow_kg_s
            if w == 0:
                continue
            way = [self._f.at(f"chaser_{kind}"), *map(self._f.site, valve.through)]
            way.append(self._f.at(f"target_{kind}"))
            p = p + w * (way[-1] - way[0])
            for one, next_one in zip(way, way[1:], strict=False):
                turning = turning + w * cross(one, next_one)
        return p, np.asarray(turning - cross(self._point, p))

    def _acting(self) -> tuple[Vector, Vector]:
        force, torque = np.zeros(3), np.zeros(3)
        for push, place, twist in self._f.outside():
            force, torque = force + push, torque + cross(place - self._point, push) + twist
        return force, torque

    def open(self) -> None:
        """Begin an interval over which the thrusters do not change."""
        self._point = np.array(self._f.scene.totals().centre_of_mass_m)
        self._ns = self._f.scene.time_ns
        self._had, self._pushed = self._held(), self._acting()

    def close(self) -> None:
        dt = (self._f.scene.time_ns - self._ns) / NS_PER_S
        have, pushed = self._held(), self._acting()
        self._off_p += have[0] - self._had[0] - dt * (self._pushed[0] + pushed[0]) / 2
        self._off_l += have[1] - self._had[1] - dt * (self._pushed[1] + pushed[1]) / 2
        self.linear = max(self.linear, float(np.linalg.norm(self._off_p)))
        self.angular = max(self.angular, float(np.linalg.norm(self._off_l)))


Order = tuple[StackOrders, bool]  # and whether to close the locks


class _Flown:
    """One flight at one choice of steps. Given another's orders it repeats them blindly."""

    def __init__(self, s: Scenario, finer: int = 1, repeat: _Flown | None = None):
        self.s, self._finer = s, finer
        self._repeat = repeat.orders if repeat else None
        self.orders: list[Order] = []
        self.log: dict[str, list[Any]] = {}
        jets = self._jets = s.ship.thrusters
        self._n, self._wrenches = len(jets.layout), jets.wrenches
        self._off = (0,) * self._n
        self._on = np.zeros(2 * self._n)
        self.impulse_n_s = np.zeros(2)
        self._fired_s = np.zeros(2 * self._n)  # since the last row
        self._pushed_n_s = np.zeros(
            3
        )  # the chaser by the target, from what it is as each chunk ends
        self._row_ns = 0
        self.meeting: Relative | None = None
        self.latched: _Grip | None = None
        self.locked: _Grip | None = None
        self.stack: StackPilot | None = None
        self.contact_s = self.locked_s = 0.0
        self.peak_probe_n = self.peak_lock_n = self.peak_stroke_m = 0.0
        self.holds_end_off_m: dict[str, float] = {}
        self.leaves_corridor_deg = self.worst_attitude_deg = 0.0
        self.uncovered_s = dict.fromkeys(KINDS, 0.0)
        self.used_at_stage: dict[str, float] = {}
        self.start_kg: dict[str, float] = {}

        orbit, ship = s.orbit, s.ship
        port = np.array([ship.port_m, 0.0, 0.0])
        _, balance, inertia = ship.settled(s.chaser.propellant_kg)
        self.pilot = Pilot(
            s.flight, jets, np.diag(inertia), ship.port_m, port, orbit.mu_m3_s2,
            (balance[0], balance[1], balance[2]),
        )  # fmt: skip
        self.phases = [*self.pilot.names, PHASE_AT_REST, *STAGES]
        _, balance, inertia = ship.settled(s.target.propellant_kg)
        hold = AttitudeHold(
            bandwidth_rad_s=s.target.attitude_bandwidth_rad_s,
            max_torque_n_m=1e9,  # its thrusters set the limit
        )
        self._hold = TargetHold(hold, inertia, TARGET_ATTITUDE)
        self._hold_with = Allocator(jets)
        self._hold_with.balance_about(balance)

        # The orbit lies in ICRF's X-Y plane, and the origin falls where the target begins.
        speed = math.sqrt(orbit.mu_m3_s2 / orbit.radius_m)
        r, v = np.array([orbit.radius_m, 0.0, 0.0]), np.array([0.0, speed, 0.0])
        axes, turning = lvlh(r, v)
        at, facing = self.pilot.begin(TARGET_ATTITUDE)
        level = Rotation.from_matrix(axes.T)
        places = {
            "target": (np.zeros(3), level * TARGET_ATTITUDE),
            "chaser": (axes.T @ at, level * facing),
        }
        self.scene = Scene.in_orbit(
            _model(s, places), orbit=(orbit.mu_m3_s2, r.tolist(), v.tolist()),
            step_ns=s.truth.contact_step_us * 1000 // finer,
            sites=[f"{name}_thrusters" for name in SHIPS], motors=[],
        )  # fmt: skip
        for name in SHIPS:
            for kind, tank in zip(KINDS, ship.tanks, strict=True):
                body = f"{name}_{kind}"
                self.start_kg[body] = self.scene.mass(body)
                self.scene.hold_in_tank(body, body, tank.kg_per_m, tank.bottom_m, tank.top_m)
        ramp_ns = round(s.stack.ramp_s * NS_PER_S)
        self.valves = {
            kind: _Valve(self.scene, kind, most, ramp_ns)
            for kind, most in zip(KINDS, ship.split(s.stack.flow_kg_s), strict=True)
        }
        for name, (place, turn) in places.items():
            moving, spin = np.cross(turning, place), turn.inv().apply(turning)
            self.scene.set_velocity(name, moving.tolist(), spin.tolist())
        self._sites = self._place_sites()
        self._hull = _hull(s)[:2]
        self.look()
        self.books = _Books(self)
        self._fly()

    def _place_sites(self) -> dict[str, tuple[str, Vector]]:
        ship, out = self.s.ship, {}
        for name in SHIPS:
            low = ship.centre_of_mass_m
            out[f"{name}_connection"] = name, np.array([ship.port_m, 0, ship.connection_m - low])
            for kind, tank in zip(KINDS, ship.tanks, strict=True):
                out[f"{name}_{kind}_outlet"] = name, np.array([0, 0, tank.bottom_m - low])
        return out

    # The truth, and what is worked out from it.

    def at(self, body: str) -> Vector:
        return np.array(self.scene.body(body).position_m)

    def site(self, name: str) -> Vector:
        body, arm = self._sites[name]
        state = self.chaser if body == "chaser" else self.target
        return np.asarray(state.position_m - self._origin[0] + matrix(state.quaternion) @ arm)

    def _state(self, body: str) -> RigidTruth:
        b = self.scene.body(body)
        q, (r, v) = np.array(b.quaternion), self._origin
        mass = self.s.ship.dry_mass_kg + sum(self.scene.mass(f"{body}_{k}") for k in KINDS)
        return RigidTruth(
            self.scene.time_ns, r + b.position_m, v + b.velocity_m_s, q / np.linalg.norm(q),
            np.array(b.omega_rad_s), mass, ICRF,
        )  # fmt: skip

    def look(self) -> None:
        origin = self.scene.origin
        assert origin is not None
        self._origin = np.array(origin[0]), np.array(origin[1])
        self.chaser, self.target = self._state("chaser"), self._state("target")
        self.stroke_m = self.scene.joint("stroke")

    def port(self) -> RigidTruth:
        """The target's docking plane, as a body whose x points the way the chaser flies: `FACING`,
        half a turn about z."""
        t, arm = self.target, np.array([self.s.ship.port_m, 0.0, 0.0])
        axes, (w, x, y, z), (p, q, r) = matrix(t.quaternion), t.quaternion, t.omega_rad_s
        swept = axes @ cross(t.omega_rad_s, arm)
        return RigidTruth(
            t.time_ns, t.position_m + axes @ arm, t.velocity_m_s + swept,
            np.array([-z, y, -x, w]), np.array([-p, -q, r]), t.mass_kg, ICRF,
        )  # fmt: skip

    def seen(self) -> Relative:
        """Docking plane to docking plane."""
        return relative(self.chaser, self.port(), self.s.ship.port_m, 0.0)

    def in_lvlh(self) -> tuple[Vector, Vector, Rotation, Rotation]:
        """The chaser among the target's LVLH axes, then how each is turned from them."""
        axes, turning = lvlh(self.target.position_m, self.target.velocity_m_s)
        apart = self.chaser.position_m - self.target.position_m
        v = self.chaser.velocity_m_s - self.target.velocity_m_s - cross(turning, apart)
        to = Rotation.from_matrix(axes)
        return axes @ apart, axes @ v, to * _attitude(self.chaser), to * _attitude(self.target)

    def attitude_error_deg(self) -> float:
        """How far the target is turned from how it should lie among its LVLH axes."""
        return math.degrees((self.in_lvlh()[3] * TARGET_ATTITUDE.inv()).magnitude())

    def lies_at_m(self, body: str) -> tuple[float, float]:
        """Stations of the liquid's lower and upper faces."""
        tank = self.s.ship.tanks[KINDS.index(body.split("_")[1])]
        middle, half = self.scene.joint(body), self.scene.mass(body) / tank.kg_per_m / 2
        return middle - half, middle + half

    def settled(self, kind: str) -> bool:
        tank = self.s.ship.tanks[KINDS.index(kind)]
        return self.lies_at_m(f"chaser_{kind}")[0] - tank.bottom_m < OVER_M

    def outside(self) -> list[tuple[Vector, Vector, Vector]]:
        """All that acts from outside, as a force, where it acts and a torque of its own."""
        s, mu, origin = self.s, self.s.orbit.mu_m3_s2, self._origin[0]
        here = origin / np.linalg.norm(origin) ** 3
        none, out = np.zeros(3), []
        rates = self._burning_kg_s()
        chaser, target = matrix(self.chaser.quaternion), matrix(self.target.quaternion)
        parts = [
            (self._hull[0], self.chaser.position_m - origin + chaser @ self._hull[1]),
            (s.mechanism.mass_kg, self.at("probes")),
            (s.ship.dry_mass_kg, self.target.position_m - origin),
        ]
        for k, name in enumerate(SHIPS):
            for kind, tank in zip(KINDS, s.ship.tanks, strict=True):
                liquid, kg = self.scene.body(f"{name}_{kind}"), self.scene.mass(f"{name}_{kind}")
                at = np.array(liquid.position_m)
                parts.append((kg, at))
                if rate := rates[f"{name}_{kind}"]:
                    # The model keeps the shape that a layer had at the start.
                    first = self.start_kg[f"{name}_{kind}"]
                    spin = matrix(liquid.quaternion) @ (
                        tank.turning(first) / first * liquid.omega_rad_s
                    )
                    out.append((-rate * np.array(liquid.velocity_m_s), at, -rate * spin))
            axes, state = (chaser, self.chaser) if k == 0 else (target, self.target)
            on = self._on[k * self._n : (k + 1) * self._n]
            if on.any():
                wrench = self._wrenches @ on
                out.append((axes @ wrench[:3], state.position_m - origin, axes @ wrench[3:]))
        for mass, at in parts:
            r = origin + at
            pull = mass * mu * (here - r / float(np.linalg.norm(r)) ** 3)
            out.append((np.asarray(pull), at, none))
        return out

    def _burning_kg_s(self) -> dict[str, float]:
        out = {}
        for k, name in enumerate(SHIPS):
            total = float(self._on[k * self._n : (k + 1) * self._n].sum()) * self._jets.flow_kg_s
            for kind, rate in zip(KINDS, self.s.ship.split(total), strict=True):
                out[f"{name}_{kind}"] = rate
        return out

    @property
    def used_kg(self) -> Vector:
        return self.impulse_n_s / self._jets.thrust_n * self._jets.flow_kg_s

    @property
    def time_s(self) -> float:
        return self.scene.time_ns / NS_PER_S

    def phase(self) -> int:
        first = len(self.pilot.names)
        if self.stack is not None:
            return first + 1 + self.stack.stage(self.time_s)
        return first if self.meeting is not None else self.pilot.phase

    # The flight.

    def _order(self) -> Order:
        if self._repeat is not None:
            return self._repeat[min(len(self.orders), len(self._repeat) - 1)]
        own, other = ideal_rigid_navigation(self.chaser), ideal_rigid_navigation(self.target)
        if self.meeting is not None:
            lock = self._at_rest()
            if lock and self.stack is None:
                ship = self.s.ship
                self.stack = StackPilot(self.s.stack, ship, ship, TARGET_ATTITUDE, self.time_s)
            if self.stack is None:
                return StackOrders(self._off, self._off, False), False
            return self.stack.command(own, other), lock
        window_s = self._jets.window_ms / 1000
        torque = self._hold.torque(other)
        still = self._hold_with.ticks(np.zeros(3), window_s * torque)
        return StackOrders(self.pilot.command(own, other, False), still, False), False

    def _at_rest(self) -> bool:
        """Latched for long enough, and hardly moving."""
        if self.latched is None or self.stack is not None:
            return False
        now = self.seen()
        return (
            self.time_s - self.contact_s >= self.s.mechanism.lock_s
            and math.hypot(now.closing_m_s, now.lateral_m_s) < STILL_M_S
            and math.hypot(now.pitch_yaw_rate_deg_s, now.roll_rate_deg_s) < STILL_DEG_S
        )

    def _fly(self) -> None:
        s, scene, jets = self.s, self.scene, self._jets
        tick_ns, n = jets.tick_ms * 1_000_000, jets.ticks
        coarse_ns = s.truth.step_ms * 1_000_000 // self._finer
        fine_ns = s.truth.contact_step_us * 1000 // self._finer
        self._end_ns = round(s.truth.give_up_s * NS_PER_S)
        window = 0
        self._note()
        while scene.time_ns < self._end_ns:
            order, lock = whole = self._order()
            self.orders.append(whole)
            if lock:
                self._lock()
            if self._repeat is None:
                self._watch_flight()
            near = self.meeting is None and float(self.seen().range_m) < NEAR_M
            fine = near or (self.meeting is not None and self.locked is None)
            step_ns = fine_ns if fine else coarse_ns
            chunk_ns = step_ns if near else tick_ns if fine else CHUNK_NS
            scene.set_step(step_ns)
            if self.locked is not None:
                self._turn_valves(order.valves_open)
            until = scene.time_ns
            for on, count in _runs(order.chaser + order.target, n):
                self._fire(on)
                until += count * tick_ns
                while scene.time_ns < until:
                    self._go(min(scene.time_ns + chunk_ns, until), near)
                    if fine and self._due():
                        self._note()
            window += 1
            if not fine and (window % 4 == 0 or self._brisk()):
                self._note()
        if scene.time_ns > self._row_ns:
            self._note()

    def _brisk(self) -> bool:
        """Whether to note every window: on the way in, and for a while after each stage begins."""
        if self.stack is None:
            return self.pilot.phase == len(self.pilot.names) - 1
        starts = self.stack.starts.values()
        return any(0 <= self.time_s - at < 5 for at in starts)

    def _due(self) -> bool:
        """With short steps: every half second, but every tenth just after contact."""
        just = self.meeting is not None and self.time_s - self.contact_s < 10
        return self.scene.time_ns - self._row_ns >= (NS_PER_S // 10 if just else NS_PER_S // 2)

    def _go(self, until_ns: int, near: bool) -> None:
        """On to `until_ns`, with nothing changing on the way. Only when `near` can they touch."""
        scene, repeating = self.scene, self._repeat is not None
        before = self.seen() if near and self.meeting is None else None
        if not repeating:
            self.books.open()
        began, uncovered = scene.time_ns, [k for k in KINDS if not self.settled(k)]
        scene.advance(until_ns)
        seconds = (scene.time_ns - began) / NS_PER_S
        on, n = self._on, self._n
        self._fired_s += on * seconds
        self.impulse_n_s += self._jets.thrust_n * seconds * np.array([on[:n].sum(), on[n:].sum()])
        if self._valves_open:
            for kind in uncovered:
                self.uncovered_s[kind] += seconds
        self.look()
        if not repeating:
            self.books.close()
        if self.meeting is None:
            if before is not None and scene.totals().contacts:
                self._touch(before)
            return
        if self.locked is not None:
            self.worst_attitude_deg = max(self.worst_attitude_deg, self.attitude_error_deg())
        if repeating:
            return
        force = self.load()
        self._pushed_n_s += force * seconds
        load = float(np.linalg.norm(force))
        if self.locked is None:
            self.peak_probe_n = max(self.peak_probe_n, load)
            self.peak_stroke_m = max(self.peak_stroke_m, abs(self.stroke_m))
        else:
            self.peak_lock_n = max(self.peak_lock_n, load)
        for grip in (self.latched, self.locked):
            if grip is not None:
                grip.watch()

    _valves_open = False

    def _turn_valves(self, opened: bool) -> None:
        self._valves_open = opened
        for kind, valve in self.valves.items():
            valve.set(opened and self.settled(kind))

    def _fire(self, on: Vector) -> None:
        if self.meeting is not None and self.locked is None:
            on = np.zeros_like(
                on
            )  # switches in the drogues cut all thrusters until the locks close
        if np.array_equal(on, self._on):
            return
        self._on = on
        for k, name in enumerate(SHIPS):
            wrench = self._wrenches @ on[k * self._n : (k + 1) * self._n]
            self.scene.push(f"{name}_thrusters", wrench[:3].tolist(), wrench[3:].tolist())
        for body, rate in self._burning_kg_s().items():
            self.scene.burn(body, rate)

    def _touch(self, before: Relative) -> None:
        # How they met is how they were a step ago: contact has already slowed them.
        self.meeting, self.contact_s = before, self.time_s
        self._fire(np.zeros_like(self._on))
        wait = self.s.truth.parted_s
        if all(c.passed for c in capture_checks(before, self.s.capture_limits)):
            self.scene.latch("latch", True)
            self.latched = _Grip(self.scene, "probes", "target")
            wait = WAIT_S
        self._end_ns = self.scene.time_ns + round(wait * NS_PER_S)
        self._note()

    def _lock(self) -> None:
        self.scene.latch("locks", True)
        self.locked, self.locked_s = _Grip(self.scene, "chaser", "target"), self.time_s
        lasts = StackPilot(
            self.s.stack, self.s.ship, self.s.ship, TARGET_ATTITUDE, self.time_s
        ).ends_s
        self._end_ns = round(lasts * NS_PER_S)

    def load(self) -> Vector:
        """On the chaser from the target, by touch or through the latch and locks."""
        t = self.scene.totals()
        # MuJoCo puts round shapes before cylinders, so a contact's force is that on the drogues.
        return np.asarray(np.array(t.latch_force_n) - t.contact_force_n)

    def _watch_flight(self) -> None:
        """At each order: is the chaser where it may be, and what has been used so far?"""
        name = self.phases[self.phase()]
        self.used_at_stage.setdefault(name, float(self.used_kg.sum()))
        if self.meeting is not None:
            return
        pilot, phase = self.pilot, self.s.flight.phases[self.pilot.phase]
        r, _, _, turn = self.in_lvlh()
        if phase.kind == "hold":
            off = r - pilot.reference(self.time_s, turn, 0.0).position_m
            self.holds_end_off_m[phase.name] = float(np.linalg.norm(off))
        elif phase.kind == "straight":
            seen = self.seen()
            aside = max(0.0, seen.lateral_m - self.s.capture_limits.lateral_m)
            angle = math.degrees(math.atan2(aside, seen.range_m))
            self.leaves_corridor_deg = max(self.leaves_corridor_deg, angle)

    def balance(self) -> Vector:
        """Where everything's centre of mass is, in the chaser's axes."""
        whole = self._origin[0] + self.scene.totals().centre_of_mass_m
        return np.asarray(_attitude(self.chaser).inv().apply(whole - self.chaser.position_m))

    def _note(self) -> None:
        if self._repeat is not None:
            return
        r, v, chaser, target = self.in_lvlh()
        ns, seen, n = self.scene.time_ns, self.seen(), self._n
        span = (ns - self._row_ns) / NS_PER_S
        share = self._fired_s / span if span else self._fired_s
        probes, turn = self.scene.body("probes"), _attitude(self.chaser).inv()
        probes_at = turn.apply(self._origin[0] + probes.position_m - self.chaser.position_m)
        tilt = turn * Rotation.from_quat(probes.quaternion, scalar_first=True)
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
            range_m=seen.range_m,
            lateral_m=seen.lateral_m,
            closing_m_s=seen.closing_m_s,
            misaligned_deg=math.hypot(seen.pitch_yaw_deg, seen.roll_deg),
            attitude_error_deg=self.attitude_error_deg(),
            probes_m=probes_at,
            probes_tilt_deg=np.degrees(tilt.as_rotvec()),
            chaser_thruster_share=share[:n],
            target_thruster_share=share[n:],
            propellant_used_kg=self.used_kg,
            flow_kg_s=[valve.flow_kg_s for valve in self.valves.values()],
            joint_force_n=turn.apply(self._pushed_n_s / span if span else self._pushed_n_s),
            balance_m=self.balance(),
            latched=float(self.latched is not None),
            locked=float(self.locked is not None),
        )
        for name in SHIPS:
            bodies = [f"{name}_{kind}" for kind in KINDS]
            row[f"{name}_propellant_kg"] = [self.scene.mass(b) for b in bodies]
            row[f"{name}_liquid_m"] = [self.scene.joint(b) for b in bodies]
        for key, value in row.items():
            # To a tenth of a micrometre: enough to draw it, in a third of the space.
            places = 9 if "omega" in key else 7
            self.log.setdefault(key, []).append(np.round(np.asarray(value, float), places).tolist())
        self._fired_s, self._pushed_n_s = np.zeros_like(self._fired_s), np.zeros(3)
        self._row_ns = ns

    def moved_kg(self) -> float:
        """What the target gained, with what it burnt itself."""
        gained = sum(self.scene.mass(f"target_{k}") - self.start_kg[f"target_{k}"] for k in KINDS)
        return float(gained + self.used_kg[1])

    def lost_kg(self) -> float:
        """What is missing from both ships' tanks beyond what was burnt."""
        now = sum(self.scene.mass(body) for body in self.start_kg)
        return float(sum(self.start_kg.values()) - now - self.used_kg.sum())

    def turn_rate_deg_s(self) -> float:
        """Against the LVLH axes."""
        _, turning = lvlh(self.target.position_m, self.target.velocity_m_s)
        spin = self.target.omega_rad_s - _attitude(self.target).inv().apply(turning)
        return math.degrees(float(np.linalg.norm(spin)))


def execute(s: Scenario) -> Record:
    f = _Flown(s)
    record = Record(
        "orbital_refuelling",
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
                "two free rigid bodies, a frame of probes on springs, and four layers of liquid "
                "that slide along their tanks, as MuJoCo computes, among axes that fall round a "
                "point-mass planet but do not turn",
                "on each body, the planet's pull on it less its pull on the origin",
                "each thruster: full thrust or none, for whole ticks, burning from both tanks",
                "liquid in a pipe pushes on it as it starts, stops, and is swung round",
            ],
            assumptions=[
                "each liquid is one flat, rigid layer: it slides from end to end of its tank, but "
                "does not slosh sideways, break up or cling to the walls",
                "nothing boils off, and what drives the flow is not modelled: a valve passes its "
                "set flow whenever liquid covers the outlet, and no liquid when it does not",
                "thrusters start and stop at once, are fed whatever the liquid does, and their "
                "exhaust pushes on nothing",
                "no drag, no uneven gravity, and none that turns a body on its own",
                "probes and drogues meet as round tips on flat plates, without the cones that "
                "would centre them",
                "the latch closes the instant a contact inside the limits begins, as they lie",
                "navigation is without error, and gauges tell how much propellant each ship has",
            ],
        ),
        telemetry=f.log,
    )
    names, gates = f.pilot.names, s.gates
    record.results = dict(
        propellant_used_kg=float(f.used_kg.sum()),
        **{f"{name}_starts_s": at for name, at in f.pilot.starts.items()},
    )
    unflown = [n for n in names if n not in f.pilot.starts]
    given = float(f.impulse_n_s.sum())
    record.checks = [
        Check("guidance: phases never reached", float(len(unflown)), 0.0, ""),
        *(
            Check(f"hold: {name} ends off its place", off, gates.hold_m, "m")
            for name, off in f.holds_end_off_m.items()
        ),
        Check("corridor: angle off the axis", f.leaves_corridor_deg, gates.corridor_deg, "deg"),
        Check("free: mass that is not accounted for", abs(f.lost_kg()), MASS_TOL_KG, "kg"),
        Check("free: momentum against what acted", f.books.linear, MOMENTUM_TOL * given, "N s"),
        Check(
            "free: angular momentum against what acted",
            f.books.angular,
            MOMENTUM_TOL * given * s.ship.port_m,
            "N m s",
        ),
    ]
    if f.meeting is None:
        return record

    record.results |= dict(
        contact_time_s=f.contact_s,
        **{f"contact_{k}": v for k, v in vars(f.meeting).items() if k != "range_m"},
        peak_probe_load_n=f.peak_probe_n,
        peak_stroke_m=f.peak_stroke_m,
    )
    load = s.mechanism.peak_load_n
    record.checks += capture_checks(f.meeting, s.capture_limits) + [
        Check("probes: peak load", f.peak_probe_n, load, "N"),
        Check("probes: peak stroke", f.peak_stroke_m, s.mechanism.travel_m, "m"),
    ]
    if f.latched is None:
        record.outcome = "not_captured"
        return record
    record.checks += [
        Check("latch: worst slip", f.latched.slip_m, SLIP_TOL_M, "m"),
        Check("latch: worst twist", f.latched.slip_deg, SLIP_TOL_DEG, "deg"),
    ]
    if f.locked is None or f.stack is None:
        record.outcome = "not_locked"
        return record
    _judge(record, s, f, f.locked, f.stack)
    return record


def _judge(record: Record, s: Scenario, f: _Flown, locked: _Grip, stack: StackPilot) -> None:
    """The flight of the pair, once locked."""
    half, end = _Flown(s, finer=2, repeat=f), f.seen()
    planned, moved = s.stack.moved_kg, f.moved_kg()
    speed = math.hypot(end.closing_m_s, end.lateral_m_s)
    rate, uncovered = f.turn_rate_deg_s(), max(f.uncovered_s.values())
    apart = math.degrees((_attitude(f.target).inv() * _attitude(half.target)).magnitude())
    used = {name: f.used_at_stage[name] for name in STAGES}
    record.results |= dict(
        locked_s=f.locked_s,
        **{f"{name}_starts_s": at for name, at in stack.starts.items()},
        moved_kg=moved,
        settling_used_kg=used["transferring"] - used["settling"],
        transferring_used_kg=used["finishing"] - used["transferring"],
        worst_attitude_error_deg=f.worst_attitude_deg,
        peak_lock_load_n=f.peak_lock_n,
        joined_offset_m=end.lateral_m,
    )
    record.checks += [
        Check("locks: worst slip", locked.slip_m, SLIP_TOL_M, "m"),
        Check("locks: worst twist", locked.slip_deg, SLIP_TOL_DEG, "deg"),
        Check("locks: peak load", f.peak_lock_n, s.mechanism.peak_load_n, "N"),
        Check("joined: relative speed", speed, REST_SPEED_TOL_M_S, "m/s"),
        Check("joined: worst attitude error", f.worst_attitude_deg, s.gates.attitude_deg, "deg"),
        Check("joined: turning at the end", rate, END_RATE_TOL_DEG_S, "deg/s"),
        Check("transfer: valves open with an outlet uncovered", uncovered, 0.0, "s"),
        Check("transfer: moved, off the plan", abs(moved - planned), MOVED_TOL * planned, "kg"),
        Check(
            "half step: contact comes sooner or later",
            abs(half.contact_s - f.contact_s),
            HALF_STEP_TIME_TOL_S,
            "s",
        ),
        Check("half step: the pair ends turned", apart, HALF_STEP_ATTITUDE_TOL_DEG, "deg"),
        Check(
            "half step: more or less is moved",
            abs(half.moved_kg() - moved),
            HALF_STEP_MOVED_TOL * planned,
            "kg",
        ),
    ]
    if locked.slip_m > SLIP_TOL_M or locked.slip_deg > SLIP_TOL_DEG:
        record.outcome = "locks_slipped"
    elif f.worst_attitude_deg > s.gates.attitude_deg:
        record.outcome = "lost_attitude"
    elif uncovered > 0:
        record.outcome = "drew_gas"
    elif abs(moved - planned) > MOVED_TOL * planned:
        record.outcome = "fell_short"
    else:
        record.outcome, record.achieved = "refuelled", True


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, PLAN, TRUTH, grid, plt

    log = {k: np.array(v) for k, v in record.telemetry.items()}
    s = record.scenario
    assert isinstance(s, Scenario)
    contact = record.results.get("contact_time_s", float(log["time_s"][-1]))
    t = log["time_s"] - contact
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{s.name} | {record.outcome}")
    axes[0, 0].plot(t, log["range_m"], color=TRUTH)
    axes[0, 0].set(title="Between docking planes", ylabel="m", xlabel="s from contact")
    axes[0, 1].plot(t, log["attitude_error_deg"], color=TRUTH)
    axes[0, 1].axhline(s.gates.attitude_deg, ls="--", color=LIMIT)
    axes[0, 1].set(title="Attitude error", ylabel="deg")
    axes[0, 2].plot(t, log["propellant_used_kg"].sum(axis=1) / 1e3, color=TRUTH)
    axes[0, 2].set(title="Propellant burnt by both", ylabel="t")
    for name, colour in zip(SHIPS, (TRUTH, PLAN), strict=True):
        kg, middle = log[f"{name}_propellant_kg"], log[f"{name}_liquid_m"]
        axes[1, 0].plot(t, kg.sum(axis=1) / 1e3, color=colour, label=name)
        for i, tank in enumerate(s.ship.tanks):
            bottom = middle[:, i] - kg[:, i] / tank.kg_per_m / 2 - tank.bottom_m
            axes[1, 1].plot(t, bottom, color=colour, ls=("-", "--")[i], label=f"{name}, {KINDS[i]}")
    axes[1, 0].set(title="Propellant aboard", ylabel="t")
    axes[1, 1].set(title="Liquid above the bottom of its tank", ylabel="m")
    axes[1, 2].plot(t, np.linalg.norm(log["joint_force_n"], axis=1) / 1e3, color=TRUTH)
    axes[1, 2].set(title="Force between the ships", ylabel="kN")
    for ax in axes[1, :2]:
        ax.legend()
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


ABOUT = About(
    goal="Dock one ship to the side of another like it, lock the two, push so that the liquid "
    "lies over the outlets, and move propellant from tank to tank.",
    equations=(
        Equation(
            "dynamics",
            "Each craft",
            r"\ddot r = -\frac{\mu\, r}{\lVert r \rVert^3} + \frac{F_u + F_{\text{contact}}}{m}",
            (r"\mu",),
        ),
        Equation(
            "dynamics",
            "Probes",
            r"F_s = -k\,s - c\,\dot s",
            (
                r"k",
                r"c",
            ),
        ),
        Equation(
            "dynamics", "Tanks", r"\dot m_{\text{giver}} = -\dot m_{\text{taker}} = -w", (r"w",)
        ),
        Equation("dynamics", "Oxygen to methane", r"m_{O_2} / m_{CH_4} = \varrho", (r"\varrho",)),
        Equation(
            "control", "Position", r"a = \omega_c^2\, e + 2\,\omega_c\, \dot e", (r"\omega_c",)
        ),
        Equation(
            "control",
            "Attitude",
            r"\dot\omega = \omega_a^2\, \theta + 2\,\omega_a\, \dot\theta",
            (r"\omega_a",),
        ),
        Equation("control", "Settling push", "a_z = a_s", ("a_s",)),
        Equation("control", "Valves open after", r"t_{\text{open}} = t_s", ("t_s",)),
        Equation(
            "limits", "Each thruster", r"T_i \in \{0,\, T_{\text{jet}}\}", (r"T_{\text{jet}}",)
        ),
        Equation(
            "limits", "Each pulse", r"t_{\text{on}} \in \{0,\, \tau,\, 2\tau,\, \dots\}", (r"\tau",)
        ),
        Equation(
            "limits", "Probe stroke", r"\lvert s \rvert \le s_{\text{max}}", (r"s_{\text{max}}",)
        ),
        Equation("start", "Orbit", r"\lVert r(0) \rVert = a_0", (r"a_0",)),
        Equation("start", "Propellant to give from", r"m_c(0) = m_{c,0}", (r"m_{c,0}",)),
        Equation("start", "Propellant to add to", r"m_t(0) = m_{t,0}", (r"m_{t,0}",)),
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
        Equation(
            "succeeds", "Load on probes and locks", r"F \le F_{\text{max}}", (r"F_{\text{max}}",)
        ),
        Equation("succeeds", "Propellant moved", r"\int w\, dt = \Delta m", (r"\Delta m",)),
        Equation("succeeds", "Outlets covered while open", r"h_{\text{outlet}} > 0"),
    ),
    symbols=(
        Symbol(r"\mu", "The planet's pull", "scenario.orbit.mu_m3_s2"),
        Symbol(r"a_0", "Radius of the orbit", "scenario.orbit.radius_m"),
        Symbol(r"m_{c,0}", "Tanker's propellant", "scenario.chaser.propellant_kg"),
        Symbol(r"m_{t,0}", "Target's propellant", "scenario.target.propellant_kg"),
        Symbol(r"\varrho", "Mixture ratio", "scenario.ship.mixture_ratio"),
        Symbol(r"T_{\text{jet}}", "Each thruster", "scenario.ship.thrusters.thrust_n"),
        Symbol(r"\tau", "Shortest pulse", "scenario.ship.thrusters.tick_ms"),
        Symbol(r"\omega_c", "Position bandwidth", "scenario.flight.bandwidth_rad_s"),
        Symbol(r"\omega_a", "Attitude bandwidth", "scenario.flight.attitude_bandwidth_rad_s"),
        Symbol(r"k", "Probe frame stiffness", "scenario.mechanism.stiffness_n_m"),
        Symbol(r"c", "Probe frame damping", "scenario.mechanism.damping_n_s_m"),
        Symbol(r"s_{\text{max}}", "Probe travel", "scenario.mechanism.travel_m"),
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
        Symbol(
            r"F_{\text{max}}", "Most load on probes and locks", "scenario.mechanism.peak_load_n"
        ),
        Symbol(r"a_s", "Settling push", "scenario.stack.settling_m_s2"),
        Symbol(r"t_s", "Settling time", "scenario.stack.settle_s"),
        Symbol(r"w", "Flow", "scenario.stack.flow_kg_s"),
        Symbol(r"\Delta m", "Propellant to move", "scenario.stack.moved_kg"),
    ),
    evidence=(
        "No flight has done this, so nothing is compared with one",
        "Mass and momentum, with the thrusters, the tide and the liquid in the pipes added up"
        " apart from the simulator",
        "The same orders flown at half the time step",
    ),
    craft=("ship", "mechanism"),
)

PROBLEM = Problem("orbital_refuelling", Scenario, execute, plot, ABOUT)
