"""Define, run, check, record and export guidance experiments.

from pathlib import Path
from talaria_lab import execute, export, load, save

run = execute(*load(Path("scenarios/mars_descent.yaml")))
print(run.outcome, run.passed)
export([save(run, Path("runs"))], Path("results.zip"))
"""

from .config import Scenario, Vehicle, load
from .experiment import Run, execute, save
from .export import export

__all__ = ["Run", "Scenario", "Vehicle", "execute", "export", "load", "save"]
