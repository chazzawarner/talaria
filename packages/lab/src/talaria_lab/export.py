"""Bundle recorded runs for use elsewhere: CSV, YAML, JSON, Markdown and PNG in one zip.

Reads run directories only. Nothing is recomputed, so an export says what was recorded.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import yaml

from .interchange import normalize_record
from .record import RECORD_SCHEMA

AXES = ("east", "north", "up")
UNITS = ("_rad_s", "_n_m_s", "_m_s2", "_m_s", "_n_m", "_n_s", "_m", "_n")


def _csv(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def _components(name: str, size: int) -> Sequence[str]:
    if name.endswith("quaternion"):
        return "wxyz"
    return "xyz" if size == 3 else [str(i) for i in range(1, size + 1)]


def _columns_csv(columns: dict[str, list[Any]], axes: Sequence[str] | None = AXES) -> str:
    """Columnar data to CSV. Vectors become one column per axis; short columns end in blanks.

    Without `axes`, vectors may be of any length and get plain component names.
    """
    header: list[str] = []
    flat: list[list[Any]] = []
    for name, values in columns.items():
        if values and isinstance(values[0], list):
            stem = next((u for u in UNITS if name.endswith(u)), "")
            base = name.removesuffix(stem)
            names = axes or _components(name, len(values[0]))
            header += [f"{base}_{axis}{stem}" for axis in names]
            flat += [[v[i] for v in values] for i in range(len(names))]
        else:
            header.append(name)
            flat.append([int(v) if isinstance(v, bool) else v for v in values])
    length = max((len(c) for c in flat), default=0)
    rows = ([c[k] if k < len(c) else "" for c in flat] for k in range(length))
    return _csv(header, rows)


def _propellant_used(run: dict[str, Any]) -> float | None:
    mass = run["telemetry"].get("mass_kg")
    return mass[0] - mass[-1] if mass else None


def _bullets(items: Iterable[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def _check_rows(run: dict[str, Any]) -> str:
    return "\n".join(
        f"| {c['name']} | {c['value']:.3e} | {c['limit']:g} | {c['unit']} "
        f"| {'pass' if c['passed'] else '**FAIL**'} |"
        for c in run["checks"]
    )


def _provenance(manifest: dict[str, Any]) -> str:
    versions = ", ".join(f"{k} {v}" for k, v in manifest["packages"].items())
    commit = manifest["git_commit"] or "unknown"
    if manifest["git_dirty"]:
        commit += " with local changes"
    return f"Created {manifest['created_utc']}, commit {commit}.\n{versions}."


def _settings(backend: dict[str, Any]) -> str:
    shown = {k: v for k, v in backend.items() if k not in ("backend", "equations", "assumptions")}
    return _bullets(f"{k}: {v}" for k, v in shown.items())


def _record_report(run: dict[str, Any], manifest: dict[str, Any]) -> str:
    """For every problem but landing."""
    scenario, backend, guidance = run["scenario"], run["backend"], run["guidance"]
    plan = ""
    if guidance:
        facts = {k: v for k, v in guidance.items() if k != "reference"}
        plan = f"\n## Guidance\n\n{_bullets(f'{k}: {v}' for k, v in facts.items())}\n"
    verdict = "all checks passed" if run["passed"] else "**did not pass**"
    return f"""# {scenario["name"]}: {run["outcome"]}, {verdict}

{scenario["description"]}

Problem: {run["problem"]}.

## Results

{_bullets(f"{k}: {v:.6g}" for k, v in run["results"].items()) or "Nothing was flown."}
{plan}
## What was physically simulated

Backend `{backend["backend"]}`:

{_bullets(f"`{e}`" for e in backend["equations"])}

Assumptions:

{_bullets(backend["assumptions"])}

Settings:

{_settings(backend)}

## Checks

| Check | Value | Limit | Unit | |
|---|---|---|---|---|
{_check_rows(run) or "| none | | | | |"}

## Files

- `scenario.yaml`: the input. `talaria run scenario.yaml` repeats this run.
- `telemetry.csv`: what was flown. SI units. A row's commands act until the next row.
- `plan.csv`, if there was a plan.
- `checks.csv`, `plots.png`, `run.json` (the complete record), `manifest.json`.

{_provenance(manifest)}
"""


def _navigation(scenario: dict[str, Any]) -> str:
    errors = scenario.get("navigation")
    if not errors:
        return "ideal navigation"
    parts = (
        f"{errors[kind]['position_m']:g} m and {errors[kind]['velocity_m_s']:g} m/s {how}"
        for kind, how in (("noise", "drawn for every reading"), ("bias", "kept all flight"))
    )
    return f"navigation with errors along each axis of (one standard deviation) {', '.join(parts)}"


def _report(run: dict[str, Any], manifest: dict[str, Any]) -> str:
    scenario, vehicle, guidance = run["scenario"], run["vehicle"], run["guidance"]
    backend, diagnostics = run["backend"], guidance["diagnostics"]
    verdict = "all checks passed" if run["passed"] else "**did not pass**"
    used = _propellant_used(run)
    return f"""# {scenario["name"]}: {run["outcome"]}, {verdict}

{scenario["description"]}

| | |
|---|---|
| Vehicle | {vehicle["id"]}, {vehicle["dry_mass_kg"] + vehicle["initial_propellant_kg"]:g} kg |
| Guidance | {guidance["algorithm"]}: {guidance["status"]} {diagnostics["message"]} |
| Final time | {guidance["final_time_s"]:.3f} s, from {guidance["solves"]} solve(s) |
| Propellant used | {"nothing was flown" if used is None else f"{used:.3f} kg"} |

## What was physically simulated

Backend `{backend["backend"]}`:

{_bullets(f"`{e}`" for e in backend.get("equations", ["not recorded"]))}

Assumptions:

{_bullets(backend.get("assumptions", ["not recorded"]))}

Settings:

{_settings(backend)}

Guidance predicted with gravity {scenario["guidance"]["gravity_m_s2"]} m/s^2 and saw
{_navigation(scenario)}. Commands were issued every {scenario["control"]["period_ms"]} ms.

## Checks

| Check | Value | Limit | Unit | |
|---|---|---|---|---|
{_check_rows(run) or "| none: nothing was flown | | | | |"}

## Files

- `scenario.yaml`, `vehicle.yaml`: inputs. `talaria run scenario.yaml` repeats this run.
- `telemetry.csv`: flown states and forces, one row per command. SI units, frame
  `{scenario["frame"]}`. A row's force acts until the next row.
- `plan.csv`: the guidance solution at its nodes. Thrust acceleration is linear from
  `start` to `end` over the interval that begins at the row.
- `checks.csv`, `plots.png`, `run.json` (the complete record), `manifest.json`.

{_provenance(manifest)}
"""


def _bundle(run: dict[str, Any], manifest: dict[str, Any]) -> dict[str, str]:
    general = run["schema"] == RECORD_SCHEMA
    scenario = run["scenario"] if general else run["scenario"] | {"vehicle": "vehicle.yaml"}
    files = {
        "report.md": (_record_report if general else _report)(run, manifest),
        "interchange.json": json.dumps(normalize_record(run, manifest), indent=2, allow_nan=False),
        "scenario.yaml": yaml.safe_dump(scenario, sort_keys=False),
        "checks.csv": _csv(
            ("name", "value", "limit", "unit", "passed"),
            [
                (c["name"], c["value"], c["limit"], c["unit"], int(c["passed"]))
                for c in run["checks"]
            ],
        ),
    }
    if not general:
        files["vehicle.yaml"] = yaml.safe_dump(run["vehicle"], sort_keys=False)
    axes = None if general else AXES
    if run["telemetry"]:
        files["telemetry.csv"] = _columns_csv(run["telemetry"], axes)
    if run["guidance"] and run["guidance"].get("reference"):
        files["plan.csv"] = _columns_csv(run["guidance"]["reference"], axes)
    return files


def _summary(name: str, run: dict[str, Any]) -> tuple[Any, ...]:
    verdict = (run["outcome"], int(run["passed"]))
    guidance = run["guidance"]
    if run["schema"] == RECORD_SCHEMA:
        planned = (guidance["algorithm"], guidance["status"]) if guidance else ("", "")
        end = run["telemetry"]["time_s"][-1] if run["telemetry"] else None
        return (name, run["scenario"]["name"], run["problem"], *planned, *verdict, end, None, None)
    return (
        name,
        run["scenario"]["name"],
        run["vehicle"]["id"],
        guidance["algorithm"],
        guidance["status"],
        *verdict,
        guidance["final_time_s"],
        _propellant_used(run),
        guidance["diagnostics"]["solve_time_s"],
    )


def export(runs: Sequence[Path], destination: Path) -> None:
    """Write `destination` (a new zip) with a folder per run and a summary.csv across them."""
    names = [path.resolve().name for path in runs]
    if len(set(names)) != len(names):
        raise ValueError("two of the runs have the same directory name")
    summary = []
    entries: list[tuple[str, str | Path]] = []
    for name, path in zip(names, runs, strict=True):
        run = json.loads((path / "run.json").read_text())
        manifest = json.loads((path / "manifest.json").read_text())
        entries += [(f"{name}/{file}", text) for file, text in _bundle(run, manifest).items()]
        for file in ("run.json", "manifest.json", "plots.png"):
            if (path / file).exists():
                entries.append((f"{name}/{file}", path / file))
        summary.append(_summary(name, run))
    header = (
        "run", "scenario", "vehicle_or_problem", "guidance", "guidance_status", "outcome", "passed",
        "final_time_s", "propellant_used_kg", "solver_time_s",
    )  # fmt: skip
    entries.append(("summary.csv", _csv(header, summary)))
    # Mode "x": never overwrite an earlier export.
    with zipfile.ZipFile(destination, "x", zipfile.ZIP_DEFLATED) as bundle:
        for name, content in entries:
            if isinstance(content, Path):
                bundle.write(content, name)
            else:
                bundle.writestr(name, content)
