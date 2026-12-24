"""Compose vehicle, problem, guidance, controller and plant; run; judge; record."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from functools import partial
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np
from talaria_basilisk import BasiliskPlant
from talaria_contracts import (
    NS_PER_S,
    GuidanceAlgorithm,
    GuidanceSolution,
    InFlightGuidance,
    NavigationState,
    PlantEvent,
    PoweredDescentProblem,
    SimulationBackend,
    Trajectory,
)

from . import plugins
from .config import FixedTime, Scenario, Vehicle, capability, descent_problem, initial_truth
from .control import Navigator, Tracker, ideal_navigation
from .executive import Executive
from .plant import PointMassPlant
from .record import Record
from .sources import unsourced
from .verification import (
    Check,
    constraint_checks,
    infeasibility_checks,
    propagation_checks,
)

GROUP = "talaria.guidance"
RUN_SCHEMA = "talaria.run/1"
SEARCH_GRID, SEARCH_TOL_S, SEARCH_DRY_MASS_FRACTION = 13, 0.05, 0.5


def guidance_names() -> list[str]:
    return plugins.names(GROUP)


def make_guidance(name: str, config: dict[str, Any]) -> GuidanceAlgorithm:
    algorithm: GuidanceAlgorithm = plugins.load(GROUP, name, config, GuidanceAlgorithm)
    return algorithm


def search_final_time(
    algorithm: GuidanceAlgorithm,
    make_problem: Callable[[float], PoweredDescentProblem],
    low: float,
    high: float,
) -> tuple[PoweredDescentProblem, GuidanceSolution, int]:
    """Least-propellant final time: coarse grid, then golden section around the best point.

    The search asks how much propellant each final time needs, with the dry-mass floor
    lowered, instead of whether it is feasible: a nearly empty vehicle's feasible window can
    be narrower than any reasonable grid. The real problem is then solved at the winner.
    Assumes fuel is unimodal near the grid minimum (observed, not proved, in the literature).
    """
    tried: dict[float, float] = {}

    def fuel(tf: float) -> float:
        if tf not in tried:
            real = make_problem(tf)
            floor = SEARCH_DRY_MASS_FRACTION * real.capability.dry_mass_kg
            solution = algorithm.solve(
                replace(real, capability=replace(real.capability, dry_mass_kg=floor))
            )
            t = solution.trajectory
            tried[tf] = np.inf if t is None else real.initial.mass_kg - float(t.mass_kg[-1])
        return tried[tf]

    grid = [float(t) for t in np.linspace(low, high, SEARCH_GRID)]
    best = min(range(SEARCH_GRID), key=lambda i: fuel(grid[i]))
    a, b = grid[max(best - 1, 0)], grid[min(best + 1, SEARCH_GRID - 1)]
    ratio = (np.sqrt(5) - 1) / 2
    while np.isfinite(fuel(grid[best])) and b - a > SEARCH_TOL_S:
        c, d = b - ratio * (b - a), a + ratio * (b - a)
        if np.isinf(fuel(c)) and np.isinf(fuel(d)):
            break  # feasible set is not an interval here; keep the best point found
        if fuel(c) <= fuel(d):
            b = d
        else:
            a = c
    winner = min(tried, key=fuel)
    problem = make_problem(winner)
    return problem, algorithm.solve(problem), len(tried) + 1


@dataclass
class Run:
    scenario: Scenario
    vehicle: Vehicle
    problem: PoweredDescentProblem
    solution: GuidanceSolution
    solves: int
    outcome: str
    checks: list[Check]
    backend: dict[str, Any]
    telemetry: dict[str, list[Any]] = field(default_factory=dict)
    replans: list[dict[str, Any]] = field(default_factory=list)  # what guidance offered in flight
    plans: list[Trajectory] = field(default_factory=list)  # those accepted
    problem_name = "landing"

    @property
    def passed(self) -> bool:
        return self.outcome == "target_reached" and all(c.passed for c in self.checks)

    @property
    def telemetry_sha256(self) -> str:
        return hashlib.sha256(json.dumps(self.telemetry, sort_keys=True).encode()).hexdigest()


def make_plant(scenario: Scenario, vehicle: Vehicle) -> SimulationBackend:
    truth = scenario.truth
    if truth.backend == "analytic":
        return PointMassPlant(vehicle, truth.gravity_m_s2, truth.thrust_scale)
    return BasiliskPlant(
        dry_mass_kg=vehicle.dry_mass_kg,
        **vehicle.engine.model_dump(exclude={"type"}),
        gravity_m_s2=truth.gravity_m_s2,
        thrust_scale=truth.thrust_scale,
    )


def planning_checks(problem: PoweredDescentProblem, plan: Trajectory) -> list[Check]:
    return constraint_checks(problem, plan) + propagation_checks(problem, plan)


def straight_down(scenario: Scenario, plan: Trajectory, thirst: float) -> Trajectory:
    """From the end of the plan to the ground and on below it, at a steady speed.

    It is three times as long as it should take, for navigation that thinks the ground is nearer.
    `thirst` is propellant flow per newton.
    """
    last = scenario.final_descent
    assert last is not None
    duration = 3 * last.height_m / last.speed_m_s
    top, velocity = plan.position_m[-1], np.array([0, 0, -last.speed_m_s])
    hover = -plan.gravity_m_s2
    burnt = np.exp(-thirst * np.linalg.norm(hover) * duration)
    return Trajectory(
        plan.epoch_ns + round(plan.duration_s * NS_PER_S),
        np.array([0, duration]),
        np.array([top, top + velocity * duration]),
        np.array([velocity, velocity]),
        plan.mass_kg[-1] * np.array([1, burnt]),
        hover[None],
        hover[None],
        plan.gravity_m_s2,
    )


def execute(scenario: Scenario, vehicle: Vehicle, plant: SimulationBackend | None = None) -> Run:
    truth = initial_truth(scenario, vehicle)
    if plant is None:
        plant = make_plant(scenario, vehicle)
    algorithm = make_guidance(scenario.guidance.algorithm, scenario.guidance.config)
    navigator = Navigator(scenario.navigation)
    navigation = navigator.read(ideal_navigation(truth))

    def make_problem(tf: float) -> PoweredDescentProblem:
        return descent_problem(scenario, vehicle, navigation, tf)

    def refusal(plan: Trajectory) -> str:
        """Judged from where the plan itself starts. The flight shows whether that was right."""
        start = NavigationState(
            plan.epoch_ns, plan.position_m[0], plan.velocity_m_s[0], float(plan.mass_kg[0])
        )
        posed = descent_problem(scenario, vehicle, start, plan.duration_s)
        return next((c.name for c in planning_checks(posed, plan) if not c.passed), "")

    if isinstance(scenario.final_time, FixedTime):
        problem, solves = make_problem(scenario.final_time.fixed_s), 1
        solution = algorithm.solve(problem)
    else:
        problem, solution, solves = search_final_time(
            algorithm, make_problem, *scenario.final_time.search_s
        )
    run = Run(scenario, vehicle, problem, solution, solves, "guidance_failed", [], plant.describe())
    reference = solution.trajectory
    if reference is None:
        if solution.proof:
            run.checks = infeasibility_checks(solution.proof)
        return run  # Nothing is flown without a valid plan.
    run.checks = planning_checks(problem, reference)
    if not all(c.passed for c in run.checks):
        return run  # Nor with a plan that fails our checks, whatever guidance claims.

    plant.reset(truth)
    tracker = Tracker(reference, capability(vehicle, 0.0), scenario.control)
    period = scenario.control.period_ms * 1_000_000
    end_ns = reference.end_ns
    following = reference
    executive = None
    if isinstance(algorithm, InFlightGuidance):
        pose = partial(descent_problem, scenario, vehicle)
        executive = Executive(reference, algorithm, pose, refusal)
        run.replans, run.plans = executive.events, executive.plans
    descending = scenario.final_descent is None
    extra = ["navigated_position_m", "navigated_velocity_m_s"] if scenario.navigation else []
    extra += ["plan_start_s"]
    log: dict[str, list[Any]] = {
        k: []
        for k in (
            "time_s",
            "position_m",
            "velocity_m_s",
            "mass_kg",
            "reference_position_m",
            "reference_velocity_m_s",
            "commanded_force_n",
            "applied_force_n",
            "saturated",
            *extra,
        )
    }

    def record(commanded: Any, applied: Any, saturated: bool, nav: NavigationState) -> None:
        t = truth.time_ns / NS_PER_S
        along = (truth.time_ns - following.epoch_ns) / NS_PER_S
        r_ref, v_ref, _, _ = following.sample(min(along, following.duration_s))
        seen = [nav.position_m, nav.velocity_m_s] if scenario.navigation else []
        for key, value in zip(
            log,
            (
                t,
                truth.position_m,
                truth.velocity_m_s,
                truth.mass_kg,
                r_ref,
                v_ref,
                commanded,
                applied,
                saturated,
                *seen,
                following.epoch_ns / NS_PER_S,
            ),
            strict=True,
        ):
            log[key].append(value.tolist() if isinstance(value, np.ndarray) else value)

    event = PlantEvent.NONE
    while event is PlantEvent.NONE:
        if truth.time_ns >= end_ns:
            if descending:
                break
            descending = True
            thirst = problem.capability.mass_flow_per_newton
            following = straight_down(scenario, following, thirst)
            tracker.follow(following)
            end_ns, executive = following.end_ns, None
        # The first reading is the one the plan was made from.
        if truth.time_ns:
            navigation = navigator.read(ideal_navigation(truth))
        if executive:
            following = executive.tick(navigation)
            tracker.follow(following)
            end_ns = executive.end_ns
        until = min(truth.time_ns + period, end_ns)
        command = tracker.command(navigation, until)
        result = plant.advance(command, until)
        record(command.force_n, result.applied_force_n, result.saturated, navigation)
        truth, event = result.state, result.event
    record(np.zeros(3), np.zeros(3), False, navigation)
    if not run.replans:
        del log["plan_start_s"]  # one plan throughout says nothing
    run.telemetry = log

    if scenario.final_descent:
        # It means to arrive moving, so what counts is how fast it meets the ground.
        aim, arriving = np.array(scenario.target.position_m), np.zeros(3)
    else:
        aim, arriving = problem.target_position_m, problem.target_velocity_m_s
    miss = float(np.linalg.norm(truth.position_m - aim))
    speed = float(np.linalg.norm(truth.velocity_m_s - arriving))
    gates = scenario.gates
    run.checks += [
        Check("flight: terminal position error", miss, gates.terminal_position_m, "m"),
        Check("flight: terminal velocity error", speed, gates.terminal_speed_m_s, "m/s"),
    ]
    on_target = all(c.passed for c in run.checks[-2:])
    if scenario.final_descent:
        on_target = on_target and event is PlantEvent.GROUND_CONTACT
    # On target, first contact falls within microns of the plan's end, on either side of it,
    # so whether the ground event fired carries no information.
    if event is PlantEvent.PROPELLANT_EXHAUSTED:
        run.outcome = "propellant_exhausted"
    elif on_target:
        run.outcome = "target_reached"
    else:
        run.outcome = "crashed" if event is PlantEvent.GROUND_CONTACT else "missed_target"
    return run


def _git(*args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _digest(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def manifest(run: Run | Record) -> dict[str, Any]:
    errors = getattr(run.scenario, "navigation", None)
    return manifest_of(
        f"navigation errors, seed {errors.seed}"
        if errors
        else "none: this scenario has no random inputs",
        run.telemetry_sha256,
    )


def manifest_of(randomness: str, sha256: str) -> dict[str, Any]:
    """What produced a result: when, from which code, with which versions."""
    status = _git("status", "--porcelain")
    root = _git("rev-parse", "--show-toplevel")
    return dict(
        created_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        git_commit=_git("rev-parse", "--verify", "-q", "HEAD"),
        git_dirty=None if status is None else bool(status),
        uv_lock_sha256=_digest(Path(root) / "uv.lock") if root else None,
        python=platform.python_version(),
        platform=platform.platform(),
        packages={
            p: version(p)
            for p in (
                "talaria-contracts",
                "talaria-basilisk",
                "talaria-lab",
                "talaria-gfold",
                "numpy",
                "scipy",
                "cvxpy",
                "clarabel",
            )
        },
        randomness=randomness,
        telemetry_sha256=sha256,
    )


def written(t: Trajectory) -> dict[str, Any]:
    return dict(
        time_s=t.time_s.tolist(),
        position_m=t.position_m.tolist(),
        velocity_m_s=t.velocity_m_s.tolist(),
        mass_kg=t.mass_kg.tolist(),
        # Thrust acceleration at both ends of each interval, linear between them.
        thrust_accel_start_m_s2=t.thrust_accel_start.tolist(),
        thrust_accel_end_m_s2=t.thrust_accel_end.tolist(),
    )


def artefact(run: Run) -> dict[str, Any]:
    """The run.json document. The app and `replay` read this and nothing else."""
    planned = run.solution.trajectory
    reference = None if planned is None else written(planned)
    d = run.solution.diagnostics
    replans: dict[str, Any] = {}
    if run.replans:
        plans = [dict(start_s=p.epoch_ns / NS_PER_S, **written(p)) for p in run.plans]
        replans = dict(replans=run.replans, plans=plans)
    return dict(
        schema=RUN_SCHEMA,
        scenario=run.scenario.model_dump(mode="json", by_alias=True),
        vehicle=run.vehicle.model_dump(mode="json", by_alias=True),
        outcome=run.outcome,
        passed=run.passed,
        checks=[c.as_dict() for c in run.checks],
        guidance=dict(
            algorithm=run.scenario.guidance.algorithm,
            status=str(run.solution.status),
            final_time_s=run.problem.final_time_s,
            solves=run.solves,
            reference=reference,
            diagnostics=dict(
                solver=d.solver,
                solver_status=d.solver_status,
                iterations=d.iterations,
                solve_time_s=d.solve_time_s,
                message=d.message,
                metrics={k: v if np.isfinite(v) else None for k, v in d.metrics.items()},
            ),
        ),
        backend=run.backend,
        telemetry=run.telemetry,
        **replans,
    )


def save(run: Run | Record, root: Path) -> Path:
    if isinstance(run, Record):
        document, out = run.document, root / run.directory_name
    else:
        document = artefact(run)
        inputs = json.dumps(
            [unsourced(document["scenario"]), unsourced(document["vehicle"])], sort_keys=True
        )
        key = hashlib.sha256(inputs.encode()).hexdigest()[:8]
        out = root / f"{run.scenario.name}-{run.scenario.guidance.algorithm}-{key}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "run.json").write_text(json.dumps(document, allow_nan=False))
    (out / "manifest.json").write_text(json.dumps(manifest(run), indent=2))
    return out
