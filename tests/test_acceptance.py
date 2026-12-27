"""`talaria verify --self` and `--plugin`: what an outside plugin must do, and that faults show."""

import json
import re
import shutil
import sys

import pytest
from conftest import ROOT
from talaria_lab import acceptance, cli
from talaria_lab.acceptance import accept, check_the_checks

BROKEN = """
from talaria_contracts import GuidanceSolution, GuidanceStatus, SolverDiagnostics

class Broken:
    def __init__(self, tidy=False):
        self.tidy = tidy

    def solve(self, problem):
        if not self.tidy:
            return None
        return GuidanceSolution(
            GuidanceStatus.TIME_LIMIT, SolverDiagnostics("none", message="too slow")
        )
"""


def install(folder, name, entries, code=None):
    """A package as an installer would leave it, in a folder of its own."""
    info = folder / f"{name}-1.2.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Name: {name}\nVersion: 1.2\n")
    (info / "entry_points.txt").write_text(entries)
    if code is not None:
        (folder / f"{name}.py").write_text(code)


@pytest.fixture
def broken(tmp_path, monkeypatch):
    folder = tmp_path / "site"
    install(folder, "broken", "[talaria.guidance]\nbroken = broken:Broken\n", BROKEN)
    monkeypatch.syspath_prepend(folder)
    return folder


@pytest.fixture
def example(tmp_path, monkeypatch):
    folder = tmp_path / "example"
    install(folder, "least_effort", "[talaria.guidance]\nleast_effort = least_effort:LeastEffort\n")
    shutil.copytree(ROOT / "examples/least_effort/src/least_effort", folder / "least_effort")
    monkeypatch.syspath_prepend(folder)
    return folder


def found(result, question):
    return next(f for f in result.findings if f.question == question)


def test_every_planted_fault_is_caught(tmp_path, capsys):
    assert cli.main(["verify", "--self", "--out", str(tmp_path)]) == 0, capsys.readouterr().out
    report = json.loads((tmp_path / "acceptance-self" / "acceptance.json").read_text())
    names = {p["name"] for p in report["planted"]}
    code = (acceptance.PLANTED_FOLDER / "talaria_planted.py").read_text()
    # One that is not there at all is a fault too.
    assert names == set(re.findall(r"^class (\w+)", code, re.M)) | {"NotThere"}
    assert all(p["caught"] for p in report["planted"])
    # Every question that can fail has something that makes it.
    assert {p["expected"] for p in report["planted"]} == {
        None, acceptance.INTERFACE, acceptance.APART, acceptance.SETTINGS, acceptance.ANSWERS,
        acceptance.UNCHANGED, acceptance.LIMITS, acceptance.ENDS, acceptance.HONEST,
        acceptance.PROOF, acceptance.AGAIN_SAME, acceptance.ELSEWHERE_SAME, acceptance.FLIGHT,
    }  # fmt: skip


def test_a_check_that_no_longer_works_is_noticed(monkeypatch):
    kind = acceptance.JUDGES["talaria.guidance"]
    blind = acceptance.replace(kind, limits=lambda problem, plan: [])
    monkeypatch.setitem(acceptance.JUDGES, "talaria.guidance", blind)
    some = [p for p in acceptance.PLANTED if p.name in ("Sound", "Misses", "Overclaims")]
    assert [p.caught for p in check_the_checks(some)] == [True, False, False]


def test_the_guides_plugin_is_accepted_and_told_what_it_does_not_know(example, tmp_path, capsys):
    out = ["--out", str(tmp_path / "runs")]
    ask = ["verify", "--plugin", "least_effort", "--config", "{segments: 60}", *out]
    file = tmp_path / "runs" / "acceptance-least_effort" / "acceptance.json"
    assert cli.main(ask) == 0
    first = file.read_bytes()
    said = capsys.readouterr().out
    assert "ACCEPTED with warnings" in said and "Talaria refuses it" in said
    assert re.search(rf"not run +{acceptance.RIGHT}", said)
    assert "least_effort" not in sys.modules  # it only ever ran in a process of its own

    assert cli.main(ask) == 0
    assert file.read_bytes() == first
    report = json.loads(first)
    assert report["schema"] == "talaria.acceptance/1" and report["config"] == {"segments": 60}
    assert report["plugin"]["version"] == "1.2" and report["answers_sha256"]
    # Another version of the plugin is not the one that was accepted.
    code = example / "least_effort" / "__init__.py"
    code.write_text(code.read_text() + "\n")
    assert accept("least_effort").plugin["sha256"] != report["plugin"]["sha256"]


def test_a_broken_plugin_is_rejected(broken, tmp_path, capsys):
    assert cli.main(["verify", "--plugin", "broken", "--out", str(tmp_path / "runs")]) == 1
    said = capsys.readouterr().out
    assert "REJECTED" in said and "returned NoneType, not GuidanceSolution" in said
    report = json.loads((tmp_path / "runs/acceptance-broken/acceptance.json").read_text())
    statuses = {f["question"]: f["status"] for f in report["findings"]}
    # What could not be looked into is said to be so, not left out and not passed.
    assert statuses[acceptance.ANSWERS] == "fail"
    assert statuses[acceptance.LIMITS] == statuses[acceptance.AGAIN_SAME] == "blocked"


def test_a_plugin_that_never_has_a_plan_is_neither_accepted_nor_rejected(broken, tmp_path, capsys):
    ask = ["verify", "--plugin", "broken", "--config", "{tidy: true}", "--out", str(tmp_path / "r")]
    assert cli.main(ask) == 1
    said = capsys.readouterr().out
    assert "UNVERIFIED" in said and "too slow" in said


def test_a_plugin_that_cannot_be_imported_is_rejected(broken):
    (broken / "broken.py").write_text("import nothing_of_the_kind\n")
    result = accept("broken")
    assert result.verdict == "rejected" and result.answers_sha256 is None
    assert "nothing_of_the_kind" in found(result, acceptance.INTERFACE).detail


def test_the_name_must_mean_one_plugin(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "site"
    install(folder, "copy", "[talaria.impulsive_guidance]\ngfold = copy:Copy\n", "")
    monkeypatch.syspath_prepend(folder)
    for name, why in (("gfold", "installed 2 times"), ("nobody", "not installed")):
        assert cli.main(["verify", "--plugin", name]) == 2
        assert why in capsys.readouterr().err
    assert accept("talaria.impulsive_guidance:gfold").verdict == "rejected"


@pytest.mark.parametrize(
    "ask",
    [
        ["--config", "{a: 1}"],
        ["--self", "--config", "{a: 1}"],
        ["--plugin", "gfold", "--config", "[1]"],
        ["--self", "somewhere.yaml"],
        [],
    ],
)
def test_a_muddled_request_is_refused(ask, capsys):
    assert cli.main(["verify", *ask]) == 2
    assert capsys.readouterr().err.startswith("error: ")


def test_the_built_in_plugins_are_held_to_the_same(tmp_path):
    result = accept("gfold", {"replan_every_s": 3})
    assert {f.status for f in result.findings} == {"pass", "not run"}
    assert found(result, acceptance.PROOF).status == "pass"
    assert found(result, acceptance.FLIGHT).status == "pass"
    assert accept("hcw").verdict == "accepted"


def test_the_polynomial_lives_in_the_lab_and_that_is_all_that_is_wrong_with_it():
    result = accept("polynomial")
    assert [f.question for f in result.findings if f.status in ("fail", "blocked", "warn")] == [
        acceptance.APART
    ]


@pytest.mark.example
@pytest.mark.parametrize("margin, verdict", [(0.02, "accepted"), (0.0, "rejected")])
def test_scvx_is_accepted_with_a_margin_and_only_then(margin, verdict):
    result = accept("scvx", {"margin": margin})
    assert result.verdict == verdict
    # Without one its limits hold at the plan's points and not between them.
    dips = "thrust below minimum" in found(result, acceptance.LIMITS).detail
    assert dips == (verdict == "rejected")
