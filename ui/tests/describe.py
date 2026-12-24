"""Remakes tests/descriptions: what the library says of each problem in tests/fixtures.

`uv run python ui/tests/describe.py`, after changing what a problem says of itself.
"""

import json
from pathlib import Path

import yaml
from talaria_lab.describe import describe

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
said = {}
for file in sorted((HERE / "fixtures").glob("*.json")):
    d = json.loads(file.read_text())
    inputs = {k: d[k] for k in ("scenario", "vehicle") if k in d}
    # Some of these runs are older than `sources`, so those are taken from the file each came from.
    for part, found in inputs.items():
        name = found["name"] if part == "scenario" else found["id"]
        folder = "scenarios" if part == "scenario" else "assets/vehicles"
        for origin in ROOT.glob(f"{folder}/{name}.yaml"):
            found.setdefault("sources", yaml.safe_load(origin.read_text()).get("sources", {}))
    said.setdefault(d["scenario"]["schema"], describe(inputs))
for schema, description in said.items():
    name = schema.split(".")[1].split("/")[0]
    (HERE / "descriptions" / f"{name}.json").write_text(json.dumps(description, indent=1) + "\n")
