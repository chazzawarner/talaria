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

AXES = ("east", "north", "up")


def _csv(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def _columns_csv(columns: dict[str, list[Any]]) -> str:
    """Columnar data to CSV. Vectors become one column per axis; short columns end in blanks."""
    header: list[str] = []
    flat: list[list[Any]] = []
    for name, values in columns.items():
        if values and isinstance(values[0], list):
            stem = next(u for u in ("_m_s2", "_m_s", "_m", "_n") if name.endswith(u))
            base = name.removesuffix(stem)
            header += [f"{base}_{axis}{stem}" for axis in AXES]
            flat += [[v[i] for v in values] for i in range(3)]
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


def _report(run: dict[str, Any], manifest: dict[str, Any]) -> str:
    scenario, vehicle, guidance = run["scenario"], run["vehicle"], run["guidance"]
    backend, diagnostics = run["backend"], guidance["diagnostics"]
    verdict = "all checks passed" if run["passed"] else "**did not pass**"
    used = _propellant_used(run)
    settings = {
        k: v for k, v in backend.items() if k not in ("backend", "equations", "assumptions")
    }
    checks = "\n".join(
        f"| {c['name']} | {c['value']:.3e} | {c['limit']:g} | {c['unit']} "
        f"| {'pass' if c['passed'] else '**FAIL**'} |"
        for c in run["checks"]
    )
    versions = ", ".join(f"{k} {v}" for k, v in manifest["packages"].items())
    commit = manifest["git_commit"] or "unknown"
    if manifest["git_dirty"]:
        commit += " with local changes"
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

{_bullets(f"{k}: {v}" for k, v in settings.items())}

Guidance predicted with gravity {scenario["guidance"]["gravity_m_s2"]} m/s^2 and saw ideal
navigation. Commands were issued every {scenario["control"]["period_ms"]} ms.

## Checks

| Check | Value | Limit | Unit | |
|---|---|---|---|---|
{checks or "| none: nothing was flown | | | | |"}

## Files

- `scenario.yaml`, `vehicle.yaml`: inputs. `talaria run scenario.yaml` repeats this run.
- `telemetry.csv`: flown states and forces, one row per command. SI units, frame
  `{scenario["frame"]}`. A row's force acts until the next row.
- `plan.csv`: the guidance solution at its nodes. Thrust acceleration is linear from
  `start` to `end` over the interval that begins at the row.
- `checks.csv`, `plots.png`, `run.json` (the complete record), `manifest.json`.

Created {manifest["created_utc"]}, commit {commit}.
{versions}.
"""


def _bundle(run: dict[str, Any], manifest: dict[str, Any]) -> dict[str, str]:
    scenario = run["scenario"] | {"vehicle": "vehicle.yaml"}
    checks = run["checks"]
    files = {
        "report.md": _report(run, manifest),
        "scenario.yaml": yaml.safe_dump(scenario, sort_keys=False),
        "vehicle.yaml": yaml.safe_dump(run["vehicle"], sort_keys=False),
        "checks.csv": _csv(
            ("name", "value", "limit", "unit", "passed"),
            [(c["name"], c["value"], c["limit"], c["unit"], int(c["passed"])) for c in checks],
        ),
    }
    if run["telemetry"]:
        files["telemetry.csv"] = _columns_csv(run["telemetry"])
    if run["guidance"]["reference"]:
        files["plan.csv"] = _columns_csv(run["guidance"]["reference"])
    return files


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
        guidance = run["guidance"]
        summary.append(
            (
                name,
                run["scenario"]["name"],
                run["vehicle"]["id"],
                guidance["algorithm"],
                guidance["status"],
                run["outcome"],
                int(run["passed"]),
                guidance["final_time_s"],
                _propellant_used(run),
                guidance["diagnostics"]["solve_time_s"],
            )
        )
    header = (
        "run", "scenario", "vehicle", "guidance", "guidance_status", "outcome", "passed",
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
