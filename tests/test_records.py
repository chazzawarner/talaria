"""Running, replaying and exporting work the same for every problem after landing."""

import csv
import io
import json
import zipfile

import pytest
import yaml
from conftest import ROOT
from talaria_lab import cli, plugins
from talaria_lab.problems import PROBLEMS, solve
from talaria_lab.record import Record, ScenarioBase
from talaria_lab.verification import Check

SCENARIOS = {
    "touchdown": "mars_touchdown",
    "docking": "docking",
    "attitude_landing": "szmuk2018_in_plane",
    "rendezvous": "carter1991_case3",
    "lunar_landing": "blue_ghost_m1",
}


def test_every_problem_has_a_scenario_here():
    assert {p.name for p in PROBLEMS.values()} == set(SCENARIOS)


@pytest.mark.parametrize("name", SCENARIOS.values())
def test_run_replay_tamper_and_export(name, tmp_path, capsys):
    path = str(ROOT / "scenarios" / f"{name}.yaml")
    assert cli.main(["validate", path]) == 0
    assert cli.main(["run", path, "--out", str(tmp_path / "runs")]) == 0
    (out,) = (tmp_path / "runs").iterdir()
    assert {p.name for p in out.iterdir()} == {"run.json", "manifest.json", "plots.png"}
    capsys.readouterr()
    assert cli.main(["replay", str(out)]) == 0
    assert "bit for bit" in capsys.readouterr().out

    assert cli.main(["export", str(out), "--out", str(tmp_path / "x.zip")]) == 0
    with zipfile.ZipFile(tmp_path / "x.zip") as bundle:
        files = {n.split("/")[-1]: bundle.read(n) for n in bundle.namelist()}
    document = json.loads((out / "run.json").read_text())
    assert yaml.safe_load(files["scenario.yaml"]) == document["scenario"]
    rows = list(csv.DictReader(io.StringIO(files["telemetry.csv"].decode())))
    assert len(rows) == len(document["telemetry"]["time_s"])
    assert float(rows[-1]["time_s"]) == document["telemetry"]["time_s"][-1]
    (summary,) = csv.DictReader(io.StringIO(files["summary.csv"].decode()))
    for name, axes in (("position", "xyz"), ("quaternion", "wxyz")):
        unit = "_m" if name == "position" else ""
        values = document["telemetry"].get(name + unit)
        if values:
            assert [float(rows[5][f"{name}_{a}{unit}"]) for a in axes] == values[5]
    if document["guidance"]:
        plan = list(csv.DictReader(io.StringIO(files["plan.csv"].decode())))
        assert len(plan) == len(document["guidance"]["reference"]["time_s"])
        assert summary["guidance"] == document["guidance"]["algorithm"]
    assert "all checks passed" in files["report.md"].decode()
    assert (summary["outcome"], summary["passed"]) == (document["outcome"], "1")

    document["telemetry"]["time_s"][3] += 0.01
    (out / "run.json").write_text(json.dumps(document))
    assert cli.main(["replay", str(out)]) == 1


def test_passing_needs_the_right_outcome_and_checks_that_all_pass():
    scenario = ScenarioBase(schema="x/1", name="x")
    good, bad = Check("a", 1, 2, ""), Check("b", 3, 2, "")

    def passed(achieved, checks):
        return Record("x", scenario, "done", achieved, checks, {}).passed

    assert passed(True, [good])
    assert not passed(True, []) and not passed(False, [good]) and not passed(True, [good, bad])


def test_unknown_problems_are_refused():
    with pytest.raises(ValueError, match="touchdown"):
        solve({"schema": "talaria.nonsense/1"})


def test_landing_guidance_cannot_be_forced_on_another_problem(capsys):
    path = str(ROOT / "scenarios/mars_touchdown.yaml")
    assert cli.main(["run", path, "--guidance", "gfold"]) == 2
    assert "landing" in capsys.readouterr().err


@pytest.mark.parametrize("group", ["guidance", "attitude_guidance", "impulsive_guidance"])
def test_guidance_must_be_installed_and_of_the_right_kind(group):
    (*_, name) = plugins.names(f"talaria.{group}")
    with pytest.raises(ValueError, match=f"not installed; available.*{name}"):
        plugins.load(f"talaria.{group}", "nope", {}, object)

    class Other:
        pass

    with pytest.raises(TypeError, match="does not implement Other"):
        plugins.load(f"talaria.{group}", name, {}, Other)
