"""The slice end to end: seams, failure handling, reproducibility."""

import json
import re
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest
from conftest import ROOT
from talaria_contracts import GuidanceStatus
from talaria_lab import cli, experiment
from talaria_lab.experiment import execute, guidance_names
from talaria_lab.export import export
from talaria_lab.plant import PointMassPlant
from talaria_lab.plots import save_plots


@pytest.mark.parametrize(
    "name",
    ["mars_descent", "mars_descent_min_fuel", "mars_descent_off_nominal", "blackmore2010_case1"],
)
def test_scenario_passes_every_check(scenario, name):
    run = execute(*scenario(name))
    assert run.passed, (run.outcome, [c for c in run.checks if not c.passed])


def test_time_search_finds_the_published_optimum(scenario):
    """The feasible window with 400 kg is about 1 s wide inside a 40 s search range."""
    run = execute(*scenario("blackmore2010_case1"))
    assert run.problem.final_time_s == pytest.approx(78.4, abs=1.0)


def test_time_search_returns_the_cheapest_plan(scenario):
    s, v = scenario("mars_descent_min_fuel")
    run = execute(s, v)
    best = run.problem.final_time_s
    assert run.solution.trajectory.duration_s == pytest.approx(best)
    guidance = experiment.make_guidance(s.guidance.algorithm, s.guidance.config)
    for tf in (best - 0.3, best + 0.3):
        other = guidance.solve(replace(run.problem, final_time_s=tf)).trajectory
        assert other is None or other.mass_kg[-1] <= run.solution.trajectory.mass_kg[-1]


def test_running_dry_is_reported_as_such(scenario):
    """A plant that burns faster than guidance believed empties the tank before landing."""
    s, v = scenario("mars_descent")
    thirsty = v.model_copy(update={"engine": v.engine.model_copy(update={"isp_s": 40.0})})
    run = execute(s, v, PointMassPlant(thirsty, s.truth.gravity_m_s2))
    assert run.outcome == "propellant_exhausted" and not run.passed


def test_nothing_flies_without_a_plan(scenario):
    class Grounded(PointMassPlant):
        def reset(self, state):
            raise AssertionError("the plant was started")

    s, v = scenario("mars_descent_infeasible")
    run = execute(s, v, Grounded(v, s.truth.gravity_m_s2))
    assert run.solution.status is GuidanceStatus.INFEASIBLE
    assert run.outcome == "guidance_failed" and not run.passed and not run.telemetry


def test_a_plan_that_fails_its_checks_is_not_flown(scenario, monkeypatch, tmp_path):
    """Guidance may claim success wrongly. Talaria must act on its own checks, not the claim."""

    class Overconfident:
        def __init__(self, real):
            self.real = real

        def solve(self, problem):
            solution = self.real.solve(problem)
            plan = solution.trajectory
            buried = replace(plan, position_m=plan.position_m - [0, 0, 5.0])
            return replace(solution, trajectory=buried)

    class Grounded(PointMassPlant):
        def reset(self, state):
            raise AssertionError("the plant was started")

    real = experiment.make_guidance
    monkeypatch.setattr(
        experiment, "make_guidance", lambda name, config: Overconfident(real(name, config))
    )
    s, v = scenario("mars_descent")
    run = execute(s, v, Grounded(v, s.truth.gravity_m_s2))
    assert run.solution.status is GuidanceStatus.SOLVED
    assert run.outcome == "guidance_failed" and not run.passed and not run.telemetry
    assert "plan: depth below target plane" in [c.name for c in run.checks if not c.passed]
    out = experiment.save(run, tmp_path)  # still recorded in full
    save_plots(run, out / "plots.png")
    export([out], tmp_path / "out.zip")


def test_feedback_is_what_rescues_the_off_nominal_case(scenario):
    s, v = scenario("mars_descent_off_nominal")
    s = s.model_copy(update={"control": s.control.model_copy(update={"bandwidth_rad_s": 0.0})})
    run = execute(s, v)
    assert run.outcome == "crashed" and not run.passed


def test_same_vehicle_flies_with_every_guidance(scenario):
    assert guidance_names() == ["gfold", "polynomial"]
    s, vehicle = scenario("mars_descent_min_fuel")
    fuel = {}
    for name in guidance_names():
        guidance = s.guidance.model_copy(update={"algorithm": name, "config": {}})
        run = execute(s.model_copy(update={"guidance": guidance}), vehicle)
        assert run.passed, name
        fuel[name] = vehicle.wet_mass_kg - run.telemetry["mass_kg"][-1]
    assert fuel["gfold"] < fuel["polynomial"] - 1


def test_baseline_refuses_what_it_cannot_do(scenario):
    s, v = scenario("blackmore2010_case1")
    guidance = s.guidance.model_copy(update={"algorithm": "polynomial", "config": {}})
    run = execute(s.model_copy(update={"guidance": guidance}), v)
    assert run.solution.status is GuidanceStatus.CONSTRAINT_VIOLATION
    assert run.outcome == "guidance_failed"


def test_plant_truth_does_not_leak_into_guidance(scenario):
    """Changing only the plant must leave the plan untouched, bit for bit."""
    nominal = execute(*scenario("mars_descent")).solution.trajectory
    off = execute(*scenario("mars_descent_off_nominal")).solution.trajectory
    np.testing.assert_array_equal(nominal.position_m, off.position_m)
    np.testing.assert_array_equal(nominal.thrust_accel_start, off.thrust_accel_start)


def test_guidance_package_stands_alone():
    code = (
        "import sys, talaria_dsouza, talaria_gfold, talaria_hcw, talaria_scvx\n"
        "bad = [m for m in sys.modules if m.split('.')[0] in"
        " ('talaria_lab', 'Basilisk', 'mujoco', 'yaml', 'pydantic')]\n"
        "sys.exit(str(bad) if bad else 0)"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
    for path in (ROOT / "packages/contracts/src").rglob("*.py"):
        imported = set(re.findall(r"^(?:from|import) (\w+)", path.read_text(), re.M))
        assert imported <= {"__future__", "collections", "dataclasses", "enum", "typing", "numpy"}


def test_cli_run_replay_and_tamper_detection(tmp_path, capsys):
    path = str(ROOT / "scenarios/mars_descent.yaml")
    assert cli.main(["validate", path]) == 0
    assert cli.main(["run", path, "--out", str(tmp_path)]) == 0
    (out,) = tmp_path.iterdir()
    assert {p.name for p in out.iterdir()} == {"run.json", "manifest.json", "plots.png"}
    capsys.readouterr()
    assert cli.main(["replay", str(out)]) == 0
    assert "bit for bit" in capsys.readouterr().out

    document = json.loads((out / "run.json").read_text())
    document["telemetry"]["position_m"][100][2] += 0.01
    (out / "run.json").write_text(json.dumps(document))
    assert cli.main(["replay", str(out)]) == 1

    document["telemetry"]["position_m"][100][2] -= 0.01
    document["outcome"] = "crashed"
    (out / "run.json").write_text(json.dumps(document))
    assert cli.main(["replay", str(out)]) == 1


def test_cli_exit_codes(tmp_path):
    infeasible = str(ROOT / "scenarios/mars_descent_infeasible.yaml")
    assert cli.main(["run", infeasible, "--out", str(tmp_path)]) == 1
    text = (
        (ROOT / "scenarios/mars_descent.yaml")
        .read_text()
        .replace("../assets", str(ROOT / "assets"))
    )
    for bad in (
        text.replace("mars_local_enu", "j2000"),
        text.replace("algorithm: gfold", "algorithm: nope"),
        text + "\nsurprise: 1\n",
    ):
        path = tmp_path / "bad.yaml"
        path.write_text(bad)
        assert cli.main(["validate", str(path)]) == 2


def test_a_refused_scenario_never_loads_the_plotting_library(tmp_path):
    # On a new machine Matplotlib prints a notice about its font cache, ahead of the reason.
    (tmp_path / "bad.yaml").write_text("schema: nonsense\n")
    code = (
        "import sys; from talaria_lab.cli import main;"
        "status = main(['run', sys.argv[1]]);"
        "sys.exit(status != 2 or 'matplotlib' in sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code, str(tmp_path / "bad.yaml")], check=True)
