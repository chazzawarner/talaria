"""Docking: one free craft closes on another, touches it, and is held.

The chaser flies down the target's docking axis. Contact cuts its thrusters. If the two meet inside
the capture limits, the capture ring latches to the target and a spring and damper behind it take
up the closing speed. If not, they part again.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial.transform import Rotation
from talaria_basilisk import BASILISK_COMMIT, Scene, Totals
from talaria_contracts import NS_PER_S, TARGET_START_INERTIAL, RigidNavigation, RigidTruth

from ..config import Finite, NonNegative, Positive, Vec3
from ..control import ideal_rigid_navigation
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..turning import cross, matrix, turned_from
from ..verification import Check

Vector = NDArray[np.float64]

CONTACT_TIME_S = 0.02  # the surfaces' own give; the step must be at most half of it
PLATE_M = 0.05  # half the thickness of the ring and of the plate it meets

# What the checks allow. Momentum is judged against what the impact exchanges.
MOMENTUM_TOL = 1e-6
ENERGY_TOL = 1e-3
SLIP_TOL_M = 5e-3
SLIP_TOL_DEG = 0.1
REST_SPEED_TOL_M_S = 1e-4
RIGID_RATE_TOL = 1e-3
HALF_STEP_TOL_M = 5e-3


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Visual(_Model):
    """The body as drawn: a cylinder along x, about the centre of mass. The dynamics ignore it."""

    body_radius_m: Positive
    body_length_m: Positive


class Craft(_Model):
    """Its long axis is x, and its docking port is on that axis."""

    mass_kg: Positive
    inertia_kg_m2: tuple[Positive, Positive, Positive]  # about the centre of mass
    port_m: Positive  # from the centre of mass to the docking plane
    visual: Visual

    @model_validator(mode="after")
    def _port_is_outside(self) -> Self:
        if self.visual.body_length_m / 2 > self.port_m:
            raise ValueError("the body is drawn reaching past its docking port")
        return self


class Chaser(Craft):
    max_force_n: Positive  # along each body axis
    max_torque_n_m: Positive  # about each


class Mechanism(_Model):
    """The capture ring, on the chaser. It slides along the docking axis."""

    ring_radius_m: Positive = 0.6
    ring_mass_kg: Positive = 50.0
    stiffness_n_m: Positive
    damping_n_s_m: NonNegative
    travel_m: Positive  # how far the ring can be pushed back


class Limits(_Model):
    """Capture happens inside these. Defaults: IDSS Interface Definition Document, revision F,
    table 3.3.1.1-2."""

    # least and most speed along the docking axis
    closing_m_s: tuple[NonNegative, Positive] = (0.05, 0.10)
    lateral_m_s: Positive = 0.04  # across it
    pitch_yaw_rate_deg_s: Positive = 0.20
    roll_rate_deg_s: Positive = 0.20
    lateral_m: Positive = 0.10  # most the ports may be off centre
    pitch_yaw_deg: Positive = 4.0
    roll_deg: Positive = 4.0


class Start(_Model):
    range_m: Positive  # between the docking planes, ring extended
    lateral_m: tuple[Finite, Finite] = (0.0, 0.0)  # how far off the docking axis, along y and z
    chaser_tilt_deg: Vec3 = (0.0, 0.0, 0.0)  # rotation vector
    target_rate_deg_s: Vec3 = (0.0, 0.0, 0.0)


class Corridor(_Model):
    """A cone that opens from the target's port, about its docking axis. The chaser closes in only
    while the middle of its ring is inside, and holds its distance otherwise."""

    radius_m: Positive = 0.05  # at the port
    slope: NonNegative = 0.1  # metres wider for each metre away
    lean_deg: Positive = 3.0  # most it may be turned from the target and still close in


class Flight(_Model):
    period_ms: Annotated[int, Field(gt=0)] = 100  # time between commands
    contact_speed_m_s: Positive  # to touch at
    far_speed_m_s: Positive = 0.3  # most, further away
    bandwidth_rad_s: Positive = 0.3
    # What a real sensor would get wrong: where the port is, and which way it faces.
    aim_error_m: tuple[Finite, Finite] = (0.0, 0.0)
    aim_error_deg: Vec3 = (0.0, 0.0, 0.0)
    corridor: Corridor = Corridor()


class Truth(_Model):
    step_us: Annotated[int, Field(gt=0, le=10_000)] = 5000  # of the simulation
    settle_s: Positive = 60.0  # flown on after first contact
    give_up_s: Positive = 300.0  # ends the run if they have not touched


class Scenario(ScenarioBase):
    schema_: Literal["talaria.docking/1"] = Field(alias="schema")
    frame: Literal["target_start_inertial"]
    chaser: Chaser
    target: Craft
    mechanism: Mechanism
    capture_limits: Limits = Limits()
    initial: Start
    control: Flight
    truth: Truth = Truth()


def _model(s: Scenario) -> str:
    ring, chaser, target = s.mechanism, s.chaser, s.target

    def numbers(values: Any) -> str:
        return " ".join(repr(float(v)) for v in values)

    face = chaser.port_m + ring.travel_m  # of the ring, extended
    start = [-target.port_m - s.initial.range_m - face, *s.initial.lateral_m]
    turned = Rotation.from_rotvec(s.initial.chaser_tilt_deg, degrees=True)

    # The ring is part of the chaser: take it out of the body's mass, centre and inertia.
    m, r = ring.ring_mass_kg, ring.ring_radius_m
    along = face - PLATE_M
    mass = chaser.mass_kg - m
    offset = -m * along / mass
    across = m * (r**2 / 4 + PLATE_M**2 / 3) + m * along**2 + mass * offset**2
    inertia = np.array(chaser.inertia_kg_m2) - [m * r**2 / 2, across, across]
    if mass <= 0 or inertia.min() <= 0:
        raise ValueError("the capture ring is too heavy for its chaser")

    disc = f'type="cylinder" size="{r!r} {PLATE_M!r}" euler="0 {math.pi / 2!r} 0"'
    return f"""<mujoco><compiler angle="radian"/>
<option tolerance="1e-14" iterations="200"/>
<default><geom solref="{CONTACT_TIME_S!r} 1" friction="0.2 0.005 0.0001"/></default>
<worldbody>
  <body name="target"><freejoint/>
    <inertial pos="0 0 0" mass="{target.mass_kg!r}" diaginertia="{numbers(target.inertia_kg_m2)}"/>
    <geom {disc} pos="{PLATE_M - target.port_m!r} 0 0" mass="0"/>
  </body>
  <body name="chaser" pos="{numbers(start)}" quat="{numbers(turned.as_quat(scalar_first=True))}">
    <freejoint/>
    <inertial pos="{offset!r} 0 0" mass="{mass!r}" diaginertia="{numbers(inertia)}"/>
    <site name="thrusters"/>
    <body name="ring" pos="{along!r} 0 0">
      <joint name="stroke" type="slide" axis="-1 0 0" range="0 {ring.travel_m!r}" limited="true"
        stiffness="{ring.stiffness_n_m!r}" damping="{ring.damping_n_s_m!r}"/>
      <geom {disc} mass="{m!r}"/>
    </body>
  </body>
</worldbody>
<equality><weld name="latch" body1="ring" body2="target" active="false"/></equality></mujoco>"""


def _attitude(state: RigidTruth | RigidNavigation) -> Rotation:
    return Rotation.from_quat(state.quaternion, scalar_first=True)


def _point_velocity(state: RigidTruth | RigidNavigation, arm: Vector) -> Vector:
    """Of the point `arm` (body axes) from the centre of mass, in world axes."""
    turn = _attitude(state)
    swept: Vector = turn.apply(cross(state.omega_rad_s, arm))
    return state.velocity_m_s + swept


@dataclass(frozen=True)
class Relative:
    """The ring's face against the target's docking plane, in the target's axes."""

    range_m: float
    lateral_m: float
    closing_m_s: float
    lateral_m_s: float
    pitch_yaw_deg: float
    roll_deg: float
    pitch_yaw_rate_deg_s: float
    roll_rate_deg_s: float


def relative(chaser: RigidTruth, target: RigidTruth, face_m: float, port_m: float) -> Relative:
    chaser_axes, target_axes = matrix(chaser.quaternion), matrix(target.quaternion)
    to_target = target_axes.T
    ring = chaser.position_m + face_m * chaser_axes[:, 0]
    apart = to_target @ (ring - target.position_m)
    gap = -apart - [port_m, 0.0, 0.0]
    # The target's velocity where the ring is, so that a shared turn is not a relative speed.
    face = np.array([face_m, 0.0, 0.0])
    ring_speed = chaser.velocity_m_s + chaser_axes @ cross(chaser.omega_rad_s, face)
    speed = to_target @ (ring_speed - target.velocity_m_s) - cross(target.omega_rad_s, apart)
    lean = np.degrees(turned_from(target.quaternion, chaser.quaternion))
    rate = np.degrees(to_target @ (chaser_axes @ chaser.omega_rad_s) - target.omega_rad_s)
    return Relative(
        range_m=float(gap[0]),
        lateral_m=math.hypot(gap[1], gap[2]),
        closing_m_s=float(speed[0]),
        lateral_m_s=math.hypot(speed[1], speed[2]),
        pitch_yaw_deg=math.hypot(lean[1], lean[2]),
        roll_deg=abs(float(lean[0])),
        pitch_yaw_rate_deg_s=math.hypot(rate[1], rate[2]),
        roll_rate_deg_s=abs(float(rate[0])),
    )


def capture_checks(at: Relative, limits: Limits) -> list[Check]:
    slowest, fastest = limits.closing_m_s
    middle, half = (slowest + fastest) / 2, (fastest - slowest) / 2
    return [
        Check(
            f"capture: closing speed from {middle:g} m/s", abs(at.closing_m_s - middle), half, "m/s"
        ),
        Check("capture: lateral speed", at.lateral_m_s, limits.lateral_m_s, "m/s"),
        Check(
            "capture: pitch and yaw rate",
            at.pitch_yaw_rate_deg_s,
            limits.pitch_yaw_rate_deg_s,
            "deg/s",
        ),
        Check("capture: roll rate", at.roll_rate_deg_s, limits.roll_rate_deg_s, "deg/s"),
        Check("capture: lateral offset", at.lateral_m, limits.lateral_m, "m"),
        Check("capture: pitch and yaw", at.pitch_yaw_deg, limits.pitch_yaw_deg, "deg"),
        Check("capture: roll", at.roll_deg, limits.roll_deg, "deg"),
    ]


class Approach:
    """Flies down the docking axis, slowing to the contact speed, and only while lined up."""

    SLOWS_FROM_M = 1.0

    def __init__(self, s: Scenario):
        self._config, self._chaser = s.control, s.chaser
        self._face = np.array([s.chaser.port_m + s.mechanism.travel_m, 0.0, 0.0])
        self._port = np.array([-s.target.port_m, *s.control.aim_error_m])
        self._aim = Rotation.from_rotvec(s.control.aim_error_deg, degrees=True)

    def command(self, own: RigidNavigation, target: RigidNavigation) -> tuple[Vector, Vector]:
        """Force and torque in the chaser's axes."""
        config, corridor = self._config, self._config.corridor
        turn, turn_t = _attitude(own), _attitude(target)
        axis = turn_t.apply([1.0, 0.0, 0.0])
        port = target.position_m + turn_t.apply(self._port)
        gap = port - own.position_m - turn.apply(self._face)
        away = float(gap @ axis)
        lateral = gap - away * axis
        lean = (turn.inv() * turn_t * self._aim).as_rotvec()

        lined_up = (
            float(np.linalg.norm(lateral)) < corridor.radius_m + corridor.slope * away
            and np.degrees(np.linalg.norm(lean)) < corridor.lean_deg
        )
        w = config.bandwidth_rad_s
        closing = config.contact_speed_m_s + w / 2 * max(away - self.SLOWS_FROM_M, 0.0)
        wanted = (min(closing, config.far_speed_m_s) if lined_up else 0.0) * axis + w * lateral
        # Match the target's motion where the ring's face is, then add the approach.
        here = turn_t.inv().apply(port - gap - target.position_m)
        moving = _point_velocity(own, self._face) - _point_velocity(target, here)
        force = own.mass_kg * 2 * w * turn.inv().apply(wanted - moving)

        spin = turn.inv().apply(turn_t.apply(target.omega_rad_s))
        inertia = np.array(self._chaser.inertia_kg_m2)
        torque = inertia * (w**2 * lean + 2 * w * (spin - own.omega_rad_s))
        push, twist = self._chaser.max_force_n, self._chaser.max_torque_n_m
        return np.clip(force, -push, push), np.clip(torque, -twist, twist)


def _truth(scene: Scene, body: str, mass_kg: float) -> RigidTruth:
    b = scene.body(body)
    return RigidTruth(
        scene.time_ns,
        np.array(b.position_m),
        np.array(b.velocity_m_s),
        np.array(b.quaternion),
        np.array(b.omega_rad_s),
        mass_kg,
        TARGET_START_INERTIAL,
    )


class _Meeting:
    """One approach at one step length, and what came of it."""

    def __init__(self, s: Scenario, step_ns: int):
        self.scene = Scene(_model(s), gravity_m_s2=(0, 0, 0), step_ns=step_ns, sites=["thrusters"])
        self._s, scene = s, self.scene
        rate = np.radians(s.initial.target_rate_deg_s)
        scene.set_velocity("target", (0, 0, 0), rate.tolist())
        flight = Approach(s)
        self.log: dict[str, list[Any]] = {}
        self._grips: list[tuple[Any, Any, Any]] = []
        self.meeting: Relative | None = None
        self.captured = False
        self.at_contact: Totals | None = None
        self.linear_drift = self.angular_drift = self.energy_gain_j = 0.0
        self.slip_m = self.slip_deg = self.peak_stroke_m = 0.0
        self.contact_s = self.arrival_j = 0.0
        self.apart_m = 0.0
        lowest = math.inf

        end_ns = round(s.truth.give_up_s * NS_PER_S)
        period_ns = s.control.period_ms * 1_000_000
        self.look()
        while scene.time_ns < end_ns:
            force = torque = np.zeros(3)
            if self.meeting is None:
                own, other = map(ideal_rigid_navigation, (self.chaser, self.target))
                force, torque = flight.command(own, other)
            self._note(force, torque)
            until = min(scene.time_ns + period_ns, end_ns)
            while scene.time_ns < until:
                before = self.chaser, self.target, self.stroke_m, self.totals
                scene.push("thrusters", force.tolist(), torque.tolist())
                scene.advance(min(scene.time_ns + step_ns, until))
                self.look()
                if self.totals.contacts and self.meeting is None:
                    # How they met is how they were a step ago: contact has already slowed them.
                    chaser, target, stroke_m, totals = before
                    self.arrival_j = totals.kinetic_j + totals.potential_j
                    self.meeting = self._relative(chaser, target, stroke_m)
                    self._touch(s, self.meeting)
                    force = torque = np.zeros(3)  # a switch at the ring cuts the thrusters
                    end_ns = min(end_ns, scene.time_ns + round(s.truth.settle_s * NS_PER_S))
                if self.at_contact is not None:
                    self._watch(self.at_contact)
                    energy = self.totals.kinetic_j + self.totals.potential_j
                    lowest = min(lowest, energy)
                    self.energy_gain_j = max(self.energy_gain_j, energy - lowest)
        self._note(np.zeros(3), np.zeros(3))
        if self.captured:
            self.slip_m, self.slip_deg = self._slip()

    def look(self) -> None:
        self.chaser = _truth(self.scene, "chaser", self._s.chaser.mass_kg)
        self.target = _truth(self.scene, "target", self._s.target.mass_kg)
        self.stroke_m = self.scene.joint("stroke")
        self.totals = self.scene.totals()

    def relative(self) -> Relative:
        return self._relative(self.chaser, self.target, self.stroke_m)

    def _relative(self, chaser: RigidTruth, target: RigidTruth, stroke_m: float) -> Relative:
        reach = self._s.chaser.port_m + self._s.mechanism.travel_m - stroke_m
        return relative(chaser, target, reach, self._s.target.port_m)

    def _grip(self) -> None:
        """Note where the ring is and how it is turned, for `_slip`."""
        ring, target = self.scene.body("ring"), self.target
        away = np.array(ring.position_m) - target.position_m
        self._grips.append((away, ring.quaternion, target.quaternion))

    def _slip(self) -> tuple[float, float]:
        """The furthest the ring moved and turned, in the target's axes, from where it latched. All
        steps at once, as a rotation at a time is slow."""
        away, ring, target = (np.array(v) for v in zip(*self._grips, strict=True))
        turn = Rotation.from_quat(target, scalar_first=True).inv()
        at, attitude = turn.apply(away), turn * Rotation.from_quat(ring, scalar_first=True)
        slip_m = np.linalg.norm(at - at[0], axis=1).max()
        return float(slip_m), math.degrees((attitude * attitude[0].inv()).magnitude().max())

    def _touch(self, s: Scenario, meeting: Relative) -> None:
        self.contact_s = self.scene.time_ns / NS_PER_S
        self.at_contact = self.totals
        self.apart_m = float(np.linalg.norm(self.chaser.position_m - self.target.position_m))
        self._grip()
        if all(c.passed for c in capture_checks(meeting, s.capture_limits)):
            self.scene.latch("latch", True)
            self.captured = True

    def _watch(self, start: Totals) -> None:
        def drift(now: list[float], then: list[float]) -> float:
            return float(np.linalg.norm(np.array(now) - then))

        t = self.totals
        self.linear_drift = max(self.linear_drift, drift(t.momentum_n_s, start.momentum_n_s))
        turned = drift(t.angular_momentum_n_m_s, start.angular_momentum_n_m_s)
        self.angular_drift = max(self.angular_drift, turned)
        self.peak_stroke_m = max(self.peak_stroke_m, self.stroke_m)
        if self.captured:
            self._grip()

    def _note(self, force: Vector, torque: Vector) -> None:
        now, t = self.relative(), self.totals
        row: dict[str, Any] = dict(
            time_s=self.scene.time_ns / NS_PER_S,
            chaser_position_m=self.chaser.position_m.tolist(),
            chaser_velocity_m_s=self.chaser.velocity_m_s.tolist(),
            chaser_quaternion=self.chaser.quaternion.tolist(),
            chaser_omega_rad_s=self.chaser.omega_rad_s.tolist(),
            target_position_m=self.target.position_m.tolist(),
            target_velocity_m_s=self.target.velocity_m_s.tolist(),
            target_quaternion=self.target.quaternion.tolist(),
            target_omega_rad_s=self.target.omega_rad_s.tolist(),
            range_m=now.range_m,
            lateral_m=now.lateral_m,
            closing_m_s=now.closing_m_s,
            stroke_m=self.stroke_m,
            latched=self.captured,
            force_n=force.tolist(),
            torque_n_m=torque.tolist(),
            # What passes from the target to the ring. The latch grips two crooked faces that still
            # press on each other, so contact alone would count a force the latch cancels.
            contact_force_n=(np.array(t.contact_force_n) + t.latch_force_n).tolist(),
            momentum_n_s=list(t.momentum_n_s),
            angular_momentum_n_m_s=list(t.angular_momentum_n_m_s),
            energy_j=t.kinetic_j + t.potential_j,
        )
        for key, value in row.items():
            self.log.setdefault(key, []).append(value)


def joined_motion(m: _Meeting, s: Scenario) -> tuple[Vector, float]:
    """The turn rate (world axes) and energy of the two moving as one, from their momenta alone.

    This uses nothing about how they came together, only that nothing outside pushed them.
    """
    assert m.at_contact is not None
    momentum = np.array(m.at_contact.momentum_n_s)
    mass, centre = m.totals.mass_kg, np.array(m.totals.centre_of_mass_m)
    about_centre = m.at_contact.angular_momentum_n_m_s - np.cross(centre, momentum)
    inertia = np.zeros((3, 3))
    for body, craft in ((m.chaser, s.chaser), (m.target, s.target)):
        turn, arm = _attitude(body).as_matrix(), body.position_m - centre
        inertia += turn @ np.diag(craft.inertia_kg_m2) @ turn.T
        inertia += craft.mass_kg * (arm @ arm * np.eye(3) - np.outer(arm, arm))
    rate = np.linalg.solve(inertia, about_centre)
    return rate, float(momentum @ momentum / mass + rate @ about_centre) / 2


def execute(s: Scenario) -> Record:
    step_ns = s.truth.step_us * 1000
    if step_ns * 2 > CONTACT_TIME_S * NS_PER_S:
        raise ValueError("step_us is too long for the contact model")
    m = _Meeting(s, step_ns)
    record = Record(
        "docking",
        s,
        "never_met",
        False,
        [],
        backend=dict(
            backend="basilisk",
            commit=BASILISK_COMMIT,
            integrator="Basilisk svIntegratorRK4 over MuJoCo 3.17.0",
            step_ns=step_ns,
            equations=[
                "two rigid bodies and a sliding ring, joined and pushed as MuJoCo computes",
                "ring force = -k stroke - c stroke'",
            ],
            assumptions=[
                "no gravity: the approach is short against an orbit",
                "constant mass; thrusters push and turn exactly as told, up to their limits",
                "the ring slides along the docking axis only, and does not tilt to align",
                "the latch closes the instant a contact inside the limits begins, as they lie",
                "ring and target meet as flat discs; no guide petals",
            ],
        ),
        telemetry=m.log,
    )
    if m.meeting is None or m.at_contact is None:
        return record
    record.results = dict(
        contact_time_s=m.contact_s,
        **{f"contact_{k}": v for k, v in vars(m.meeting).items() if k != "range_m"},
        peak_stroke_m=m.peak_stroke_m,
    )
    reduced = s.chaser.mass_kg * s.target.mass_kg / (s.chaser.mass_kg + s.target.mass_kg)
    exchanged = reduced * abs(m.meeting.closing_m_s)
    impact_j = exchanged * abs(m.meeting.closing_m_s) / 2
    record.checks = capture_checks(m.meeting, s.capture_limits) + [
        Check("free: momentum drift", m.linear_drift, MOMENTUM_TOL * exchanged, "N s"),
        Check(
            "free: angular momentum drift",
            m.angular_drift,
            MOMENTUM_TOL * exchanged * m.apart_m,
            "N m s",
        ),
        Check("free: energy gained", m.energy_gain_j, ENERGY_TOL * impact_j, "J"),
    ]
    if not m.captured:
        record.outcome = "not_captured"
        return record

    end, half = m.relative(), _Meeting(s, step_ns // 2)
    rate, energy = joined_motion(m, s)
    turning = _attitude(m.chaser).apply(m.chaser.omega_rad_s)
    left = abs(m.totals.kinetic_j + m.totals.potential_j - energy)
    apart = half.chaser.position_m - half.target.position_m
    moved = float(np.linalg.norm(m.chaser.position_m - m.target.position_m - apart))
    speed = math.hypot(end.closing_m_s, end.lateral_m_s)
    record.results |= dict(
        joined_turn_rate_deg_s=math.degrees(float(np.linalg.norm(turning))),
        energy_absorbed_j=m.arrival_j - energy,
    )
    record.checks += [
        Check("latch: worst slip", m.slip_m, SLIP_TOL_M, "m"),
        Check("latch: worst twist", m.slip_deg, SLIP_TOL_DEG, "deg"),
        Check("ring: peak stroke", m.peak_stroke_m, s.mechanism.travel_m, "m"),
        Check("joined: relative speed", speed, REST_SPEED_TOL_M_S, "m/s"),
        Check(
            "joined: turn rate against momentum",
            float(np.linalg.norm(turning - rate)),
            RIGID_RATE_TOL * exchanged * m.apart_m / max(s.target.inertia_kg_m2),
            "rad/s",
        ),
        Check("joined: energy against momentum", left, ENERGY_TOL * impact_j, "J"),
        Check("half step: the join moves", moved, HALF_STEP_TOL_M, "m"),
    ]
    if m.slip_m > SLIP_TOL_M or m.slip_deg > SLIP_TOL_DEG:
        record.outcome = "latch_slipped"
    elif speed > REST_SPEED_TOL_M_S:
        record.outcome = "still_moving"
    else:
        record.outcome, record.achieved = "docked", True
    return record


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, PLAN, TRUTH, grid, plt

    log = {k: np.array(v) for k, v in record.telemetry.items()}
    s, t = record.scenario, log["time_s"]
    assert isinstance(s, Scenario)
    contact = record.results.get("contact_time_s")
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{s.name} | {record.outcome}")
    axes[0, 0].plot(t, log["range_m"], color=TRUTH)
    axes[0, 0].set(title="Range between docking planes", ylabel="m")
    axes[0, 1].plot(t, log["closing_m_s"], color=TRUTH)
    for limit in s.capture_limits.closing_m_s:
        axes[0, 1].axhline(limit, ls="--", color=LIMIT)
    axes[0, 1].set(title="Closing speed, and capture limits", ylabel="m/s")
    axes[0, 2].plot(t, log["lateral_m"], color=TRUTH)
    axes[0, 2].axhline(s.capture_limits.lateral_m, ls="--", color=LIMIT)
    axes[0, 2].set(title="Lateral offset, and capture limit", ylabel="m")
    axes[1, 0].plot(t, log["stroke_m"], color=TRUTH)
    axes[1, 0].axhline(s.mechanism.travel_m, ls="--", color=LIMIT)
    axes[1, 0].set(title="Ring stroke", ylabel="m")
    for name, style in (("chaser", "-"), ("target", "--")):
        rate = np.degrees(np.linalg.norm(log[f"{name}_omega_rad_s"], axis=1))
        axes[1, 1].plot(t, rate, style, color=TRUTH, label=name)
    axes[1, 1].set(title="Turn rate", ylabel="deg/s")
    axes[1, 1].legend()
    axes[1, 2].plot(t, log["energy_j"], color=TRUTH)
    axes[1, 2].set(title="Energy of motion and spring", ylabel="J")
    if contact is not None:
        for ax in axes.flat:
            ax.axvline(contact, color=PLAN, lw=1, zorder=0)
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


ABOUT = About(
    goal="Fly a free craft down another's docking axis and touch it gently and straight "
    "enough for a ring to latch and hold them together.",
    equations=(
        Equation(
            "dynamics",
            "Chaser",
            r"m\ddot r = F_u + F_{\text{contact}}, \quad \lvert F_{u,i} \rvert \le F_{\text{max}}",
            ("m", r"F_{\text{max}}"),
        ),
        Equation("dynamics", "Target", r"M\ddot R = -F_{\text{contact}}", ("M",)),
        Equation(
            "dynamics",
            "Ring",
            r"F_s = -k\,s - c\,\dot s, \quad 0 \le s \le s_{\text{max}}",
            ("k", "c", r"s_{\text{max}}"),
        ),
        Equation("control", "Closing speed", r"v_x \to v_c", ("v_c",)),
        Equation(
            "control",
            "Closes in while in the corridor",
            r"\lVert r_{yz} \rVert < b + \kappa\, d",
            ("b", r"\kappa"),
        ),
        Equation(
            "control",
            "And while pointing at it",
            r"\lVert \alpha \rVert < \alpha_c",
            (r"\alpha_c",),
        ),
        Equation("start", "Distance", "x(0) = d_0", ("d_0",)),
        Equation("start", "Sideways offset", r"r_{yz}(0) = r_{yz,0}", (r"r_{yz,0}",)),
        Equation("start", "Chaser attitude", r"\alpha(0) = \alpha_0", (r"\alpha_0",)),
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
        Equation(
            "succeeds",
            "Pitch and yaw rate",
            r"\lVert \omega_{yz} \rVert \le \omega_{\text{max}}",
            (r"\omega_{\text{max}}",),
        ),
        Equation(
            "succeeds",
            "Roll rate",
            r"\lvert \omega_x \rvert \le \sigma_{\text{max}}",
            (r"\sigma_{\text{max}}",),
        ),
    ),
    symbols=(
        Symbol("m", "Chaser mass", "scenario.chaser.mass_kg"),
        Symbol("M", "Target mass", "scenario.target.mass_kg"),
        Symbol(r"F_{\text{max}}", "Most force, each axis", "scenario.chaser.max_force_n"),
        Symbol("k", "Ring stiffness", "scenario.mechanism.stiffness_n_m"),
        Symbol("c", "Ring damping", "scenario.mechanism.damping_n_s_m"),
        Symbol(r"s_{\text{max}}", "Ring travel", "scenario.mechanism.travel_m"),
        Symbol("v_c", "Closing speed aimed for", "scenario.control.contact_speed_m_s"),
        Symbol("b", "Corridor radius at the port", "scenario.control.corridor.radius_m"),
        Symbol(r"\kappa", "Corridor slope", "scenario.control.corridor.slope"),
        Symbol(r"\alpha_c", "Most lean to close in", "scenario.control.corridor.lean_deg"),
        Symbol("d_0", "Starting distance", "scenario.initial.range_m"),
        Symbol(r"r_{yz,0}", "Starting sideways offset", "scenario.initial.lateral_m"),
        Symbol(r"\alpha_0", "Starting chaser tilt", "scenario.initial.chaser_tilt_deg"),
        Symbol(r"\Omega_0", "Target turn rate", "scenario.initial.target_rate_deg_s"),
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
            r"\omega_{\text{max}}",
            "Most pitch and yaw rate",
            "scenario.capture_limits.pitch_yaw_rate_deg_s",
        ),
        Symbol(r"\sigma_{\text{max}}", "Most roll rate", "scenario.capture_limits.roll_rate_deg_s"),
    ),
    evidence=(
        "Linear and angular momentum, conserved through contact and latching",
        "Impacts worked out by hand",
        "The same flight at half the time step",
    ),
    craft=("chaser", "target", "mechanism"),
)

PROBLEM = Problem("docking", Scenario, execute, plot, ABOUT)
