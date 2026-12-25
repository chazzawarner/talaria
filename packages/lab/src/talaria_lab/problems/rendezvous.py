"""Rendezvous: meet a target in circular orbit with a few burns, on the least fuel.

Guidance plans on linear equations of relative motion. The plan is flown where they are only nearly
true: two craft in Basilisk, each falling round the planet. The run then has to account for the
difference, by adding the next order of gravity to the linear equations and seeing if it is enough.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field
from scipy.integrate import solve_ivp
from talaria_basilisk import BASILISK_COMMIT, RigidCraft
from talaria_contracts import (
    ICRF,
    NS_PER_S,
    ImpulsePlan,
    ImpulsiveGuidance,
    RendezvousProblem,
    RendezvousSolution,
    RigidTruth,
)

from .. import plugins
from ..config import Positive, Vec3
from ..control import ideal_relative_navigation
from ..record import About, Equation, Problem, Record, ScenarioBase, Symbol
from ..verification import LENGTH_TOL_M, Check

Array = NDArray[np.float64]
GROUP = "talaria.impulsive_guidance"

# What the plan must meet when integrated again, on the equations it was made with.
PLAN_TOL = 1e-6  # of the distance to cover, and of that distance times mean motion
FUEL_TOL = 1e-3  # above the least possible, as a share of it
BURN_TIME_TOL_S = 1e-6
# How much of the linear equations' error may be left once the next order is added.
UNEXPLAINED = 0.01


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Orbit(_Model):
    """The target's: a circle in the X-Y plane of ICRF, starting on +X and heading for +Y."""

    center_name: Literal["EARTH"]
    mu_m3_s2: Positive  # the planet's gravitational parameter
    radius_m: Positive

    @property
    def mean_motion_rad_s(self) -> float:
        return math.sqrt(self.mu_m3_s2 / self.radius_m**3)


class Relative(_Model):
    position_m: Vec3 = (0.0, 0.0, 0.0)
    velocity_m_s: Vec3 = (0.0, 0.0, 0.0)


class Guidance(_Model):
    algorithm: str = "hcw"  # the name of an installed algorithm
    config: dict[str, Any] = {}  # options for that algorithm, by name


class Truth(_Model):
    burn_scale: Positive = 1.0  # what each burn really gives, as a share of what is asked
    step_ms: Annotated[int, Field(gt=0, le=10_000)] = 1000  # of the simulation


class Gates(_Model):
    position_m: Positive
    speed_m_s: Positive


class Scenario(ScenarioBase):
    schema_: Literal["talaria.rendezvous/1"] = Field(alias="schema")
    frame: Literal["LVLH_ROTATING"]  # of `initial` and `final`; the target is the origin
    orbit: Orbit
    initial: Relative
    final: Relative = Relative()
    # time allowed, in turns of the target's orbit
    duration_orbits: Annotated[float, Field(gt=0, le=100)]
    guidance: Guidance = Guidance()
    truth: Truth = Truth()
    gates: Gates


def make_guidance(name: str, config: dict[str, Any]) -> ImpulsiveGuidance:
    algorithm: ImpulsiveGuidance = plugins.load(GROUP, name, config, ImpulsiveGuidance)
    return algorithm


def _craft(position: Array, velocity: Array, time_ns: int, mu: float) -> RigidCraft:
    """Mass and attitude play no part here, but Basilisk wants them."""
    upright, still = np.array([1.0, 0, 0, 0]), np.zeros(3)
    state = RigidTruth(time_ns, position, velocity, upright, still, 1000.0, ICRF)
    return RigidCraft(state, dry_mass_kg=500.0, inertia_kg_m2=(1, 1, 1), planet_mu_m3_s2=mu)


def start(s: Scenario) -> tuple[RigidTruth, RigidTruth]:
    """The chaser and the target in ICRF, from the relative state the scenario gives."""
    n, radius = s.orbit.mean_motion_rad_s, s.orbit.radius_m
    r, v = np.array([radius, 0, 0]), np.array([0, radius * n, 0])
    # Rows of LVLH at the start: along the path, against the orbit's axis, towards the planet.
    axes = np.array([[0.0, 1, 0], [0, 0, -1], [-1, 0, 0]])
    apart = axes.T @ np.array(s.initial.position_m)
    seen = axes.T @ np.array(s.initial.velocity_m_s)
    velocity = v + seen + np.cross([0, 0, n], apart)
    mu = s.orbit.mu_m3_s2
    return _craft(r + apart, velocity, 0, mu).state, _craft(r, v, 0, mu).state


def make_problem(s: Scenario, chaser: RigidTruth, target: RigidTruth) -> RendezvousProblem:
    n = s.orbit.mean_motion_rad_s
    return RendezvousProblem(
        initial=ideal_relative_navigation(chaser, target),
        final_position_m=np.array(s.final.position_m),
        final_velocity_m_s=np.array(s.final.velocity_m_s),
        mean_motion_rad_s=n,
        duration_s=s.duration_orbits * 2 * math.pi / n,
    )


def linear_rate(n: float, y: Array) -> Array:
    """The Hill-Clohessy-Wiltshire equations: X'' = 2nZ', Y'' = -n^2 Y, Z'' = 3n^2 Z - 2nX'."""
    return np.array(
        [*y[3:], 2 * n * y[5], -(n**2) * y[1], 3 * n**2 * y[2] - 2 * n * y[3]], dtype=float
    )


def second_order_rate(n: float, radius: float, y: Array) -> Array:
    """The same with the next term in gravity's expansion about the target."""
    x, across, z = y[:3]
    pull = np.array([-z * x, -z * across, z**2 - (x**2 + across**2) / 2])
    extra = np.concatenate([np.zeros(3), 3 * n**2 / radius * pull])
    return np.asarray(linear_rate(n, y) + extra)


def coast(rate: Any, y: Array, burns: list[tuple[float, Array]], times: Array) -> Array:
    """States at `times`, each after any burn at that moment. Integrated by SciPy."""
    marks = sorted({0.0, float(times[-1]), *(t for t, _ in burns)})
    burn_at = dict(burns)
    states = np.empty((len(times), 6))
    for i, t0 in enumerate(marks):
        if t0 in burn_at:
            y = np.concatenate([y[:3], y[3:] + burn_at[t0]])
        states[times == t0] = y
        if i + 1 < len(marks):
            t1 = marks[i + 1]
            inside = (times > t0) & (times < t1)
            at = np.append(times[inside], t1)
            done = solve_ivp(
                lambda _, x: rate(x), (t0, t1), y, "DOP853", at, rtol=1e-12, atol=1e-10
            )
            states[inside] = done.y[:, :-1].T
            y = done.y[:, -1]
    return states


def least_fuel(p: RendezvousProblem, costate: Array) -> float:
    """A fuel no plan can beat, whatever times it burns at. True for any costate.

    Carry the costate back from the end. Where its velocity part, the primer, is no larger than 1, a
    burn buys no more than its size, so nothing reaches the target for less than what is asked times
    the costate. A costate that is too large is scaled down until that holds.
    """
    n, whole = p.mean_motion_rad_s, p.duration_s
    matrix = np.column_stack([linear_rate(n, unit) for unit in np.eye(6)])
    at = np.linspace(0, whole, 20_001)
    back = solve_ivp(
        lambda _, y: matrix.T @ y, (0, whole), costate, "DOP853", at,
        rtol=1e-12, atol=1e-12 * max(float(np.abs(costate).max()), 1e-30),
    )  # fmt: skip
    primer = float(np.abs(back.y[3:]).max())
    first = np.concatenate([p.initial.position_m, p.initial.velocity_m_s])
    last = np.concatenate([p.final_position_m, p.final_velocity_m_s])
    # Coasting carries `first` forward exactly as it carries the costate back.
    asked = float(costate @ last - back.y[:, -1] @ first)
    return asked / primer if primer > 0 and asked > 0 else 0.0


def plan_checks(p: RendezvousProblem, plan: ImpulsePlan) -> list[Check]:
    first = np.concatenate([p.initial.position_m, p.initial.velocity_m_s])
    last = np.concatenate([p.final_position_m, p.final_velocity_m_s])
    n, distance = p.mean_motion_rad_s, float(np.linalg.norm(last[:3] - first[:3]))
    times = plan.time_s
    outside = float(max(-times[0], times[-1] - p.duration_s)) if len(times) else 0.0
    checks = [Check("plan: burns outside the time allowed", outside, BURN_TIME_TOL_S, "s")]
    if not checks[0].passed:
        return checks
    burns = [
        (float(np.clip(t, 0, p.duration_s)), dv)
        for t, dv in zip(times, plan.delta_v_m_s, strict=True)
    ]
    end = coast(lambda y: linear_rate(n, y), first, burns, np.array([0.0, p.duration_s]))[-1]
    # The distance alone may be nothing: the speeds, over an orbit's radian, are distances too.
    scale = max(distance, float(np.linalg.norm(last[3:] - first[3:])) / n)
    fuel, least = plan.fuel_m_s, least_fuel(p, plan.costate)
    return [
        *checks,
        Check(
            "plan: misses the target", float(np.linalg.norm(end[:3] - last[:3])),
            PLAN_TOL * scale, "m",
        ),
        Check(
            "plan: final velocity error", float(np.linalg.norm(end[3:] - last[3:])),
            PLAN_TOL * scale * n, "m/s",
        ),
        Check("plan: fuel above the least possible", fuel - least, FUEL_TOL * fuel, "m/s"),
    ]  # fmt: skip


def fly(s: Scenario, plan: ImpulsePlan, duration_s: float, step_ns: int) -> dict[str, Array]:
    """Both craft through Basilisk, open loop. A row is the state after any burn at its time."""
    chaser_truth, target_truth = start(s)
    mu = s.orbit.mu_m3_s2
    chaser = _craft(chaser_truth.position_m, chaser_truth.velocity_m_s, 0, mu)
    target = _craft(target_truth.position_m, target_truth.velocity_m_s, 0, mu)
    end_ns = round(duration_s * NS_PER_S)
    due = {
        min(max(round(t * NS_PER_S), 0), end_ns): dv * s.truth.burn_scale
        for t, dv in zip(plan.time_s, plan.delta_v_m_s, strict=True)
    }
    names = (
        "time_s", "position_m", "velocity_m_s", "delta_v_m_s", "chaser_icrf_m", "target_icrf_m",
    )  # fmt: skip
    rows: list[tuple[Any, ...]] = []
    now = 0
    while True:
        burn = due.pop(now, np.zeros(3))
        if burn.any():
            # Along LVLH at this moment, which the target defines.
            down = -target.state.position_m / np.linalg.norm(target.state.position_m)
            across = -np.cross(target.state.position_m, target.state.velocity_m_s)
            across /= np.linalg.norm(across)
            push = burn @ np.array([np.cross(across, down), across, down])
            own = chaser.state
            chaser = _craft(own.position_m, own.velocity_m_s + push, now, mu)
        seen = ideal_relative_navigation(chaser.state, target.state)
        rows.append(
            (now / NS_PER_S, seen.position_m, seen.velocity_m_s, burn,
             chaser.state.position_m, target.state.position_m)
        )  # fmt: skip
        if now == end_ns:
            break
        until = min([now + step_ns, end_ns, *due])
        chaser.step(until)
        target.step(until)
        now = until
    return {name: np.array([row[k] for row in rows]) for k, name in enumerate(names)}


def _guidance_record(s: Scenario, solution: RendezvousSolution) -> dict[str, Any]:
    plan, d = solution.plan, solution.diagnostics
    return dict(
        algorithm=s.guidance.algorithm,
        status=str(solution.status),
        reference=plan and dict(time_s=plan.time_s.tolist(), delta_v_m_s=plan.delta_v_m_s.tolist()),
        costate=plan and plan.costate.tolist(),
        diagnostics=dict(
            solver=d.solver,
            solver_status=d.solver_status,
            iterations=d.iterations,
            solve_time_s=d.solve_time_s,
            message=d.message,
        ),
    )


def execute(s: Scenario) -> Record:
    problem = make_problem(s, *start(s))
    solution = make_guidance(s.guidance.algorithm, s.guidance.config).solve(problem)
    step_ns = s.truth.step_ms * 1_000_000
    record = Record(
        "rendezvous",
        s,
        "guidance_failed",
        False,
        [],
        backend=dict(
            backend="basilisk",
            commit=BASILISK_COMMIT,
            integrator="Basilisk svIntegratorRK4",
            step_ns=step_ns,
            burn_scale=s.truth.burn_scale,
            frame="ICRF, centred on EARTH; reported in LVLH_ROTATING, centred on the target",
            equations=["r' = v", "v' = -mu r / |r|^3, for each craft"],
            assumptions=[
                "the planet is a point mass and nothing else pulls: no oblateness, drag or Sun",
                "the target's orbit is a circle and the target never acts",
                "a burn changes velocity at once",
                "open loop: nothing corrects the flight",
                "the craft are points: they cannot touch, and attitude plays no part",
            ],
        ),
        guidance=_guidance_record(s, solution),
    )
    plan = solution.plan
    if plan is None:
        return record
    record.checks = plan_checks(problem, plan)
    record.results = dict(
        fuel_m_s=plan.fuel_m_s,
        least_possible_fuel_m_s=least_fuel(problem, plan.costate),
        burns=float(len(plan.time_s)),
    )
    if not all(c.passed for c in record.checks):
        return record  # A plan that fails our checks is not flown, whatever guidance claims.

    log = fly(s, plan, problem.duration_s, step_ns)
    half = fly(s, plan, problem.duration_s, step_ns // 2)
    n, times = problem.mean_motion_rad_s, log["time_s"]
    first = np.concatenate([problem.initial.position_m, problem.initial.velocity_m_s])
    # The burns as flown, so that what is left over is the equations' doing alone.
    burnt = [(float(t), dv) for t, dv in zip(times, log["delta_v_m_s"], strict=True) if dv.any()]
    linear = coast(lambda y: linear_rate(n, y), first, burnt, times)[:, :3]
    second = coast(
        lambda y: second_order_rate(n, s.orbit.radius_m, y), first, burnt, times
    )[:, :3]  # fmt: skip
    log["minus_linear_m"] = log["position_m"] - linear
    log["minus_second_order_m"] = log["position_m"] - second
    record.telemetry = {k: v.tolist() for k, v in log.items()}

    linear_error = float(np.linalg.norm(log["minus_linear_m"], axis=1).max())
    left_over = float(np.linalg.norm(log["minus_second_order_m"], axis=1).max())
    size = np.linalg.norm(log["target_icrf_m"], axis=1)
    miss = float(np.linalg.norm(log["position_m"][-1] - problem.final_position_m))
    record.results |= dict(
        final_time_s=problem.duration_s, miss_m=miss, largest_error_of_linear_plan_m=linear_error
    )
    arrival = [
        Check("flight: misses the target", miss, s.gates.position_m, "m"),
        Check(
            "flight: final velocity error",
            float(np.linalg.norm(log["velocity_m_s"][-1] - problem.final_velocity_m_s)),
            s.gates.speed_m_s,
            "m/s",
        ),
    ]
    record.checks += [
        *arrival,
        Check(
            "flight: error the next order of gravity leaves unexplained",
            left_over,
            UNEXPLAINED * linear_error + LENGTH_TOL_M,
            "m",
        ),
        Check(
            "flight: target leaves its circle",
            float(np.abs(size - s.orbit.radius_m).max()),
            LENGTH_TOL_M,
            "m",
        ),
        Check(
            "half step: arrival moves",
            float(np.linalg.norm(log["position_m"][-1] - half["position_m"][-1])),
            LENGTH_TOL_M,
            "m",
        ),
    ]
    if all(c.passed for c in arrival):
        record.outcome, record.achieved = "target_reached", True
    else:
        record.outcome = "missed_target"
    return record


def plot(record: Record, path: Path) -> None:
    from ..plots import LIMIT, PLAN, TRUTH, grid, plt

    if not record.telemetry:
        return
    log = {k: np.array(v) for k, v in record.telemetry.items()}
    t, r, burn = log["time_s"], log["position_m"], log["delta_v_m_s"]
    lit = burn.any(axis=1)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), layout="constrained")
    fig.suptitle(f"{record.scenario.name} | {record.outcome}")
    ax = axes[0]
    ax.plot(r[:, 0], r[:, 2], color=TRUTH, label="flown")
    ax.quiver(r[lit, 0], r[lit, 2], burn[lit, 0], burn[lit, 2], color=LIMIT, width=5e-3, zorder=3)
    ax.plot(0, 0, "+", color="black", ms=10, label="target")
    ax.invert_yaxis()
    ax.set(title="Path past the target, with burns", xlabel="X, along the orbit (m)")
    ax.set_ylabel("Z, down (m)")
    ax.legend()
    ax = axes[1]
    ax.vlines(t[lit], 0, np.abs(burn[lit]).sum(axis=1), color=LIMIT, lw=3)
    ax.set(title="Burns", ylabel="m/s", ylim=(0, None), xlim=(-0.02 * t[-1], 1.02 * t[-1]))
    ax = axes[2]
    for name, colour, label in (
        ("minus_linear_m", PLAN, "from the plan's linear equations"),
        ("minus_second_order_m", TRUTH, "with the next order of gravity"),
    ):
        ax.semilogy(t[1:], np.linalg.norm(log[name], axis=1)[1:], color=colour, label=label)
    ax.set(title="How far the flight departs", ylabel="m")
    ax.legend()
    grid(fig, axes)
    fig.savefig(path, dpi=110)
    plt.close(fig)


ABOUT = About(
    goal="Bring one craft to another in circular orbit with a few burns, on the least change of "
    "velocity, in a given time.",
    equations=(
        Equation("minimise", "Change of velocity", r"\sum_k \lVert \Delta v_k \rVert_1"),
        Equation("over", "Burns", r"\Delta v_k, \quad 0 \le t_k \le t_f"),
        Equation("dynamics", "Along the path", r"\ddot x = 2n\dot z"),
        Equation("dynamics", "Across the orbit", r"\ddot y = -n^2 y"),
        Equation("dynamics", "Towards the planet", r"\ddot z = 3n^2 z - 2n\dot x"),
        Equation("dynamics", "Mean motion", r"n = \sqrt{\mu / a^3}", (r"\mu", "a")),
        Equation("start", "Position", "r(0) = r_0", ("r_0",)),
        Equation("start", "Velocity", "v(0) = v_0", ("v_0",)),
        Equation("end", "Position", "r(t_f) = r_f", ("r_f",)),
        Equation("end", "Velocity", "v(t_f) = v_f", ("v_f",)),
        Equation("end", "Time", r"t_f = \frac{2\pi N}{n}", ("N",)),
    ),
    symbols=(
        Symbol("r_0", "Start, from the target", "scenario.initial.position_m"),
        Symbol("v_0", "Starting velocity", "scenario.initial.velocity_m_s"),
        Symbol("r_f", "End, from the target", "scenario.final.position_m"),
        Symbol("v_f", "Velocity on arrival", "scenario.final.velocity_m_s"),
        Symbol("N", "Orbits allowed", "scenario.duration_orbits"),
        Symbol(r"\mu", "The planet's pull", "scenario.orbit.mu_m3_s2"),
        Symbol("a", "Radius of the orbit", "scenario.orbit.radius_m"),
    ),
    evidence=("Carter 1991: the published fuel of two cases",),
)

PROBLEM = Problem("rendezvous", Scenario, execute, plot, ABOUT)
