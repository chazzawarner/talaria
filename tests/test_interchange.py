"""Fast record interchange tests: no simulator runs."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from talaria_lab.export import _bundle
from talaria_lab.interchange import normalize_record

FIXTURES = Path(__file__).resolve().parents[1] / "ui" / "tests" / "fixtures"


def sample(schema="talaria.record/1"):
    return {
        "schema": schema, "problem": "demo", "scenario": {"name": "example"},
        "outcome": "done", "passed": True, "checks": [{"name": "valid", "passed": True}],
        "telemetry": {
            "time_s": [0.0, 1.0], "temperature": [10, 11], "position_m": [[1, 2, 3], [4, 5, 6]],
        },
    }


@pytest.mark.parametrize("schema", ["talaria.run/1", "talaria.record/1"])
def test_normalized_envelope_is_read_only(schema):
    run = sample(schema)
    before = deepcopy(run)
    meta = normalize_record(run, {"created_utc": "2026-01-01T00:00:00Z"})
    assert run == before
    assert json.loads(json.dumps(meta, allow_nan=False)) == meta
    assert meta["source_schema"] == schema
    assert meta["problem"] == ("landing" if schema == "talaria.run/1" else "demo")
    assert meta["verdict"]["status"] == "passed"
    assert meta["time"]["epoch"] is None
    assert meta["time"]["time_system"] is None
    assert meta["provenance"]["created_utc"] == "2026-01-01T00:00:00Z"
    assert not meta["provenance_verified"]
    assert meta["scenario_frame"] is None
    assert meta["signals"]["position_m"] == {
        "unit": "m", "unit_source": "name_suffix", "frame": None, "row_shape": [3],
    }
    assert meta["signals"]["temperature"]["unit"] is None


@pytest.mark.parametrize(
    "passed, checks, status",
    [
        (True, [], "unverified"),
        (True, [{"name": "a", "passed": False}], "contradictory"),
        (False, [{"name": "a", "passed": True}], "failed"),
        (False, [], "unverified"),
    ],
)
def test_verdict(passed, checks, status):
    run = sample()
    run.update(passed=passed, checks=checks)
    meta = normalize_record(run)
    assert meta["verdict"]["status"] == status
    assert meta["verdict"]["reported_passed"] is passed


@pytest.mark.parametrize(
    "change",
    [
        {"schema": "talaria.record/2"},
        {"problem": None},
        {"checks": [{"name": "a", "passed": 1}]},
        {"telemetry": {"time_s": [1, 0]}},
        {"telemetry": {"time_s": [False]}},
        {"telemetry": {"time_s": [0, 1], "x": [2]}},
        {"telemetry": {"time_s": [0, 1], "x": [[2], [2, 3]]}},
        {"telemetry": {"time_s": [0], "x": [float("nan")]}},
        {"telemetry": {"time_s": [0], "x": [float("inf")]}},
    ],
)
def test_invalid_input_is_refused(change):
    run = sample() | change
    with pytest.raises(ValueError):
        normalize_record(run)


@pytest.mark.parametrize(
    "name, schema, passed",
    [
        ("mars_descent_min_fuel-gfold-29dbdb85", "talaria.run/1", True),
        ("mars_descent_infeasible-gfold-6ec842fd", "talaria.run/1", False),
        ("crew_dragon_demo2-76cdcc81", "talaria.record/1", True),
        ("crew_dragon_off_centre-0cd1371c", "talaria.record/1", False),
    ],
)
def test_real_recorded_fixtures(name, schema, passed):
    run = json.loads((FIXTURES / f"{name}.json").read_text())
    meta = normalize_record(run)
    assert meta["source_schema"] == schema
    assert meta["verdict"]["reported_passed"] is passed
    assert meta["telemetry_rows"] == len(run["telemetry"].get("time_s", []))
    assert set(meta["signals"]) == set(run["telemetry"])
    assert meta["provenance"]["git_commit"] is None


def test_the_unit_is_the_whole_one_and_not_the_end_of_it():
    units = {}
    for path in FIXTURES.glob("*.json"):
        run = json.loads(path.read_text())
        units |= {name: s["unit"] for name, s in normalize_record(run)["signals"].items()}
    assert units["flow_kg_s"] == "kg/s"
    assert units["momentum_n_s"] == "N*s"
    assert units["angular_momentum_n_m_s"] == "N*m*s"
    assert units["energy_j"] == "J"
    # The rest are times, and nothing else that happens to end in a second.
    assert {name for name, unit in units.items() if unit == "s"} == {"time_s", "plan_start_s"}


@pytest.mark.parametrize(
    "name",
    ["mars_descent_infeasible-gfold-6ec842fd", "crew_dragon_demo2-76cdcc81"],
)
def test_export_adds_the_same_envelope(name):
    run = json.loads((FIXTURES / f"{name}.json").read_text())
    manifest = {"created_utc": "unknown", "git_commit": None, "git_dirty": None, "packages": {}}
    files = _bundle(run, manifest)
    assert json.loads(files["interchange.json"]) == normalize_record(run, manifest)
    assert "scenario.yaml" in files and "checks.csv" in files and "report.md" in files
    assert ("telemetry.csv" in files) == bool(run["telemetry"])
