"""The app's way into the library, `ui/src-tauri/src/library.py`."""

import json
import subprocess
import sys

import pytest
from conftest import ROOT

SCRIPT = ROOT / "ui/src-tauri/src/library.py"


@pytest.mark.parametrize(
    "path, value",
    [
        ("flight.phases.1.duration_s", -5),
        ("flight.phases.2.retargets.0.altitude_m", -1),
        ("lander.rcs.positions_m.3", ["left", 0]),
    ],
)
def test_changes_reach_the_right_member_of_a_list(tmp_path, path, value):
    """A bad value is refused by the name of the place it was put in, and nothing is flown."""
    done = subprocess.run(
        [sys.executable, SCRIPT, "run", ROOT / "scenarios/blue_ghost_m1.yaml"],
        input=json.dumps({"guidance": None, "changes": {f"scenario.{path}": value}}),
        capture_output=True, text=True, cwd=tmp_path,
    )  # fmt: skip
    assert done.returncode == 2
    assert done.stderr.startswith(path), done.stderr
    assert not list(tmp_path.iterdir())
