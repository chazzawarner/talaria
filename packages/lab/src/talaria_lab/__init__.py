"""Define, run, check, record and export guidance experiments.

from pathlib import Path
from talaria_lab import execute, export, load, save

run = execute(*load(Path("scenarios/mars_descent.yaml")))
print(run.outcome, run.passed)
export([save(run, Path("runs"))], Path("results.zip"))

Landing takes a scenario and a vehicle. The other problems take one document:

record = solve(yaml.safe_load(open("scenarios/mars_touchdown.yaml")))
"""

from .config import Scenario, Vehicle, load
from .experiment import Run, execute, save
from .export import export
from .problems import PROBLEMS, solve
from .record import Record

__all__ = [
    "PROBLEMS",
    "Record",
    "Run",
    "Scenario",
    "Vehicle",
    "execute",
    "export",
    "load",
    "save",
    "solve",
]
