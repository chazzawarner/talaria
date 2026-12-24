"""Compose vehicle, problem, guidance, controller and plant; run; judge; record."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from importlib.metadata import entry_points, version
from pathlib import Path
from typing import Any

import numpy as np
from talaria_basilisk import BasiliskPlant
from talaria_contracts import (
    NS_PER_S,
    GuidanceAlgorithm,
    GuidanceSolution,
    PlantEvent,
    PoweredDescentProblem,
    SimulationBackend,
)

from .config import FixedTime, Scenario, Vehicle, capability, descent_problem, initial_truth
from .control import Tracker, ideal_navigation
from .plant import PointMassPlant
from .record import Record
from .verification import Check, constraint_checks, propagation_checks

RUN_SCHEMA = "talaria.run/1"
SEARCH_GRID, SEARCH_TOL_S, SEARCH_DRY_MASS_FRACTION = 13, 0.05, 0.5


def guidance_names() -> list[str]:
    return sorted(e.name for e in entry_points(group="talaria.guidance"))


def make_guidance(name: str, config: dict[str, Any]) -> GuidanceAlgorithm:
    found = [e for e in entry_points(group="talaria.guidance") if e.name == name]
    if len(found) != 1:
        raise ValueError(f"guidance {name!r} is not installed; available: {guidance_names()}")
    algorithm = found[0].load()(**config)
    if not isinstance(algorithm, GuidanceAlgorithm):
        raise TypeError(f"{name!r} does not implement GuidanceAlgorithm")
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


def execute(scenario: Scenario, vehicle: Vehicle, plant: SimulationBackend | None = None) -> Run:
    truth = initial_truth(scenario, vehicle)
    if plant is None:
        plant = make_plant(scenario, vehicle)
    algorithm = make_guidance(scenario.guidance.algorithm, scenario.guidance.config)
    navigation = ideal_navigation(truth)

    def make_problem(tf: float) -> PoweredDescentProblem:
        return descent_problem(scenario, vehicle, navigation, tf)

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
        return run  # Nothing is flown without a valid plan.
    run.checks = constraint_checks(problem, reference) + propagation_checks(problem, reference)
    if not all(c.passed for c in run.checks):
        return run  # Nor with a plan that fails our checks, whatever guidance claims.

    plant.reset(truth)
    tracker = Tracker(reference, capability(vehicle, 0.0), scenario.control)
    period = scenario.control.period_ms * 1_000_000
    end_ns = round(reference.duration_s * NS_PER_S)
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
        )
    }

    def record(commanded: Any, applied: Any, saturated: bool) -> None:
        t = truth.time_ns / NS_PER_S
        r_ref, v_ref, _, _ = reference.sample(min(t, reference.duration_s))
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
            ),
            strict=True,
        ):
            log[key].append(value.tolist() if isinstance(value, np.ndarray) else value)

    event = PlantEvent.NONE
    while truth.time_ns < end_ns and event is PlantEvent.NONE:
        until = min(truth.time_ns + period, end_ns)
        command = tracker.command(ideal_navigation(truth), until)
        result = plant.advance(command, until)
        record(command.force_n, result.applied_force_n, result.saturated)
        truth, event = result.state, result.event
    record(np.zeros(3), np.zeros(3), False)
    run.telemetry = log

    miss = float(np.linalg.norm(truth.position_m - problem.target_position_m))
    speed = float(np.linalg.norm(truth.velocity_m_s - problem.target_velocity_m_s))
    gates = scenario.gates
    run.checks += [
        Check("flight: terminal position error", miss, gates.terminal_position_m, "m"),
        Check("flight: terminal velocity error", speed, gates.terminal_speed_m_s, "m/s"),
    ]
    on_target = all(c.passed for c in run.checks[-2:])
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
        randomness="none: this scenario type has no random inputs",
        telemetry_sha256=run.telemetry_sha256,
    )


def artefact(run: Run) -> dict[str, Any]:
    """The run.json document. The viewer and `replay` read this and nothing else."""
    reference = None
    if (t := run.solution.trajectory) is not None:
        reference = dict(
            time_s=t.time_s.tolist(),
            position_m=t.position_m.tolist(),
            velocity_m_s=t.velocity_m_s.tolist(),
            mass_kg=t.mass_kg.tolist(),
            # Thrust acceleration at both ends of each interval, linear between them.
            thrust_accel_start_m_s2=t.thrust_accel_start.tolist(),
            thrust_accel_end_m_s2=t.thrust_accel_end.tolist(),
        )
    d = run.solution.diagnostics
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
    )


def save(run: Run | Record, root: Path) -> Path:
    if isinstance(run, Record):
        document, out = run.document, root / run.directory_name
    else:
        document = artefact(run)
        inputs = json.dumps([document["scenario"], document["vehicle"]], sort_keys=True)
        key = hashlib.sha256(inputs.encode()).hexdigest()[:8]
        out = root / f"{run.scenario.name}-{run.scenario.guidance.algorithm}-{key}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "run.json").write_text(json.dumps(document, allow_nan=False))
    (out / "manifest.json").write_text(json.dumps(manifest(run), indent=2))
    return out
