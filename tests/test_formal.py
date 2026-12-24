"""The TLA+ model, the Lean checker, and our own check of a solver's "infeasible".

TLC and Lean are optional, so without them these are skipped. CI sets TALARIA_FORMAL, and then they
must run. `talaria verify --setup` fetches both.
"""

import copy
import json
import os
import shutil
from dataclasses import replace

import numpy as np
import pytest
from conftest import descent, descent_case, document
from talaria_contracts import InfeasibilityProof
from talaria_gfold import GFoldGuidance
from talaria_lab import cli, formal
from talaria_lab.config import Scenario
from talaria_lab.experiment import artefact, execute
from talaria_lab.problems import pose
from talaria_lab.verification import infeasibility_checks

READY = formal.TLC.exists() and formal._java() is not None
BUILT = (formal.HOME / "checker" / ".lake" / "build" / "bin" / "check").exists()
MUST = "TALARIA_FORMAL" in os.environ
tla = pytest.mark.skipif(not READY and not MUST, reason="needs `talaria verify --setup`")
lean = pytest.mark.skipif(not BUILT and not MUST, reason="needs `talaria verify --setup`")


@pytest.fixture(scope="module")
def run():
    s, v = descent_case()
    more = dict(replanning=dict(every_s=3, lead_s=0.5, solve_s=0.2, min_to_go_s=4))
    s = Scenario.model_validate(s.model_dump(mode="json", by_alias=True) | more)
    # As a reader of the file would see it.
    return json.loads(json.dumps(artefact(execute(s, v))))


# --- TLA+ --------------------------------------------------------------------------------


@tla
def test_the_rules_hold_for_every_order_of_answers(run):
    assert formal.timing(run).status == "pass"


BUGS = {
    "flies plans that failed their checks": (
        r"/\ ask.start >= now /\ good",
        r"/\ ask.start >= now",
    ),
    "starts a plan early": ("queued # None /\\ queued.start <= now", "queued # None"),
    "accepts an answer it had given up on": ("ask = pending /\\ ask.start >= now /\\ good", "good"),
    "waits for ever for a lost answer": ("pending.start <= now\n", "FALSE\n"),
    "asks while a plan waits to start": ("/\\ queued = None /\\ End", "/\\ End"),
}


def often(run):
    """Asks more often than answers can start, which strains the rules most. Short, since every
    lost answer multiplies the states."""
    timing = dict(every_s=0.1, lead_s=0.2, solve_s=0.1, min_to_go_s=0.5)
    return run | {
        "scenario": run["scenario"] | {"replanning": timing},
        "guidance": run["guidance"] | {"final_time_s": 2.0},
    }


@tla
def test_the_rules_hold_even_when_asking_before_the_last_plan_has_begun(run):
    assert formal.timing(often(run)).status == "pass"


@tla
@pytest.mark.parametrize("bug", BUGS)
def test_a_bug_planted_in_the_model_breaks_a_rule(run, tmp_path, bug):
    text = (formal.HOME / "tla" / "Replanning.tla").read_text()
    old, new = BUGS[bug]
    assert text.count(old) == 1
    (tmp_path / "Replanning.tla").write_text(text.replace(old, new))
    found = formal.timing(often(run), source=tmp_path)
    assert found.status == "fail" and ("violated" in found.detail), found


@tla
def test_what_a_run_did_is_something_the_model_allows(run):
    assert formal.trace(run).status == "pass"


def begin_early(d):
    next(e for e in d["replans"] if e["event"] == "started")["time_s"] -= 0.05


def forget_an_answer(d):
    d["replans"].remove(next(e for e in d["replans"] if e["event"] == "accepted"))


def ask_twice(d):
    first = next(i for i, e in enumerate(d["replans"]) if e["event"] == "asked")
    d["replans"].insert(first, copy.deepcopy(d["replans"][first]))


def forget_the_end(d):
    d["replans"].append(d["replans"][-1] | {"time_s": 12.0})


def fly_the_old_plan(d):
    d["telemetry"]["plan_start_s"] = [0.0] * len(d["telemetry"]["plan_start_s"])


@tla
@pytest.mark.parametrize(
    "change", [begin_early, forget_an_answer, ask_twice, forget_the_end, fly_the_old_plan]
)
def test_a_run_that_broke_the_rules_is_found_out(run, change):
    broken = copy.deepcopy(run)
    change(broken)
    assert formal.trace(broken).status == "fail"


@tla
def test_no_answer_in_time_is_not_a_pass(run, monkeypatch):
    monkeypatch.setattr(formal, "TIMEOUT_S", 0.01)
    found = formal.timing(run)
    assert found.status == "not run" and "not finished" in found.detail


# --- Lean --------------------------------------------------------------------------------


@lean
def test_the_checker_accepts_a_good_plan(run):
    assert formal.proof(run).status == "pass"


def scaled(name, by):
    def change(d):
        plan = d["guidance"]["reference"]
        plan[name] = (np.array(plan[name]) * by).tolist()

    return change


def one_push(d):
    """A hundredth of the thrust, on one leg."""
    for name in ("thrust_accel_start_m_s2", "thrust_accel_end_m_s2"):
        d["guidance"]["reference"][name][7][2] *= 1.01


def stricter(section, **values):
    def change(d):
        node = d
        for part in section:
            node = node[part]
        node |= values

    return change


@lean
@pytest.mark.parametrize(
    "change",
    [
        one_push,
        scaled("mass_kg", 1.05),
        scaled("position_m", 1.001),
        stricter(("scenario", "constraints"), glide_slope_half_angle_deg=17),
        stricter(("vehicle", "engine"), max_thrust_n=8000),
        stricter(("vehicle", "engine"), min_thrust_n=6000),
        stricter(("vehicle",), dry_mass_kg=1795),
    ],
)
def test_the_checker_refuses_a_plan_that_breaks_a_limit(run, change):
    broken = copy.deepcopy(run)
    change(broken)
    assert formal.proof(broken).status == "fail"


# --- What cannot be asked is not a pass -------------------------------------------------


def test_what_does_not_apply_is_not_run(monkeypatch, run):
    problem, scenario = pose(document("rendezvous"))
    other = problem.execute(scenario).document
    asked = [formal.timing(other), formal.trace(other), formal.proof(other)]
    assert [e.status for e in asked] == ["not run"] * 3 and all(e.detail for e in asked)
    monkeypatch.setattr(formal, "TLC", formal.CACHE / "missing.jar")
    monkeypatch.setattr(formal, "HOME", formal.CACHE / "missing")
    asked = [formal.timing(run), formal.trace(run), formal.proof(run)]
    assert [e.status for e in asked] == ["not run"] * 3
    assert all("--setup" in e.detail for e in asked)


def test_the_command_writes_its_evidence(tmp_path, capsys):
    case = tmp_path / "descent.yaml"
    for name in ("descent.yaml", "lander.yaml"):
        shutil.copy(cli.__file__ and formal.HOME.parent / "tests" / "cases" / name, tmp_path)
    assert cli.main(["verify", str(case), "--out", str(tmp_path)]) == 0
    folder = next(tmp_path.glob("descent-*"))
    evidence = json.loads((folder / "evidence.json").read_text())
    assert evidence[0]["status"] == "pass" and len(evidence) == 4
    assert cli.main(["verify", str(folder)]) == 0  # and a run already recorded
    assert "not run" in capsys.readouterr().out


# --- "Infeasible" -------------------------------------------------------------------------


@pytest.fixture(scope="module")
def refusal():
    solution = GFoldGuidance(intervals=30).solve(descent(tf=12.0))
    assert solution.proof is not None
    return solution.proof


def test_a_claim_that_nothing_works_is_proved(refusal):
    assert all(c.passed for c in infeasibility_checks(refusal))


def test_a_false_claim_is_not(refusal):
    def failed(**changes):
        return any(not c.passed for c in infeasibility_checks(replace(refusal, **changes)))

    z = refusal.z
    assert failed(z=-z)
    assert failed(z=np.zeros_like(z))
    assert failed(z=z[:-1])
    assert failed(b=-refusal.b)
    assert failed(z=z + 1e-3 * np.abs(z).max() * np.random.default_rng(0).normal(size=len(z)))


@pytest.mark.parametrize(
    "cone, column, b, z",
    [
        ((("nonnegative", 2),), [1, -1], [1, 1], [-1, -1]),
        ((("second_order", 2),), [2, -1], [0, -1], [1, 2]),
        ((("exponential", 3),), [0, 0, 0], [0, 1, 2], [0, -1, 0]),
        ((("exponential", 3),), [0, 0, 0], [0, 1, 2], [-1, -5, 1]),
    ],
)
def test_the_cones_matter(cone, column, b, z):
    """Each has a solution, and a "proof" that is wrong only in lying outside its cone."""
    rows = np.arange(len(b))
    claim = InfeasibilityProof(
        rows, 0 * rows, *(np.array(x, float) for x in (column, b)), cone, np.array(z, float)
    )
    outside, room = infeasibility_checks(claim)
    assert room.passed and not outside.passed


def test_a_solvable_problem_has_no_such_proof():
    assert GFoldGuidance(intervals=30).solve(descent()).proof is None
