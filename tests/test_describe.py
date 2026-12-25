"""What `talaria describe` says must be true of the file, and it must cope with any problem."""

import json
from dataclasses import replace

import pytest
import yaml
from conftest import CASES, ROOT, descent_case
from pydantic import ValidationError
from talaria_lab import cli, problems
from talaria_lab.describe import about, describe, markdown, read
from talaria_lab.experiment import execute, save

SCENARIOS = sorted((ROOT / "scenarios").glob("*.yaml"))


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_every_scenario_says_what_it_asks(path):
    inputs = read(path)
    d = describe(inputs)
    assert d["goal"] and d["equations"] and d["symbols"] and d["evidence"]
    _, says = about(inputs)
    # A symbol may be left unset, as a glide slope can be, but its path must be a real one.
    known = json.dumps(problem_schema(path))
    for symbol in says.symbols:
        assert f'"{symbol.path.split(".")[-1]}"' in known, symbol.path
    # Selecting a line in the app lights its symbols, so each must be in it, and none left over.
    written = {s.latex for s in says.symbols}
    for line in says.equations:
        assert written.issuperset(line.uses), line.name
        assert all(u in line.latex for u in line.uses), line.name
    assert written == {u for line in says.equations for u in line.uses}
    lines = {(e["role"], e["name"]): e["uses"] for e in d["equations"]}
    told = {(line.role, line.name): list(line.uses) for line in says.equations}
    assert lines == {k: told[k] for k in lines} and any(lines.values())
    roles = {e["role"] for e in d["equations"]}
    assert {"dynamics", "start"} <= roles and roles & {"end", "succeeds"}
    assert ("minimise" in roles) == ("over" in roles)
    for e in [*d["equations"], *d["symbols"]]:
        assert e["latex"].count("{") == e["latex"].count("}")
    assert len(d["craft"]) == len(says.craft)
    assert all(r["value"] is not None for c in d["craft"] for r in c["values"])


def test_a_limit_the_scenario_does_not_set_is_no_part_of_its_problem():
    inputs = read(ROOT / "scenarios" / "mars_descent_min_fuel.yaml")
    names = [e["name"] for e in describe(inputs)["equations"] if e["role"] == "limits"]
    assert "Glide slope" in names and "Speed" not in names
    inputs["scenario"]["constraints"]["glide_slope_half_angle_deg"] = None
    inputs["scenario"]["constraints"]["max_speed_m_s"] = 90
    names = [e["name"] for e in describe(inputs)["equations"] if e["role"] == "limits"]
    assert "Glide slope" not in names and "Speed" in names


def problem_schema(path):
    posed = problems.pose(yaml.safe_load(path.read_text()))
    if posed:
        return posed[0].scenario.model_json_schema(by_alias=True)
    from talaria_lab import Scenario, Vehicle

    return [Scenario.model_json_schema(by_alias=True), Vehicle.model_json_schema(by_alias=True)]


def test_the_nearest_source_wins():
    d = describe(read(ROOT / "scenarios" / "blackmore2010_case1.yaml"))
    said = {r["path"]: r["source"] for r in d["craft"][0]["values"]}
    assert said["vehicle.engine.max_thrust_n"].startswith("published")
    assert said["vehicle.engine.isp_s"].startswith("inferred")


def test_a_number_nobody_explained_says_so():
    d = describe(read(CASES / "descent.yaml"))
    assert {r["source"] for r in d["craft"][0]["values"]} == {None}
    assert "not stated" in markdown(d)


def test_calculated_values_are_right():
    d = describe(read(ROOT / "scenarios" / "mars_descent.yaml"))["calculated"]
    assert d["delta_v_m_s"] == pytest.approx(300 * 9.80665 * 0.5877866649)  # ln 1.8
    assert d["most_thrust_over_starting_weight"] == pytest.approx(22000 / (1800 * 3.711))


@pytest.mark.parametrize("sources", [{"nothing": "chosen"}, {"engine": "a friend"}])
def test_a_source_must_be_of_something_and_of_a_kind(sources):
    _, v = descent_case()
    with pytest.raises(ValidationError):
        type(v).model_validate(v.model_dump(by_alias=True) | {"sources": sources})


def test_explaining_a_number_does_not_make_another_experiment(tmp_path):
    s, v = descent_case()
    plain = save(execute(s, v), tmp_path)
    told = v.model_copy(update={"sources": {"engine": "chosen"}})
    assert save(execute(s, told), tmp_path) == plain
    # A recorded run describes itself, with what it was told.
    d = describe(read(plain))
    assert any(r["source"] == "chosen" for r in d["craft"][0]["values"])


def test_a_problem_that_says_nothing_still_gets_its_numbers(monkeypatch):
    kind = "talaria.docking/1"
    silent = replace(problems.PROBLEMS[kind], about=None)
    monkeypatch.setitem(problems.PROBLEMS, kind, silent)
    d = describe(read(CASES / "docking.yaml"))
    assert d["problem"] == "docking" and d["goal"] == "" and d["craft"] == []
    assert markdown(d).startswith("# ")


def test_the_command_prints_both_ways(capsys):
    assert cli.main(["describe", str(CASES / "descent.yaml")]) == 0
    assert "```math" in capsys.readouterr().out
    assert cli.main(["describe", "--json", str(CASES / "descent.yaml")]) == 0
    assert json.loads(capsys.readouterr().out)["schema"] == "talaria.description/2"
