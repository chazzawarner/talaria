"""Landing with attitude: a rigid lander with one swinging engine, planned in full.

Guidance plans thrust, path and attitude together. The plan is checked by integrating the equations
again, separately. Only then is its thrust flown, open loop, through Basilisk.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.integrate import solve_ivp
from scipy.spatial.transform import Rotation
from talaria_basilisk import BASILISK_COMMIT, RigidCraft
from talaria_contracts import (
    NS_PER_S,
    STANDARD_GRAVITY_M_S2,
    AttitudeConstraints,
    AttitudeDescentProblem,
    AttitudeGuidance,
    AttitudeSolution,
    RigidCapability,
    RigidTrajectory,
    RigidTruth,
)

from .. import plugins
from ..config import Gravity, Positive, Vec3
from ..control import ideal_rigid_navigation
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..verification import LENGTH_TOL_M, MASS_TOL_KG, THRUST_TOL_FRACTION, TILT_TOL_DEG, Check

Array = NDArray[np.float64]
GROUP = "talaria.attitude_guidance"
SAMPLES = 20  # per interval of the plan, for limits between its nodes

# What the plan must meet when integrated again. Flight has the scenario's own gates.
PLAN_POSITION_TOL = 1e-4  # of the starting distance
PLAN_SPEED_TOL = 1e-4  # of the starting speed
PLAN_ANGLE_TOL_DEG = 1e-2
PLAN_RATE_TOL_DEG_S = 1e-2


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Engine(_Model):
    """One engine on a gimbal. It throttles and swings instantly."""

    min_thrust_n: Positive
    max_thrust_n: Positive
    isp_s: Positive
    max_gimbal_deg: Annotated[float, Field(gt=0, lt=90)]  # how far it swings from the body's axis
    below_centre_m: Positive  # from the centre of mass down to where the thrust acts

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.min_thrust_n >= self.max_thrust_n:
            raise ValueError("min_thrust_n must be below max_thrust_n")
        return self


class Visual(_Model):
    """The body as drawn. The dynamics ignore it."""

    body_radius_m: Positive
    body_height_m: Positive


class Lander(_Model):
    dry_mass_kg: Positive
    propellant_kg: Positive
    inertia_kg_m2: tuple[Positive, Positive, Positive]  # body axes; constant
    engine: Engine
    visual: Visual


class Limits(_Model):
    # stay inside a cone above the target, this far from vertical
    glide_slope_half_angle_deg: Annotated[float, Field(gt=0, lt=90)] | None = None
    max_tilt_deg: Annotated[float, Field(gt=0, lt=180)] | None = None  # of the body, from upright
    max_rate_deg_s: Positive | None = None  # fastest it may turn


class Start(_Model):
    position_m: Vec3
    velocity_m_s: Vec3
    attitude_deg: Vec3 | None = None  # rotation vector; left out, guidance chooses it
    rate_deg_s: Vec3 = (0.0, 0.0, 0.0)


class Target(_Model):
    position_m: Vec3 = (0.0, 0.0, 0.0)
    velocity_m_s: Vec3 = (0.0, 0.0, 0.0)


class Guidance(_Model):
    algorithm: str = "scvx"  # the name of an installed algorithm
    config: dict[str, Any] = {}  # options for that algorithm, by name
    gravity_m_s2: Gravity  # what guidance believes, not what the plant does


class Truth(_Model):
    gravity_m_s2: Gravity
    thrust_scale: Positive = 1.0  # what the engine really gives, as a share of what is asked
    step_ms: Annotated[int, Field(gt=0, le=100)] = 1  # of the simulation


class Gates(_Model):
    position_m: Positive = 0.1
    speed_m_s: Positive = 0.1
    tilt_deg: Positive = 0.5
    rate_deg_s: Positive = 0.5


class Scenario(ScenarioBase):
    schema_: Literal["talaria.attitude_landing/1"] = Field(alias="schema")
    frame: Literal["mars_local_enu"]
    lander: Lander
    limits: Limits = Limits()
    initial: Start
    target: Target = Target()
    guidance: Guidance
    truth: Truth
    gates: Gates = Gates()


def make_guidance(name: str, config: dict[str, Any]) -> AttitudeGuidance:
    algorithm: AttitudeGuidance = plugins.load(GROUP, name, config, AttitudeGuidance)
    return algorithm


def initial_truth(s: Scenario) -> RigidTruth:
    turn = Rotation.from_rotvec(s.initial.attitude_deg or (0.0, 0.0, 0.0), degrees=True)
    return RigidTruth(
        0,
        np.array(s.initial.position_m),
        np.array(s.initial.velocity_m_s),
        turn.as_quat(scalar_first=True),
        np.radians(s.initial.rate_deg_s),
        s.lander.dry_mass_kg + s.lander.propellant_kg,
        s.frame,
    )


def make_problem(s: Scenario, truth: RigidTruth) -> AttitudeDescentProblem:
    engine = s.lander.engine
    return AttitudeDescentProblem(
        initial=ideal_rigid_navigation(truth),
        attitude_free=s.initial.attitude_deg is None,
        target_position_m=np.array(s.target.position_m),
        target_velocity_m_s=np.array(s.target.velocity_m_s),
        gravity_m_s2=np.array(s.guidance.gravity_m_s2),
        capability=RigidCapability(
            s.lander.dry_mass_kg,
            engine.min_thrust_n,
            engine.max_thrust_n,
            engine.isp_s,
            engine.max_gimbal_deg,
            np.array(s.lander.inertia_kg_m2),
            np.array([0.0, 0.0, -engine.below_centre_m]),
        ),
        constraints=AttitudeConstraints(**s.limits.model_dump()),
    )


def propagate(p: AttitudeDescentProblem, plan: RigidTrajectory) -> tuple[Array, Array]:
    """Times and states under the plan's thrust, by SciPy and equations written separately.

    Starts from the plan's first attitude if guidance was free to choose it, and otherwise from the
    problem's own state. A state is position, velocity, quaternion, turn rate and mass.
    """
    cap = p.capability

    def rhs(t: float, y: Array) -> Array:
        thrust = plan.thrust(min(max(t, 0.0), plan.duration_s))
        w, x, yy, z = y[6:10]
        turn = Rotation.from_quat(y[6:10], scalar_first=True)
        a, b, c = y[10:13]
        # Euler's equations, component by component, for principal axes.
        ja, jb, jc = cap.inertia_kg_m2
        ma, mb, mc = np.cross(cap.engine_m, thrust)
        return np.array(
            [
                *y[3:6],
                *(turn.apply(thrust) / y[13] + p.gravity_m_s2),
                (-x * a - yy * b - z * c) / 2,
                (w * a + yy * c - z * b) / 2,
                (w * b + z * a - x * c) / 2,
                (w * c + x * b - yy * a) / 2,
                (ma - (jc - jb) * b * c) / ja,
                (mb - (ja - jc) * c * a) / jb,
                (mc - (jb - ja) * a * b) / jc,
                -float(np.linalg.norm(thrust)) * cap.mass_flow_per_newton,
            ]
        )

    start = p.initial
    attitude = plan.quaternion[0] if p.attitude_free else start.quaternion
    y = np.concatenate(
        [
            start.position_m,
            start.velocity_m_s,
            attitude / np.linalg.norm(attitude),
            start.omega_rad_s,
            [start.mass_kg],
        ]
    )
    times, states = [0.0], [y]
    for t0, t1 in zip(plan.time_s[:-1], plan.time_s[1:], strict=True):  # thrust bends at nodes
        at = np.linspace(t0, t1, SAMPLES + 1)[1:]
        done = solve_ivp(rhs, (t0, t1), y, "DOP853", at, rtol=1e-11, atol=1e-11)
        y = done.y[:, -1]
        times += at.tolist()
        states += list(done.y.T)
    return np.array(times), np.array(states)


def _tilt_deg(quaternion: Array) -> Array:
    up = Rotation.from_quat(quaternion, scalar_first=True).apply([0.0, 0.0, 1.0])
    return np.asarray(np.degrees(np.arccos(np.clip(up[..., 2], -1, 1))))


def limit_checks(p: AttitudeDescentProblem, states: Array, thrust: Array, what: str) -> list[Check]:
    """The furthest each limit was passed, anywhere sampled. At or below zero, it held."""
    cap, limits = p.capability, p.constraints
    size = np.linalg.norm(thrust, axis=1)
    swing = np.degrees(np.arctan2(np.linalg.norm(thrust[:, :2], axis=1), thrust[:, 2]))
    offset = states[:, :3] - p.target_position_m
    force = THRUST_TOL_FRACTION * cap.max_thrust_n

    def check(name: str, passed_by: Array, tolerance: float, unit: str) -> Check:
        return Check(f"{what}: {name}", float(np.max(passed_by)), tolerance, unit)

    checks = [
        check("thrust above maximum", size - cap.max_thrust_n, force, "N"),
        check("thrust below minimum", cap.min_thrust_n - size, force, "N"),
        check("gimbal past its limit", swing - cap.max_gimbal_deg, TILT_TOL_DEG, "deg"),
        check("below the target", -offset[:, 2], LENGTH_TOL_M, "m"),
        check("dry mass shortfall", cap.dry_mass_kg - states[:, 13], MASS_TOL_KG, "kg"),
    ]
    if limits.glide_slope_half_angle_deg is not None:
        slope = math.tan(math.radians(limits.glide_slope_half_angle_deg))
        outside = np.linalg.norm(offset[:, :2], axis=1) - slope * offset[:, 2]
        checks.append(check("outside glide slope", outside, LENGTH_TOL_M, "m"))
    if limits.max_tilt_deg is not None:
        excess = _tilt_deg(states[:, 6:10]) - limits.max_tilt_deg
        checks.append(check("tilt past its limit", excess, TILT_TOL_DEG, "deg"))
    if limits.max_rate_deg_s is not None:
        rate = np.degrees(np.linalg.norm(states[:, 10:13], axis=1))
        checks.append(
            check("turn rate past its limit", rate - limits.max_rate_deg_s, TILT_TOL_DEG, "deg/s")
        )
    return checks


def plan_checks(p: AttitudeDescentProblem, plan: RigidTrajectory) -> list[Check]:
    """Where the planned thrust really leads, and whether the limits hold on the way."""
    times, states = propagate(p, plan)
    end = states[-1]
    nodes = states[::SAMPLES]
    distance = float(np.linalg.norm(p.initial.position_m - p.target_position_m))
    speed = float(np.linalg.norm(p.initial.velocity_m_s - p.target_velocity_m_s))
    departure = float(np.linalg.norm(nodes[:, :3] - plan.position_m, axis=1).max())
    return [
        Check(
            "plan: misses the target",
            float(np.linalg.norm(end[:3] - p.target_position_m)),
            PLAN_POSITION_TOL * distance,
            "m",
        ),
        Check(
            "plan: terminal speed error",
            float(np.linalg.norm(end[3:6] - p.target_velocity_m_s)),
            PLAN_SPEED_TOL * max(speed, 1.0),
            "m/s",
        ),
        Check("plan: final tilt", float(_tilt_deg(end[6:10])), PLAN_ANGLE_TOL_DEG, "deg"),
        Check(
            "plan: final turn rate",
            math.degrees(float(np.linalg.norm(end[10:13]))),
            PLAN_RATE_TOL_DEG_S,
            "deg/s",
        ),
        Check("plan: departs from its own states", departure, PLAN_POSITION_TOL * distance, "m"),
        Check(
            "plan: mass departs from its own",
            float(np.abs(nodes[:, 13] - plan.mass_kg).max()),
            MASS_TOL_KG,
            "kg",
        ),
        *limit_checks(p, states, plan.thrust(times), "plan"),
    ]


def fly(s: Scenario, start: RigidTruth, plan: RigidTrajectory, step_ns: int) -> dict[str, Array]:
    """The plan's thrust through Basilisk, open loop, held steady over each step."""
    engine = s.lander.engine
    craft = RigidCraft(
        start,
        dry_mass_kg=s.lander.dry_mass_kg,
        inertia_kg_m2=s.lander.inertia_kg_m2,
        gravity_m_s2=s.truth.gravity_m_s2,
    )
    arm = np.array([0.0, 0.0, -engine.below_centre_m])
    end_ns = round(plan.duration_s * NS_PER_S)
    rows: list[tuple[float, RigidTruth, Array]] = []
    while (now := craft.state.time_ns) < end_ns:
        until = min(now + step_ns, end_ns)
        # Linear between nodes, so the middle of a step is its mean, but for a node inside it.
        asked = plan.thrust(min((now + until) / 2 / NS_PER_S, plan.duration_s))
        pushed = asked * s.truth.thrust_scale
        rows.append((now / NS_PER_S, craft.state, pushed))
        flow = float(np.linalg.norm(asked)) / (engine.isp_s * STANDARD_GRAVITY_M_S2)
        craft.step(until, pushed.tolist(), np.cross(arm, pushed).tolist(), flow)
    rows.append((end_ns / NS_PER_S, craft.state, np.zeros(3)))
    return dict(
        time_s=np.array([r[0] for r in rows]),
        position_m=np.array([r[1].position_m for r in rows]),
        velocity_m_s=np.array([r[1].velocity_m_s for r in rows]),
        quaternion=np.array([r[1].quaternion for r in rows]),
        omega_rad_s=np.array([r[1].omega_rad_s for r in rows]),
        mass_kg=np.array([r[1].mass_kg for r in rows]),
        thrust_n=np.array([r[2] for r in rows]),
    )


def _guidance_record(s: Scenario, solution: AttitudeSolution) -> dict[str, Any]:
    plan, d = solution.trajectory, solution.diagnostics
    reference = plan and {
        name: getattr(plan, name).tolist()
        for name in (
            "time_s", "position_m", "velocity_m_s", "quaternion", "omega_rad_s", "mass_kg",
            "thrust_n",
        )
    }  # fmt: skip
    return dict(
        algorithm=s.guidance.algorithm,
        status=str(solution.status),
        reference=reference,
        diagnostics=dict(
            solver=d.solver,
            solver_status=d.solver_status,
            iterations=d.iterations,
            solve_time_s=d.solve_time_s,
            message=d.message,
            metrics={k: v if np.isfinite(v) else None for k, v in d.metrics.items()},
        ),
    )


def execute(s: Scenario) -> Record:
    truth = initial_truth(s)
    problem = make_problem(s, truth)
    solution = make_guidance(s.guidance.algorithm, s.guidance.config).solve(problem)
    step_ns = s.truth.step_ms * 1_000_000
    record = Record(
        "attitude_landing",
        s,
        "guidance_failed",
        False,
        [],
        backend=dict(
            backend="basilisk",
            commit=BASILISK_COMMIT,
            integrator="Basilisk svIntegratorRK4",
            step_ns=step_ns,
            gravity_m_s2=list(s.truth.gravity_m_s2),
            thrust_scale=s.truth.thrust_scale,
            equations=[
                "r' = v",
                "v' = g + R(q) T / m",
                "q' = q (0, w) / 2",
                "J w' = arm x T - w x J w",
                "m' = -|T_commanded| / (Isp g0)",
            ],
            assumptions=[
                "one rigid body with constant inertia and centre of mass; no slosh",
                "flat, non-rotating ground; constant gravity; no atmosphere",
                "the engine throttles and swings instantly",
                "open loop: nothing corrects the flight, so any error is the plan's or the model's",
                "touchdown forces are not modelled",
            ],
        ),
        guidance=_guidance_record(s, solution),
    )
    plan = solution.trajectory
    if plan is None:
        return record
    record.checks = plan_checks(problem, plan)
    record.results = dict(final_time_s=plan.duration_s)
    if not all(c.passed for c in record.checks):
        return record  # A plan that fails our checks is not flown, whatever guidance claims.

    if problem.attitude_free:
        truth = RigidTruth(
            truth.time_ns, truth.position_m, truth.velocity_m_s,
            plan.quaternion[0] / np.linalg.norm(plan.quaternion[0]),
            truth.omega_rad_s, truth.mass_kg, truth.frame,
        )  # fmt: skip
    log = fly(s, truth, plan, step_ns)
    half = fly(s, truth, plan, step_ns // 2)
    record.telemetry = {k: v.tolist() for k, v in log.items()}
    states = np.column_stack(
        [log[k] for k in ("position_m", "velocity_m_s", "quaternion", "omega_rad_s", "mass_kg")]
    )
    gates, end = s.gates, states[-1]
    moved = float(np.linalg.norm(end[:3] - half["position_m"][-1]))
    record.results |= dict(
        propellant_used_kg=truth.mass_kg - float(end[13]),
        largest_tilt_deg=float(_tilt_deg(states[:, 6:10]).max()),
        largest_rate_deg_s=math.degrees(float(np.linalg.norm(states[:, 10:13], axis=1).max())),
    )
    arrival = [
        Check(
            "flight: misses the target",
            float(np.linalg.norm(end[:3] - problem.target_position_m)),
            gates.position_m,
            "m",
        ),
        Check(
            "flight: terminal speed error",
            float(np.linalg.norm(end[3:6] - problem.target_velocity_m_s)),
            gates.speed_m_s,
            "m/s",
        ),
        Check("flight: final tilt", float(_tilt_deg(end[6:10])), gates.tilt_deg, "deg"),
        Check(
            "flight: final turn rate",
            math.degrees(float(np.linalg.norm(end[10:13]))),
            gates.rate_deg_s,
            "deg/s",
        ),
    ]
    # The last row carries no thrust, so its thrust is not judged.
    flown = np.vstack([log["thrust_n"][:-1], log["thrust_n"][-2:-1]])
    limits = limit_checks(problem, states, flown, "flight")
    record.checks += [
        *arrival,
        *limits,
        Check("half step: landing place moves", moved, gates.position_m / 10, "m"),
    ]
    if not all(c.passed for c in arrival):
        record.outcome = "missed_target"
    elif not all(c.passed for c in limits):
        record.outcome = "broke_a_limit"
    else:
        record.outcome, record.achieved = "target_reached", True
    return record


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, PLAN, TRUTH, grid, plt

    s = record.scenario
    assert isinstance(s, Scenario)
    if not record.telemetry or record.guidance is None:
        return
    log = {k: np.array(v) for k, v in record.telemetry.items()}
    plan = {k: np.array(v) for k, v in record.guidance["reference"].items()}
    t, r = log["time_s"], log["position_m"] - np.array(s.target.position_m)
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5), layout="constrained")
    fig.suptitle(f"{s.name} | {s.guidance.algorithm} | {record.outcome}")

    ax = axes[0, 0]
    ax.plot(r[:, 0], r[:, 2], color=TRUTH, label="flown")
    axis = Rotation.from_quat(log["quaternion"], scalar_first=True).apply([0.0, 0.0, 1.0])
    pick = np.linspace(0, len(t) - 1, 15).astype(int)
    ax.quiver(r[pick, 0], r[pick, 2], axis[pick, 0], axis[pick, 2], color=PLAN, width=4e-3)
    ax.set(title="Path, with the body's axis", xlabel="east (m)", ylabel="up (m)")
    ax.set_aspect("equal", "datalim")
    ax = axes[0, 1]
    ax.plot(r[:, 0], r[:, 1], color=TRUTH)
    ax.set(title="Ground track", xlabel="east (m)", ylabel="north (m)")
    ax.set_aspect("equal", "datalim")

    def panel(ax: Any, title: str, unit: str, value: Array, planned: Array, *lines: Any) -> None:
        ax.plot(plan["time_s"], planned, ".", color=PLAN, label="plan")
        ax.plot(t[: len(value)], value, color=TRUTH, label="flown")
        for limit in lines:
            if limit is not None:
                ax.axhline(limit, ls="--", color=LIMIT)
        ax.set(title=title, ylabel=unit)
        ax.legend()

    def size(v: Array) -> Array:
        return np.asarray(np.linalg.norm(v, axis=1))

    def swing(v: Array) -> Array:
        return np.asarray(np.degrees(np.arctan2(size(v[:, :2]), v[:, 2])))

    engine, limits, thrust = s.lander.engine, s.limits, log["thrust_n"][:-1]
    bounds = engine.min_thrust_n / 1e3, engine.max_thrust_n / 1e3
    panel(axes[0, 2], "Thrust", "kN", size(thrust) / 1e3, size(plan["thrust_n"]) / 1e3, *bounds)
    panel(
        axes[1, 0], "Tilt", "deg", _tilt_deg(log["quaternion"]), _tilt_deg(plan["quaternion"]),
        limits.max_tilt_deg,
    )  # fmt: skip
    rate, planned = (np.degrees(size(d["omega_rad_s"])) for d in (log, plan))
    panel(axes[1, 1], "Turn rate", "deg/s", rate, planned, limits.max_rate_deg_s)
    panel(
        axes[1, 2], "Gimbal", "deg", swing(thrust), swing(plan["thrust_n"]), engine.max_gimbal_deg
    )
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def _sums(d: dict[str, Any]) -> dict[str, float]:
    lander, engine = d["scenario"]["lander"], d["scenario"]["lander"]["engine"]
    dry, wet = lander["dry_mass_kg"], lander["dry_mass_kg"] + lander["propellant_kg"]
    weight = wet * math.hypot(*d["scenario"]["guidance"]["gravity_m_s2"])
    return dict(
        starting_mass_kg=wet,
        delta_v_m_s=engine["isp_s"] * STANDARD_GRAVITY_M_S2 * math.log(wet / dry),
        most_thrust_over_starting_weight=engine["max_thrust_n"] / weight,
        least_thrust_over_starting_weight=engine["min_thrust_n"] / weight,
    )


ABOUT = About(
    goal="Land in the least time with a lander that must turn to steer: its engine swivels a "
    "little, and pushes from below the centre of mass.",
    equations=(
        Equation("minimise", "Flight time", "t_f"),
        Equation("over", "Thrust", r"T(t), \quad 0 \le t \le t_f"),
        Equation("dynamics", "Position", r"\dot r = v"),
        Equation("dynamics", "Velocity", r"\dot v = g + \frac{R(q)\, T}{m}", ("g",)),
        Equation(
            "dynamics", "Mass", r"\dot m = -\frac{\lVert T \rVert}{I_{sp}\, g_0}", ("I_{sp}",)
        ),
        Equation("dynamics", "Attitude", r"\dot q = \tfrac{1}{2}\, q \otimes (0, \omega)"),
        Equation(
            "dynamics",
            "Turning",
            r"J\dot\omega = (0, 0, -\ell) \times T - \omega \times J\omega",
            ("J", r"\ell"),
        ),
        Equation(
            "limits",
            "Thrust",
            r"T_{\text{min}} \le \lVert T \rVert \le T_{\text{max}}",
            (r"T_{\text{min}}", r"T_{\text{max}}"),
        ),
        Equation(
            "limits",
            "Swivel",
            r"T_z \ge \lVert T \rVert \cos\delta_{\text{max}}",
            (r"\delta_{\text{max}}",),
        ),
        Equation(
            "limits",
            "Glide slope",
            r"\lVert (r - r_f)_{xy} \rVert \le (r - r_f)_z \tan\theta",
            (r"\theta", "r_f"),
        ),
        Equation(
            "limits",
            "Tilt",
            r"\hat z_{\text{body}} \cdot \hat z \ge \cos\phi_{\text{max}}",
            (r"\phi_{\text{max}}",),
        ),
        Equation(
            "limits",
            "Turn rate",
            r"\lVert \omega \rVert \le \omega_{\text{max}}",
            (r"\omega_{\text{max}}",),
        ),
        Equation("limits", "Propellant", r"m \ge m_{\text{dry}}", (r"m_{\text{dry}}",)),
        Equation("start", "Position", "r(0) = r_0", ("r_0",)),
        Equation("start", "Velocity", "v(0) = v_0", ("v_0",)),
        Equation("start", "Attitude", "q(0) = q_0", ("q_0",)),
        Equation("start", "Turn rate", r"\omega(0) = \omega_0", (r"\omega_0",)),
        Equation("start", "Mass", r"m(0) = m_{\text{dry}} + m_p", (r"m_{\text{dry}}", "m_p")),
        Equation("end", "Position", "r(t_f) = r_f", ("r_f",)),
        Equation("end", "Velocity", "v(t_f) = v_f", ("v_f",)),
        Equation("end", "Attitude", r"q(t_f) = (1, 0, 0, 0)"),
        Equation("end", "Turn rate", r"\omega(t_f) = 0"),
        Equation("end", "Thrust", r"T_{xy}(t_f) = 0"),
    ),
    symbols=(
        Symbol("r_0", "Start", "scenario.initial.position_m"),
        Symbol("v_0", "Starting velocity", "scenario.initial.velocity_m_s"),
        Symbol("q_0", "Starting attitude", "scenario.initial.attitude_deg"),
        Symbol(r"\omega_0", "Starting turn rate", "scenario.initial.rate_deg_s"),
        Symbol("r_f", "Target", "scenario.target.position_m"),
        Symbol("v_f", "Velocity on arrival", "scenario.target.velocity_m_s"),
        Symbol("g", "Gravity, as guidance believes", "scenario.guidance.gravity_m_s2"),
        Symbol("J", "Inertia", "scenario.lander.inertia_kg_m2"),
        Symbol(r"\ell", "Engine below centre of mass", "scenario.lander.engine.below_centre_m"),
        Symbol(r"T_{\text{min}}", "Least thrust", "scenario.lander.engine.min_thrust_n"),
        Symbol(r"T_{\text{max}}", "Most thrust", "scenario.lander.engine.max_thrust_n"),
        Symbol("I_{sp}", "Specific impulse", "scenario.lander.engine.isp_s"),
        Symbol(r"\delta_{\text{max}}", "Most swivel", "scenario.lander.engine.max_gimbal_deg"),
        Symbol(r"m_{\text{dry}}", "Mass without propellant", "scenario.lander.dry_mass_kg"),
        Symbol("m_p", "Starting propellant", "scenario.lander.propellant_kg"),
        Symbol(
            r"\theta", "Glide slope, from vertical", "scenario.limits.glide_slope_half_angle_deg"
        ),
        Symbol(r"\phi_{\text{max}}", "Most tilt", "scenario.limits.max_tilt_deg"),
        Symbol(r"\omega_{\text{max}}", "Fastest turn", "scenario.limits.max_rate_deg_s"),
    ),
    evidence=(
        "Szmuk and Açıkmeşe 2018 (arXiv:1802.03827): the same time from ten starting guesses",
        "The plan flown open loop in Basilisk",
    ),
    craft=("lander",),
    sums=_sums,
)

PROBLEM = Problem("attitude_landing", Scenario, execute, plot, ABOUT)
