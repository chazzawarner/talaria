"""How the desktop app reads and runs scenarios: through the library, with nothing added.

`show FILE` prints the scenario, its vehicle and what the library accepts. `run FILE` reads
{"guidance": name or null, "changes": {"dotted.path": value}} from standard input, applies it
to what the files say, and records the run. The files themselves are never written.
"""

import json
import sys
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError
from talaria_lab import Scenario, Vehicle, execute, load, save
from talaria_lab.experiment import guidance_names


def read(path: Path) -> dict[str, Any]:
    scenario, vehicle = load(path)
    return {
        "scenario": scenario.model_dump(mode="json", by_alias=True),
        "vehicle": vehicle.model_dump(mode="json", by_alias=True),
    }


def show(path: Path) -> None:
    schema = {
        "scenario": Scenario.model_json_schema(by_alias=True),
        "vehicle": Vehicle.model_json_schema(by_alias=True),
    }
    print(json.dumps({"files": read(path), "schema": schema, "algorithms": guidance_names()}))


def run(path: Path, guidance: str | None, changes: dict[str, Any]) -> None:
    from talaria_lab.plots import save_plots

    inputs = read(path)
    if guidance and guidance != inputs["scenario"]["guidance"]["algorithm"]:
        # As `talaria run --guidance` does: another algorithm's options would be meaningless.
        inputs["scenario"]["guidance"] |= {"algorithm": guidance, "config": {}}
    for name, value in changes.items():
        *parents, last = name.split(".")
        node = inputs
        for parent in parents:
            node = node[parent]
        node[last] = value
    done = execute(
        Scenario.model_validate(inputs["scenario"]), Vehicle.model_validate(inputs["vehicle"])
    )
    out = save(done, Path("runs"))
    save_plots(done, out / "plots.png")
    print(f"artefacts {out}")


try:
    if sys.argv[1] == "show":
        show(Path(sys.argv[2]))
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
