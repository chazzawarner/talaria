"""The last metres of a landing: a rigid lander comes down on four sprung legs.

It descends at a steady speed, held upright. When a foot touches, the engine is told to stop, and
the lander settles, or tips over.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial.transform import Rotation
from talaria_basilisk import BASILISK_COMMIT, Scene, Totals
from talaria_contracts import MARS_LOCAL_ENU, NS_PER_S, RigidNavigation, RigidTruth

from ..config import Finite, Gravity, NonNegative, Positive, Vec3
from ..control import ideal_rigid_navigation
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..verification import Check

LEGS = 4
Vector = NDArray[np.float64]

# Contact is a stiff spring to MuJoCo, and it settles over this time. The ground then gives by
# well under a millimetre at rest. The step must be at most half of it.
CONTACT_TIME_S = 0.01
# Leaning this far from square to the ground, no lander gets back onto its feet. Judged on the worst
# lean, because one that rolls down a slope can end the right way up.
TIPPED_LEAN_DEG = 60.0

# What the checks allow.
WEIGHT_TOL = 1e-3  # of the weight
REST_SPEED_TOL_M_S = 1e-3
ENERGY_TOL = 1e-3  # of the kinetic energy at touchdown
HALF_STEP_POSITION_TOL_M = 5e-3
HALF_STEP_STROKE_TOL = 1e-2  # of the peak


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Legs(_Model):
    """Four vertical struts, each a spring and damper, with a ball for a foot."""

    footprint_radius_m: Positive  # from the lander's axis to each foot
    stiffness_n_m: Positive
    damping_n_s_m: NonNegative
    travel_m: Positive  # how far a leg can shorten
    foot_mass_kg: Positive = 10.0
    foot_radius_m: Positive = 0.15


class Lander(_Model):
    mass_kg: Positive  # all of it, feet included; propellant burnt in these seconds is ignored
    inertia_kg_m2: tuple[Positive, Positive, Positive]  # body axes, about the centre of mass
    centre_of_mass_height_m: Positive  # above the soles, legs unloaded
    body_radius_m: Positive
    body_height_m: Positive
    legs: Legs
    max_thrust_n: Positive
    engine_lag_s: Positive  # first-order
    max_torque_n_m: NonNegative  # about each axis, to hold attitude

    @model_validator(mode="after")
    def _fits(self) -> Self:
        if self.mass_kg <= LEGS * self.legs.foot_mass_kg:
            raise ValueError("the feet weigh more than the lander")
        if self.centre_of_mass_height_m - self.body_height_m / 2 <= self.legs.travel_m:
            raise ValueError("the body would meet the ground before the legs are fully compressed")
        return self


class Ground(_Model):
    slope_deg: Annotated[float, Field(ge=0, lt=60)] = 0.0  # falls away towards +x
    friction: Positive = 0.8


class Start(_Model):
    clearance_m: NonNegative  # from the ground to the sole of a foot above the origin
    velocity_m_s: Vec3
    tilt_deg: Finite = 0.0  # about y, so positive leans towards +x
    heading_deg: Finite = 45.0  # turns the feet; at 45 two legs share the downhill side


class Flight(_Model):
    period_ms: Annotated[int, Field(gt=0)] = 10  # time between commands
    descent_speed_m_s: Positive  # held until contact
    speed_gain_per_s: Positive = 2.0  # how hard it corrects its speed
    attitude_bandwidth_rad_s: Positive = 2.0


class Truth(_Model):
    gravity_m_s2: Gravity
    step_us: Annotated[int, Field(gt=0, le=5000)] = 1000  # of the simulation
    settle_s: Positive = 10.0  # flown on after first contact
    give_up_s: Positive = 60.0  # ends the run if nothing has touched


class Gates(_Model):
    rest_tilt_deg: Positive = 10.0  # most lean at rest, from the slope, that still passes


class Scenario(ScenarioBase):
    schema_: Literal["talaria.touchdown/1"] = Field(alias="schema")
    frame: Literal["mars_local_enu"]
    lander: Lander
    ground: Ground = Ground()
    initial: Start
    control: Flight
    truth: Truth
    gates: Gates = Gates()


def tipping_slope_deg(lander: Lander, heading_deg: float = 45.0) -> float:
    """The slope on which a lander with rigid legs, facing this way, is about to tip downhill."""
    angles = np.radians(heading_deg + 90 * np.arange(LEGS))
    feet = lander.legs.footprint_radius_m * np.cos(angles)
    return math.degrees(math.atan2(float(feet.max()), lander.centre_of_mass_height_m))


def resting_stroke_m(lander: Lander, gravity_m_s2: float) -> float:
    """How far each leg gives on level ground. The feet's own weight is on the ground already."""
    legs = lander.legs
    carried = lander.mass_kg - LEGS * legs.foot_mass_kg
    return carried * gravity_m_s2 / (LEGS * legs.stiffness_n_m)


def _model(s: Scenario) -> str:
    body, legs = s.lander, s.lander.legs
    tilt, slope = math.radians(s.initial.tilt_deg), math.radians(s.ground.slope_deg)
    attitude = Rotation.from_euler("y", tilt) * Rotation.from_euler(
        "z", s.initial.heading_deg, degrees=True
    )
    h, r = body.centre_of_mass_height_m, legs.footprint_radius_m
    feet = np.array(
        [
            [r * math.cos(k * math.pi / 2), r * math.sin(k * math.pi / 2), legs.foot_radius_m - h]
            for k in range(LEGS)
        ]
    )
    # Raise it until the lowest sole clears the ground by what was asked.
    normal = np.array([math.sin(slope), 0.0, math.cos(slope)])
    lowest = float((attitude.apply(feet) @ normal).min()) - legs.foot_radius_m
    height = s.initial.clearance_m / math.cos(slope) - lowest / math.cos(slope)

    def numbers(values: Any) -> str:
        return " ".join(repr(float(v)) for v in values)

    # The feet are part of the whole: take them out of the body's mass, centre and inertia.
    mass = body.mass_kg - LEGS * legs.foot_mass_kg
    offset = float(-LEGS * legs.foot_mass_kg * feet[0, 2] / mass)
    ball = 0.4 * legs.foot_mass_kg * legs.foot_radius_m**2
    inertia = np.array(body.inertia_kg_m2)
    for foot in feet:
        inertia -= ball + legs.foot_mass_kg * (foot @ foot - foot**2)
    inertia[:2] -= mass * offset**2
    if inertia.min() <= 0:
        raise ValueError("the lander's inertia is less than its feet alone would have")

    struts = "".join(
        f"""
    <body name="foot_{k}" pos="{numbers(foot)}">
      <joint name="strut_{k}" type="slide" axis="0 0 1" range="0 {legs.travel_m!r}" limited="true"
        stiffness="{legs.stiffness_n_m!r}" damping="{legs.damping_n_s_m!r}"/>
      <geom type="sphere" size="{legs.foot_radius_m!r}" mass="{legs.foot_mass_kg!r}"/>
    </body>"""
        for k, foot in enumerate(feet)
    )
    return f"""<mujoco><compiler angle="radian" inertiafromgeom="auto"/>
<default><geom contype="1" conaffinity="0" friction="{s.ground.friction!r} 0.005 0.0001"
  solref="{CONTACT_TIME_S!r} 1"/></default>
<option cone="elliptic" impratio="10" tolerance="1e-14" iterations="200"/>
<worldbody>
  <geom name="ground" type="plane" size="0 0 1" euler="0 {slope!r} 0" contype="0" conaffinity="1"/>
  <body name="lander" pos="0 0 {height!r}" quat="{numbers(attitude.as_quat(scalar_first=True))}">
    <freejoint/>
    <inertial pos="0 0 {offset!r}" mass="{mass!r}" diaginertia="{numbers(inertia)}"/>
    <site name="centre"/>
    <geom type="cylinder" size="{body.body_radius_m!r} {body.body_height_m / 2!r}" mass="0"/>
    {struts}
  </body>
</worldbody></mujoco>"""


class SteadyDescent:
    """Holds a descent speed and stays upright, until a foot touches. Then everything stops."""

    def __init__(self, lander: Lander, config: Flight, gravity_m_s2: float):
        self._lander, self._config, self._gravity = lander, config, gravity_m_s2
        self._inertia = np.array(lander.inertia_kg_m2)
        self._down = False

    def command(self, nav: RigidNavigation, foot_touching: bool) -> tuple[float, Vector]:
        """Thrust along the body's axis, and torque in body axes."""
        self._down |= foot_touching
        if self._down:
            return 0.0, np.zeros(3)
        config, limit = self._config, self._lander.max_torque_n_m
        slow = -config.descent_speed_m_s - float(nav.velocity_m_s[2])
        thrust = nav.mass_kg * (self._gravity + config.speed_gain_per_s * slow)
        up = Rotation.from_quat(nav.quaternion, scalar_first=True).inv().apply([0.0, 0.0, 1.0])
        lean = np.cross([0.0, 0.0, 1.0], up)  # turning by this brings the body's axis upright
        w = config.attitude_bandwidth_rad_s
        torque = self._inertia * (w**2 * lean - 2 * w * nav.omega_rad_s)
        return float(np.clip(thrust, 0, self._lander.max_thrust_n)), np.clip(torque, -limit, limit)


def _truth(scene: Scene, mass_kg: float) -> RigidTruth:
    b = scene.body("lander")
    return RigidTruth(
        scene.time_ns,
        np.array(b.position_m),
        np.array(b.velocity_m_s),
        np.array(b.quaternion),
        np.array(b.omega_rad_s),
        mass_kg,
        MARS_LOCAL_ENU,
    )


def _lean_deg(truth: RigidTruth, away_from: Vector) -> float:
    axis = Rotation.from_quat(truth.quaternion, scalar_first=True).apply([0.0, 0.0, 1.0])
    return math.degrees(math.acos(float(np.clip(axis @ away_from, -1, 1))))


def _axis(truth: RigidTruth) -> Vector:
    """The body's own z axis in world axes. Written out, as it is needed at every step."""
    w, x, y, z = truth.quaternion.tolist()
    return np.array([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)])


def _work_j(before: RigidTruth, after: RigidTruth, thrust_n: float, torque_n_m: Vector) -> float:
    """What a steady push did over one step, taking the axis midway through it."""
    axis = (_axis(before) + _axis(after)) / 2
    moved = after.position_m - before.position_m
    seconds = (after.time_ns - before.time_ns) / NS_PER_S
    turn = (before.omega_rad_s + after.omega_rad_s) / 2 * seconds
    return float(thrust_n * axis @ moved + torque_n_m @ turn)


class _Fall:
    """One descent at one step length, and what it left behind."""

    def __init__(self, s: Scenario, step_ns: int):
        gravity = -s.truth.gravity_m_s2[2]
        scene = Scene(
            _model(s), gravity_m_s2=s.truth.gravity_m_s2, step_ns=step_ns, sites=["centre"]
        )
        scene.set_velocity("lander", s.initial.velocity_m_s, (0.0, 0.0, 0.0))
        flight = SteadyDescent(s.lander, s.control, gravity)
        self.log: dict[str, list[Any]] = {}
        self.contact_s: float | None = None
        self.contact_velocity_m_s = np.zeros(3)
        self.contact_energy_j = 0.0
        self.peak_stroke_m = self.peak_force_n = self.energy_gain_j = self.peak_lean_deg = 0.0
        slope = math.radians(s.ground.slope_deg)
        self._normal = np.array([math.sin(slope), 0.0, math.cos(slope)])

        end_ns = round(s.truth.give_up_s * NS_PER_S)
        period_ns = s.control.period_ms * 1_000_000
        keep = 1 - math.exp(-step_ns / NS_PER_S / s.lander.engine_lag_s)
        thrust, work, lowest = 0.0, 0.0, math.inf
        self.totals = scene.totals()
        while scene.time_ns < end_ns:
            truth = _truth(scene, s.lander.mass_kg)
            wanted, torque = flight.command(
                ideal_rigid_navigation(truth), self.contact_s is not None
            )
            self._note(truth, scene, thrust, torque)
            until = min(scene.time_ns + period_ns, end_ns)
            while scene.time_ns < until:
                thrust += keep * (wanted - thrust)
                if wanted == 0 and thrust < 1e-6 * s.lander.max_thrust_n:
                    thrust = 0.0
                scene.push("centre", (0.0, 0.0, thrust), torque.tolist())
                scene.advance(min(scene.time_ns + step_ns, until))
                after = _truth(scene, s.lander.mass_kg)
                work += _work_j(truth, after, thrust, torque)
                truth = after
                self.totals = t = scene.totals()
                if t.contacts and self.contact_s is None:
                    self.contact_s = scene.time_ns / NS_PER_S
                    self.contact_velocity_m_s = after.velocity_m_s
                    self.contact_energy_j = t.kinetic_j
                    end_ns = min(end_ns, scene.time_ns + round(s.truth.settle_s * NS_PER_S))
                self.peak_force_n = max(self.peak_force_n, t.normal_force_n)
                stroke = max(scene.joint(f"strut_{k}") for k in range(LEGS))
                self.peak_stroke_m = max(self.peak_stroke_m, stroke)
                # Beyond what the engine did, only the ground can add energy, and it must not.
                if self.contact_s is not None:
                    energy = t.kinetic_j + t.potential_j - work
                    lowest = min(lowest, energy)
                    self.energy_gain_j = max(self.energy_gain_j, energy - lowest)
        self.end = _truth(scene, s.lander.mass_kg)
        self._note(self.end, scene, thrust, np.zeros(3))

    def _note(self, truth: RigidTruth, scene: Scene, thrust: float, torque: Vector) -> None:
        t: Totals = self.totals
        self.peak_lean_deg = max(self.peak_lean_deg, _lean_deg(truth, self._normal))
        row: dict[str, Any] = dict(
            time_s=truth.time_ns / NS_PER_S,
            position_m=truth.position_m.tolist(),
            velocity_m_s=truth.velocity_m_s.tolist(),
            quaternion=truth.quaternion.tolist(),
            omega_rad_s=truth.omega_rad_s.tolist(),
            stroke_m=[scene.joint(f"strut_{k}") for k in range(LEGS)],
            thrust_n=thrust,
            torque_n_m=torque.tolist(),
            contact_force_n=list(t.contact_force_n),
            energy_j=t.kinetic_j + t.potential_j,
        )
        for key, value in row.items():
            self.log.setdefault(key, []).append(value)

    @property
    def tilt_deg(self) -> float:
        return _lean_deg(self.end, np.array([0.0, 0.0, 1.0]))


def execute(s: Scenario) -> Record:
    step_ns = s.truth.step_us * 1000
    if step_ns * 2 > CONTACT_TIME_S * NS_PER_S:
        raise ValueError("step_us is too long for the contact model")
    lander, gravity = s.lander, -s.truth.gravity_m_s2[2]
    weight = lander.mass_kg * gravity
    fall = _Fall(s, step_ns)
    limit_deg = tipping_slope_deg(lander, s.initial.heading_deg)
    record = Record(
        "touchdown",
        s,
        "never_touched",
        False,
        [],
        backend=dict(
            backend="basilisk",
            commit=BASILISK_COMMIT,
            integrator="Basilisk svIntegratorRK4 over MuJoCo 3.17.0",
            step_ns=step_ns,
            gravity_m_s2=list(s.truth.gravity_m_s2),
            equations=[
                "rigid body and four sliding feet, joined and pushed as MuJoCo computes",
                "strut force = -k stroke - c stroke'",
                "thrust' = (commanded - thrust) / lag",
            ],
            assumptions=[
                "constant mass; propellant does not slosh",
                "the struts are vertical, linear, and do not bend",
                f"ground is a smooth plane; contact settles over {CONTACT_TIME_S} s",
                "thrust acts along the body's axis through its centre; torque comes from nowhere",
                "no atmosphere, and no plume on the ground",
            ],
        ),
        telemetry=fall.log,
    )
    if fall.contact_s is None:
        return record

    half = _Fall(s, step_ns // 2)
    moved = float(np.linalg.norm(fall.end.position_m - half.end.position_m))
    down, stopped = fall.contact_velocity_m_s, float(np.linalg.norm(fall.end.velocity_m_s))
    push = np.array(fall.totals.contact_force_n)
    record.results = dict(
        contact_time_s=fall.contact_s,
        contact_sink_rate_m_s=-float(down[2]),
        contact_drift_m_s=float(np.linalg.norm(down[:2])),
        peak_stroke_m=fall.peak_stroke_m,
        peak_ground_force_n=fall.peak_force_n,
        rest_tilt_deg=fall.tilt_deg,
        rest_stroke_expected_on_level_m=resting_stroke_m(lander, gravity),
        peak_lean_from_ground_deg=fall.peak_lean_deg,
        tipping_slope_deg=limit_deg,
    )
    record.checks = [
        Check("rest: speed", stopped, REST_SPEED_TOL_M_S, "m/s"),
        Check(
            "rest: ground force minus weight",
            float(np.linalg.norm(push - [0, 0, weight])),
            WEIGHT_TOL * weight,
            "N",
        ),
        Check("rest: tilt", fall.tilt_deg, s.gates.rest_tilt_deg, "deg"),
        Check("legs: peak stroke", fall.peak_stroke_m, lander.legs.travel_m, "m"),
        Check(
            "contact: energy gained",
            fall.energy_gain_j,
            ENERGY_TOL * fall.contact_energy_j,
            "J",
        ),
        Check("half step: resting place moves", moved, HALF_STEP_POSITION_TOL_M, "m"),
        Check(
            "half step: peak stroke changes",
            abs(fall.peak_stroke_m - half.peak_stroke_m),
            HALF_STEP_STROKE_TOL * fall.peak_stroke_m,
            "m",
        ),
    ]
    if fall.peak_lean_deg > TIPPED_LEAN_DEG:
        record.outcome = "tipped_over"
    elif stopped > REST_SPEED_TOL_M_S:
        record.outcome = "still_moving"
    elif fall.peak_stroke_m > lander.legs.travel_m:
        record.outcome = "legs_bottomed_out"
    else:
        record.outcome, record.achieved = "landed", True
    return record


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, TRUTH, grid, plt

    log = {k: np.array(v) for k, v in record.telemetry.items()}
    s, t = record.scenario, log["time_s"]
    assert isinstance(s, Scenario)
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{s.name} | {record.outcome}")
    slope = math.radians(s.ground.slope_deg)
    height = log["position_m"][:, 2] + log["position_m"][:, 0] * math.tan(slope)
    up = Rotation.from_quat(log["quaternion"], scalar_first=True).apply([0.0, 0.0, 1.0])
    weight = -s.lander.mass_kg * s.truth.gravity_m_s2[2]

    axes[0, 0].plot(t, height, color=TRUTH)
    axes[0, 0].set(title="Centre of mass above ground", ylabel="m")
    for i, (name, style) in enumerate(zip(("east", "north", "up"), ("-", "--", ":"), strict=True)):
        axes[0, 1].plot(t, log["velocity_m_s"][:, i], style, color=TRUTH, label=name)
    axes[0, 1].set(title="Velocity", ylabel="m/s")
    axes[0, 1].legend()
    axes[0, 2].plot(t, np.degrees(np.arccos(np.clip(up[:, 2], -1, 1))), color=TRUTH)
    axes[0, 2].axhline(s.gates.rest_tilt_deg, ls="--", color=LIMIT)
    axes[0, 2].set(title="Tilt from vertical", ylabel="deg")
    axes[1, 0].plot(t, log["stroke_m"], label=[f"leg {k + 1}" for k in range(LEGS)])
    axes[1, 0].axhline(s.lander.legs.travel_m, ls="--", color=LIMIT)
    axes[1, 0].set(title="Leg stroke", ylabel="m")
    axes[1, 0].legend()
    axes[1, 1].plot(t, log["contact_force_n"][:, 2] / weight, color=TRUTH, label="ground")
    axes[1, 1].plot(t, log["thrust_n"] / weight, "--", color=TRUTH, label="engine")
    axes[1, 1].set(title="Upward force", ylabel="weights")
    axes[1, 1].legend()
    axes[1, 2].plot(t, log["energy_j"] / 1e3, color=TRUTH)
    axes[1, 2].set(title="Energy: motion, height and springs", ylabel="kJ")
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


ABOUT = About(
    goal="Bring a rigid lander down the last metres on four sprung legs. The engine stops when a "
    "foot touches. Does it come to rest upright, within the travel of its legs?",
    equations=(
        Equation(
            "dynamics", "Motion", r"m\ddot r = m g + T_{\text{real}} + \sum_i F_i", ("m", "g")
        ),
        Equation(
            "dynamics",
            "Engine",
            r"\dot T_{\text{real}} = \frac{T - T_{\text{real}}}{\tau}, \quad "
            r"0 \le T \le T_{\text{max}}",
            (r"\tau", r"T_{\text{max}}"),
        ),
        Equation("dynamics", "Each leg", r"F = -k\,s - c\,\dot s", ("k", "c")),
        Equation("dynamics", "Ground", r"z = -x \tan\beta", (r"\beta",)),
        Equation("dynamics", "Friction", r"\lVert F_t \rVert \le \mu\, F_n", (r"\mu",)),
        Equation(
            "control",
            "Descent",
            r"T = m\left(\lvert g \rvert + k_v\,(-v_d - v_z)\right)",
            ("m", "g", "k_v", "v_d"),
        ),
        Equation("start", "Clearance", r"h_{\text{sole}}(0) = h_0", ("h_0",)),
        Equation("start", "Velocity", "v(0) = v_0", ("v_0",)),
        Equation("start", "Tilt", r"\alpha(0) = \alpha_0", (r"\alpha_0",)),
        Equation("succeeds", "Leg stroke", r"s \le s_{\text{max}}", (r"s_{\text{max}}",)),
        Equation(
            "succeeds",
            "Tilt at rest",
            r"\alpha_{\text{rest}} \le \alpha_{\text{max}}",
            (r"\alpha_{\text{max}}",),
        ),
    ),
    symbols=(
        Symbol("m", "Mass", "scenario.lander.mass_kg"),
        Symbol("g", "Gravity", "scenario.truth.gravity_m_s2"),
        Symbol(r"\tau", "Engine lag", "scenario.lander.engine_lag_s"),
        Symbol(r"T_{\text{max}}", "Most thrust", "scenario.lander.max_thrust_n"),
        Symbol("k", "Leg stiffness", "scenario.lander.legs.stiffness_n_m"),
        Symbol("c", "Leg damping", "scenario.lander.legs.damping_n_s_m"),
        Symbol(r"s_{\text{max}}", "Leg travel", "scenario.lander.legs.travel_m"),
        Symbol(r"\beta", "Slope of the ground", "scenario.ground.slope_deg"),
        Symbol(r"\mu", "Friction", "scenario.ground.friction"),
        Symbol("k_v", "Speed gain", "scenario.control.speed_gain_per_s"),
        Symbol("v_d", "Descent speed", "scenario.control.descent_speed_m_s"),
        Symbol("h_0", "Starting clearance", "scenario.initial.clearance_m"),
        Symbol("v_0", "Starting velocity", "scenario.initial.velocity_m_s"),
        Symbol(r"\alpha_0", "Starting tilt", "scenario.initial.tilt_deg"),
        Symbol(
            r"\alpha_{\text{max}}",
            "Most tilt at rest, from the slope",
            "scenario.gates.rest_tilt_deg",
        ),
    ),
    evidence=(
        "At rest, the ground pushes back with exactly the lander's weight",
        "The ground never adds energy",
        "The slope and speed at which a rigid lander tips, worked out by hand",
        "The same flight at half the time step",
    ),
    craft=("lander",),
)

PROBLEM = Problem("touchdown", Scenario, execute, plot, ABOUT)
