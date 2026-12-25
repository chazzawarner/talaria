"""How the desktop app reads and runs scenarios: through the library, with nothing added.

`show FILE` prints the scenario, its vehicle if it has one, and what the library accepts. `run FILE`
reads {"guidance": name or null, "changes": {"dotted.path": value}} from standard input, applies it
to what the files say, and records the run. The files themselves are never written. `describe` reads
a record's {"scenario", "vehicle"} and prints what `talaria describe` says of them. `member FILE`
reads {"index": N} and records that run of a campaign on its own.
"""

import json
import sys
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError
from talaria_lab import Scenario, Vehicle, execute, load, save
from talaria_lab.campaign import Campaign, member
from talaria_lab.config import load_yaml
from talaria_lab.describe import describe
from talaria_lab.experiment import guidance_names
from talaria_lab.problems import pose


def plain(model: BaseModel) -> dict[str, Any]:
    return model.model_dump(mode="json", by_alias=True)


def read(path: Path) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    """The inputs, the schema of each, and the guidance to choose from. Landing has two inputs and a
    choice. Every other problem is one document that names its own guidance, if it has any."""
    if posed := pose(load_yaml(path)):
        problem, only = posed
        schema = problem.scenario.model_json_schema(by_alias=True)
        return {"scenario": plain(only)}, {"scenario": schema}, []
    scenario, vehicle = load(path)
    schemas = {
        "scenario": Scenario.model_json_schema(by_alias=True),
        "vehicle": Vehicle.model_json_schema(by_alias=True),
    }
    return {"scenario": plain(scenario), "vehicle": plain(vehicle)}, schemas, guidance_names()


def record(inputs: dict[str, Any]) -> Path:
    """What `talaria run` does with the same inputs."""
    if posed := pose(inputs["scenario"]):
        problem, scenario = posed
        done = problem.execute(scenario)
        out = save(done, Path("runs"))
        problem.plot(done, out / "plots.png")
        return out
    run = execute(
        Scenario.model_validate(inputs["scenario"]), Vehicle.model_validate(inputs["vehicle"])
    )
    out = save(run, Path("runs"))
    from talaria_lab.plots import save_plots  # slow to load, so only once a run is accepted

    save_plots(run, out / "plots.png")
    return out


def place(node: Any, part: str) -> int | str:
    """One part of a dotted path: a position in a list, or a name."""
    return int(part) if isinstance(node, list) else part


def run(path: Path, guidance: str | None, changes: dict[str, Any]) -> None:
    inputs, _, choices = read(path)
    if guidance and not choices:
        raise ValueError("this problem has no choice of guidance")
    if guidance and guidance != inputs["scenario"]["guidance"]["algorithm"]:
        # As `talaria run --guidance` does: another algorithm's options would be meaningless.
        inputs["scenario"]["guidance"] |= {"algorithm": guidance, "config": {}}
    for name, value in changes.items():
        *parents, last = name.split(".")
        node: Any = inputs
        for parent in parents:
            node = node[place(node, parent)]
        node[place(node, last)] = value
    print(f"artefacts {record(inputs)}")


try:
    if sys.argv[1] == "show":
        files, schema, algorithms = read(Path(sys.argv[2]))
        print(json.dumps({"files": files, "schema": schema, "algorithms": algorithms}))
    elif sys.argv[1] == "describe":
        print(json.dumps(describe(json.load(sys.stdin))))
    elif sys.argv[1] == "member":
        flown = json.loads(Path(sys.argv[2]).read_text())
        plan = Campaign.model_validate(flown["campaign"])
        inputs, _ = member(plan, flown["inputs"], json.load(sys.stdin)["index"])
        print(f"artefacts {record(inputs)}")
    else:
        run(Path(sys.argv[2]), **json.load(sys.stdin))
except ValidationError as error:
    for e in error.errors():
        where = ".".join(str(part) for part in e["loc"])
        print(f"{where}: {e['msg'].removeprefix('Value error, ')}", file=sys.stderr)
    sys.exit(2)
except (ValueError, TypeError, OSError, yaml.YAMLError) as error:
    print(error, file=sys.stderr)
    sys.exit(2)
