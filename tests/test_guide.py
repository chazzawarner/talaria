"""The guides people follow by hand must match the code, and what they build must fly."""

import re
import runpy
import tomllib

import pytest
import yaml
from conftest import ROOT
from talaria_contracts import GuidanceAlgorithm
from talaria_lab import campaign, cli
from talaria_lab.config import load

DOCS, EXAMPLES = ROOT / "docs", ROOT / "examples"
PACKAGE = EXAMPLES / "least_effort"


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """The example package as an installer would leave it: importable, with its entry points."""
    project = tomllib.loads((PACKAGE / "pyproject.toml").read_text())["project"]
    info = tmp_path / "least_effort-0.1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Name: {project['name']}\nVersion: {project['version']}\n")
    (info / "entry_points.txt").write_text(
        "".join(
            f"[{group}]\n" + "".join(f"{k} = {v}\n" for k, v in entries.items())
            for group, entries in project["entry-points"].items()
        )
    )
    monkeypatch.syspath_prepend(tmp_path)
    monkeypatch.syspath_prepend(PACKAGE / "src")


def test_the_guide_shows_the_files_as_they_are():
    text = (DOCS / "make-your-own.md").read_text()
    blocks = re.findall(r"```(?:yaml|python|toml)\n(.*?)```", text, re.S)
    files = [
        "small_lander.yaml",
        "crater_descent.yaml",
        "least_effort/src/least_effort/__init__.py",
        "least_effort/pyproject.toml",
        "crater_campaign.yaml",
    ]
    assert len(blocks) == len(files)
    for block, file in zip(blocks, files, strict=True):
        whole = (EXAMPLES / file).read_text()
        # Only the class is shown, not its imports.
        assert block == (whole[whole.index("class ") :] if file.endswith(".py") else whole), file


def test_what_the_guide_builds_flies(installed, tmp_path, capsys):
    out = ["--out", str(tmp_path / "runs")]
    assert cli.main(["run", str(EXAMPLES / "crater_descent.yaml"), *out]) == 0
    assert "PASS" in capsys.readouterr().out
    # The guide promises that a plan leaving the glide slope is refused, not flown.
    wide = yaml.safe_load((EXAMPLES / "crater_descent.yaml").read_text())
    wide["initial"]["position_m"] = [500, 0, 300]
    wide["vehicle"] = str(EXAMPLES / "small_lander.yaml")
    (tmp_path / "wide.yaml").write_text(yaml.safe_dump(wide))
    assert cli.main(["run", str(tmp_path / "wide.yaml"), *out]) == 1
    said = capsys.readouterr().out
    assert "FAIL  plan: outside glide slope" in said and "flight:" not in said


def test_the_guides_campaign_flies(installed):
    plan, inputs = campaign.read(EXAMPLES / "crater_campaign.yaml")
    done = campaign.conduct(plan.model_copy(update={"runs": 3}), inputs, jobs=1)
    assert done["summary"]["passed"] == 3


def test_the_example_is_a_plugin_like_any_other(installed):
    from least_effort import LeastEffort

    assert isinstance(LeastEffort(), GuidanceAlgorithm)
    scenario, _ = load(EXAMPLES / "crater_descent.yaml")
    assert LeastEffort(**scenario.guidance.config).segments == 60


def test_the_list_of_fields_is_up_to_date():
    made = runpy.run_path(str(DOCS / "fields.py"))["write"]()
    assert (DOCS / "scenario-fields.md").read_text() == made, "run `uv run python docs/fields.py`"


def test_the_interfaces_name_every_problem_and_plugin():
    text = (DOCS / "interfaces.md").read_text()
    from talaria_lab import plugins
    from talaria_lab.problems import PROBLEMS

    assert all(f"`{schema}`" in text for schema in PROBLEMS)
    for group in ("talaria.guidance", "talaria.attitude_guidance", "talaria.impulsive_guidance"):
        row = next(line for line in text.splitlines() if line.startswith(f"| `{group}`"))
        assert all(f"`{name}`" in row for name in plugins.names(group)), group
