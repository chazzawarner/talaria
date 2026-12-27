"""Read-only interoperability envelope for both historical run schemas.

No simulation, unit conversion, or coordinate transformation takes place here.
"""

from __future__ import annotations

import math
from typing import Any

ENVELOPE_SCHEMA = "talaria.interchange/1"
RUN_SCHEMA = "talaria.run/1"
RECORD_SCHEMA = "talaria.record/1"

# A suffix is a convention in existing files, not an independently verified unit.
UNITS = {
    "_m_s2": "m/s^2", "_rad_s": "rad/s", "_deg_s": "deg/s", "_m_s": "m/s",
    "_n_m": "N*m", "_kg": "kg", "_deg": "deg", "_rad": "rad",
    # Without these, the end of the name alone would be read, as "s" or "m/s".
    "_kg_s": "kg/s", "_n_s": "N*s", "_n_m_s": "N*m*s",
    "_m": "m", "_s": "s", "_n": "N", "_j": "J",
}


def _number(value: Any) -> bool:
    if type(value) not in (float, int):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _shape(value: Any) -> list[int]:
    if isinstance(value, list):
        shapes = [_shape(part) for part in value]
        if shapes and any(s != shapes[0] for s in shapes):
            raise ValueError("ragged telemetry row")
        return [len(value), *(shapes[0] if shapes else [])]
    if not (_number(value) or isinstance(value, bool)):
        raise ValueError("non-numeric or nonfinite telemetry")
    return []


def _signal(name: str, rows: list[Any]) -> dict[str, Any]:
    shape = _shape(rows[0]) if rows else None
    if any(_shape(row) != shape for row in rows):
        raise ValueError(f"inconsistent row shape: {name}")
    unit = next((UNITS[s] for s in sorted(UNITS, key=len, reverse=True) if name.endswith(s)), None)
    return {
        "row_shape": shape,
        "unit": unit,
        "unit_source": "name_suffix" if unit is not None else "unknown",
        # The scenario's frame is not necessarily the frame of every vector.
        "frame": None,
    }


def normalize_record(
    run: dict[str, Any], manifest: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Describe a recorded run without rewriting or claiming to reverify its evidence.

    The source document remains the authoritative replay input; preserve it beside
    this envelope. Reject unsupported versions and malformed core fields.
    """
    schema = run.get("schema")
    if schema not in (RUN_SCHEMA, RECORD_SCHEMA):
        raise ValueError(f"unknown record schema: {schema}")
    scenario = run.get("scenario")
    if not isinstance(scenario, dict) or not isinstance(scenario.get("name"), str):
        raise ValueError("missing scenario name")
    problem = "landing" if schema == RUN_SCHEMA else run.get("problem")
    if not isinstance(problem, str) or not problem:
        raise ValueError("missing problem")
    passed, outcome, checks = run.get("passed"), run.get("outcome"), run.get("checks")
    if not isinstance(passed, bool) or not isinstance(outcome, str) or not isinstance(checks, list):
        raise ValueError("missing recorded verdict")
    for check in checks:
        if (
            not isinstance(check, dict)
            or not isinstance(check.get("name"), str)
            or not isinstance(check.get("passed"), bool)
        ):
            raise ValueError("malformed recorded check")
    failed = sum(not c["passed"] for c in checks)
    if passed and failed:
        status = "contradictory"
    elif not checks:
        status = "unverified"
    else:
        status = "passed" if passed else "failed"
    telemetry = run.get("telemetry")
    if not isinstance(telemetry, dict):
        raise ValueError("missing telemetry table")
    times = telemetry.get("time_s", [])
    if not isinstance(times, list) or not all(_number(t) for t in times):
        raise ValueError("invalid time_s")
    if any(b < a for a, b in zip(times, times[1:], strict=False)):
        raise ValueError("time runs backwards")
    signals: dict[str, Any] = {}
    for name, rows in telemetry.items():
        if not isinstance(name, str) or not isinstance(rows, list) or len(rows) != len(times):
            raise ValueError(f"invalid telemetry column: {name}")
        signals[name] = _signal(name, rows)
    frame = scenario.get("frame")
    if frame is not None and not isinstance(frame, str):
        raise ValueError("invalid scenario frame")
    return {
        "schema": ENVELOPE_SCHEMA,
        "source_schema": schema,
        "scenario": scenario["name"],
        "problem": problem,
        "outcome": outcome,
        "verdict": {
            "reported_passed": passed,
            "status": status,
            "checks_total": len(checks),
            "checks_failed": failed,
        },
        "time": {
            "column": "time_s" if "time_s" in telemetry else None,
            "unit": "s" if "time_s" in telemetry else None,
            "basis": "elapsed_simulation" if "time_s" in telemetry else "unknown",
            "epoch": None,
            "time_system": None,
        },
        "scenario_frame": frame,
        "telemetry_rows": len(times),
        "signals": signals,
        "provenance": {key: (manifest or {}).get(key) for key in (
            "created_utc", "git_commit", "git_dirty", "uv_lock_sha256", "python",
            "platform", "packages", "randomness", "telemetry_sha256"
        )},
        "provenance_verified": False,
    }
