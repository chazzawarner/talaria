from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml
from pydantic import ValidationError

from .config import Scenario, Vehicle, load, load_yaml
from .experiment import Run, execute, guidance_names, make_guidance, save
from .export import export
from .problems import pose, solve
from .record import RECORD_SCHEMA, Record
from .verification import Check

REPLAY_TOLERANCE = 1e-6  # SI units, for replay on a different machine or library build


def _report_checks(checks: list[Check]) -> None:
    for c in checks:
        mark = "pass" if c.passed else "FAIL"
        print(f"  {mark}  {c.name:<46}{c.value: .3e}  (limit {c.limit:g} {c.unit})")


def _report_record(record: Record) -> None:
    print(f"problem   {record.problem}: {record.scenario.name}")
    for key, value in record.results.items():
        print(f"          {key} = {value:.6g}")
    _report_checks(record.checks)
    print(f"outcome   {record.outcome}: {'PASS' if record.passed else 'FAIL'}")


def _report(run: Run) -> None:
    d = run.solution.diagnostics
    print(
        f"guidance  {run.scenario.guidance.algorithm}: {run.solution.status}  "
        f"tf={run.problem.final_time_s:.2f} s  solves={run.solves}  iterations={d.iterations}  "
        f"solver time={d.solve_time_s * 1e3:.1f} ms"
    )
    if d.message:
        print(f"          {d.message}")
    for key, value in d.metrics.items():
        print(f"          {key} = {value:.6g}")
    _report_checks(run.checks)
    if run.telemetry:
        used = run.vehicle.wet_mass_kg - run.telemetry["mass_kg"][-1]
        saturated = sum(run.telemetry["saturated"])
        print(f"flight    propellant used {used:.2f} kg, plant-saturated ticks {saturated}")
    print(f"outcome   {run.outcome}: {'PASS' if run.passed else 'FAIL'}")


def _run(args: argparse.Namespace) -> int:
    from .plots import save_plots

    if posed := pose(load_yaml(args.scenario)):
        if args.guidance:
            raise ValueError("--guidance only applies to landing scenarios")
        problem, posed_scenario = posed
        record = problem.execute(posed_scenario)
        out = save(record, args.out)
        problem.plot(record, out / "plots.png")
        _report_record(record)
        print(f"artefacts {out}")
        return 0 if record.passed else 1
    scenario, vehicle = load(args.scenario)
    if args.guidance and args.guidance != scenario.guidance.algorithm:
        # Another algorithm's options would be meaningless, so it starts from its defaults.
        guidance = scenario.guidance.model_copy(update={"algorithm": args.guidance, "config": {}})
        scenario = scenario.model_copy(update={"guidance": guidance})
    run = execute(scenario, vehicle)
    out = save(run, args.out)
    save_plots(run, out / "plots.png")
    _report(run)
    print(f"artefacts {out}")
    return 0 if run.passed else 1


def _validate(args: argparse.Namespace) -> int:
    if posed := pose(load_yaml(args.scenario)):
        print(f"valid: {posed[1].name}, {posed[0].name}")
        return 0
    scenario, vehicle = load(args.scenario)
    make_guidance(scenario.guidance.algorithm, scenario.guidance.config)
    print(f"valid: {scenario.name}, {vehicle.id}, {scenario.guidance.algorithm}")
    return 0


def _replay(args: argparse.Namespace) -> int:
    document = json.loads((args.run / "run.json").read_text())
    run: Run | Record
    if document["schema"] == RECORD_SCHEMA:
        run = solve(document["scenario"])
    else:
        # Records from before there was a choice were all flown on the analytic plant.
        document["scenario"]["truth"].setdefault("backend", "analytic")
        run = execute(
            Scenario.model_validate(document["scenario"]),
            Vehicle.model_validate(document["vehicle"]),
        )
    if document["telemetry"] == run.telemetry and document["outcome"] == run.outcome:
        print("identical: every telemetry value matches bit for bit")
        return 0
    worst = float("inf")
    if len(document["telemetry"].get("time_s", [])) == len(run.telemetry.get("time_s", [])):
        worst = max(
            float(np.abs(np.array(a, float) - np.array(run.telemetry[k], float)).max())
            for k, a in document["telemetry"].items()
        )
    same = worst <= REPLAY_TOLERANCE and document["outcome"] == run.outcome
    print(
        f"{'within tolerance' if same else 'DIFFERENT'}: largest difference {worst:.3e} "
        f"(tolerance {REPLAY_TOLERANCE:g}); outcome {document['outcome']} vs {run.outcome}"
    )
    return 0 if same else 1


def _export(args: argparse.Namespace) -> int:
    export(args.runs, args.out)
    print(f"exported {len(args.runs)} run(s) to {args.out}")
    return 0


def _view(args: argparse.Namespace) -> int:
    manifest = args.viewer / "Cargo.toml"
    if not manifest.exists():
        print(
            f"error: no viewer at {args.viewer}; run from the repository root or pass --viewer",
            file=sys.stderr,
        )
        return 2
    return subprocess.run(
        [
            "cargo",
            "run",
            "--quiet",
            "--manifest-path",
            str(manifest),
            "--",
            str((args.run / "run.json").resolve()),
            *args.viewer_args,
        ]
    ).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="talaria")
    commands = parser.add_subparsers(required=True)

    p = commands.add_parser("run", help="solve, fly, check and record a scenario")
    p.add_argument("scenario", type=Path)
    p.add_argument("--guidance", choices=guidance_names(), help="override the scenario's algorithm")
    p.add_argument("--out", type=Path, default=Path("runs"))
    p.set_defaults(handler=_run)

    p = commands.add_parser("validate", help="check a scenario without solving it")
    p.add_argument("scenario", type=Path)
    p.set_defaults(handler=_validate)

    p = commands.add_parser("replay", help="re-execute a recorded run and compare telemetry")
    p.add_argument("run", type=Path)
    p.set_defaults(handler=_replay)

    p = commands.add_parser("export", help="bundle recorded runs into one zip of open formats")
    p.add_argument("runs", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(handler=_export)

    p = commands.add_parser("view", help="open a recorded run in the 3D viewer")
    p.add_argument("run", type=Path)
    p.add_argument("--viewer", type=Path, default=Path("viewer"))
    p.add_argument("viewer_args", nargs="*", help="after --, passed to the viewer")
    p.set_defaults(handler=_view)

    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except (ValidationError, ValueError, TypeError, OSError, yaml.YAMLError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
