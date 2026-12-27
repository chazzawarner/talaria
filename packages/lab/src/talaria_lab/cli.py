from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import yaml
from pydantic import ValidationError

from . import campaign, describe, formal
from .config import Scenario, Vehicle, load, load_yaml
from .experiment import Run, artefact, execute, guidance_names, make_guidance, save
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
    from .plots import save_plots  # slow to load, so not before the scenario is accepted

    save_plots(run, out / "plots.png")
    _report(run)
    print(f"artefacts {out}")
    return 0 if run.passed else 1


def _campaign(args: argparse.Namespace) -> int:
    plan, inputs = campaign.read(args.campaign)
    if args.only is not None:
        run = campaign.fly(campaign.member(plan, inputs, args.only)[0])
        out = save(run, args.out)
        _report_record(run) if isinstance(run, Record) else _report(run)
        print(f"artefacts {out}")
        return 0 if run.passed else 1
    if args.runs:
        plan = plan.model_copy(update={"runs": args.runs})
    document = campaign.conduct(plan, inputs, args.jobs)
    out = campaign.save(document, args.out)
    from .plots import save_campaign_plots

    save_campaign_plots(document, out / "plots.png")
    s = document["summary"]
    rate = s["pass_rate"]
    print(
        f"campaign  {plan.name}: {s['passed']} of {s['runs']} passed, "
        f"{rate['value']:.1%} (95% interval {rate['low']:.1%} to {rate['high']:.1%})"
    )
    for f in s["failures"]:
        which = ", ".join(map(str, f["examples"]))
        print(f"  {f['runs']:>5}  {f['outcome']}: {f['reason']} (runs {which})")
    for name, x in s["results"].items():
        low, mid, high = (x["quantiles"][q]["value"] for q in ("0.05", "0.5", "0.95"))
        print(f"          {name} = {mid:.4g} (5% to 95%: {low:.4g} to {high:.4g})")
    if zone := s["landing_zone"]:
        for e in zone["ellipses"]:
            a, b = e["semi_axes_m"]
            print(
                f"          {e['chance']:.0%} landing zone: {2 * a:.3g} m by {2 * b:.3g} m, "
                f"holding {e['inside']:.1%} of these landings"
            )
    print(f"artefacts {out}")
    return 0 if document["enough"] else 1


def _describe(args: argparse.Namespace) -> int:
    described = describe.describe(describe.read(args.target))
    print(json.dumps(described) if args.json else describe.markdown(described), end="")
    return 0


def _accept(args: argparse.Namespace) -> int:
    from . import acceptance  # needed by nothing else, and it loads the other problems' checks

    if args.target:
        raise ValueError("--self and --plugin take no scenario: verify it on its own")
    config = yaml.safe_load(args.config) if args.config else {}
    if not isinstance(config, dict) or (config and not args.plugin):
        raise ValueError("--config is a mapping, such as '{segments: 60}', and goes with --plugin")
    good, name, document = True, "self", {}
    if args.plugin:
        result = acceptance.accept(args.plugin, config)
        print(f"plugin    {result.plugin['name']} ({result.plugin['group']})")
        for f in result.findings:
            print(f"  {f.status:<8}{f.question:<42}{f.detail}")
        warned = " with warnings" if any(f.status == "warn" for f in result.findings) else ""
        good, name, document = result.verdict == "accepted", args.plugin, result.document
    if args.itself:
        planted = acceptance.check_the_checks()
        caught = sum(p.caught for p in planted)
        for p in planted:
            print(f"  {'pass' if p.caught else 'FAIL':<8}{p.name:<22}{p.question or 'no fault'}")
        print(f"self      {caught} of {len(planted)} planted plugins were judged as they should be")
        good = good and caught == len(planted)
        document["schema"] = acceptance.SCHEMA
        document["planted"] = [
            dict(name=p.name, expected=p.question or None, caught=p.caught) for p in planted
        ]
    if args.plugin:
        print(f"verdict   {document['verdict'].upper()}{warned}")
    out = args.out / ("acceptance-" + re.sub(r"[^\w.-]+", "-", name))
    out.mkdir(parents=True, exist_ok=True)
    (out / "acceptance.json").write_text(json.dumps(document, indent=2, sort_keys=True))
    print(f"artefacts {out}")
    return 0 if good else 1


def _verify(args: argparse.Namespace) -> int:
    if args.setup:
        formal.setup()
        print("ready")
    if args.itself or args.plugin:
        return _accept(args)
    if args.config:
        raise ValueError("--config goes with --plugin")
    if not args.target:
        if args.setup:
            return 0
        raise ValueError("name a scenario or a recorded run")
    if args.target.is_dir():
        document, out = json.loads((args.target / "run.json").read_text()), args.target
    else:
        run: Run | Record
        if posed := pose(load_yaml(args.target)):
            run = posed[0].execute(posed[1])
        else:
            run = execute(*load(args.target))
        document = run.document if isinstance(run, Record) else artefact(run)
        out = save(run, args.out)
    checks = document["checks"]
    failed = [c["name"] for c in checks if not c["passed"]]
    said = f"{len(checks) - len(failed)} of {len(checks)} passed, {document['outcome']}"
    evidence = [
        formal.Evidence(
            "Checks: plan and flight",
            "pass" if document["passed"] else "fail",
            said + (f"; first failure: {failed[0]}" if failed else ""),
        ),
        formal.orders(document),
        formal.trace(document),
        formal.proof(document),
    ]
    for e in evidence:
        print(f"  {e.status:<8}{e.question:<42}{e.detail}")
    (out / "evidence.json").write_text(json.dumps([vars(e) for e in evidence], indent=2))
    print(f"artefacts {out}")
    return 1 if any(e.status == "fail" for e in evidence) else 0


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

    p = commands.add_parser("campaign", help="fly a scenario many times with its numbers varied")
    p.add_argument("campaign", type=Path)
    p.add_argument("--runs", type=int, help="fly this many instead")
    p.add_argument("--only", type=int, metavar="N", help="fly run N alone and record it in full")
    p.add_argument("--jobs", type=int, help="how many at once; half the processors by default")
    p.add_argument("--out", type=Path, default=Path("runs"))
    p.set_defaults(handler=_campaign)

    p = commands.add_parser("describe", help="say what a scenario asks, and of what craft")
    p.add_argument("target", type=Path, help="a scenario file or a recorded run")
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=_describe)

    p = commands.add_parser("verify", help="gather evidence on a scenario or a recorded run")
    p.add_argument("target", type=Path, nargs="?")
    p.add_argument("--setup", action="store_true", help="fetch TLC and Lean first")
    p.add_argument("--plugin", metavar="NAME", help="examine an installed plugin instead")
    p.add_argument("--config", metavar="YAML", help="the plugin's settings, as in a scenario")
    p.add_argument(
        "--self", dest="itself", action="store_true", help="show that planted faults are caught"
    )
    p.add_argument("--out", type=Path, default=Path("runs"))
    p.set_defaults(handler=_verify)

    p = commands.add_parser("replay", help="re-execute a recorded run and compare telemetry")
    p.add_argument("run", type=Path)
    p.set_defaults(handler=_replay)

    p = commands.add_parser("export", help="bundle recorded runs into one zip of open formats")
    p.add_argument("runs", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(handler=_export)

    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except (ValidationError, ValueError, TypeError, OSError, yaml.YAMLError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
