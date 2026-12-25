"""The problems Talaria can pose besides landing, found by the `schema` of a scenario file."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..record import Problem, Record, ScenarioBase
from . import (
    attitude_landing,
    docking,
    lunar_landing,
    orbital_capture,
    orbital_docking,
    orbital_refuelling,
    rendezvous,
    sky_crane,
    touchdown,
    tower_catch,
)

PROBLEMS = {
    p.schema: p
    for p in (
        touchdown.PROBLEM,
        docking.PROBLEM,
        attitude_landing.PROBLEM,
        rendezvous.PROBLEM,
        lunar_landing.PROBLEM,
        orbital_docking.PROBLEM,
        orbital_refuelling.PROBLEM,
        orbital_capture.PROBLEM,
        tower_catch.PROBLEM,
        sky_crane.PROBLEM,
    )
}


def pose(document: Any) -> tuple[Problem, ScenarioBase] | None:
    """The problem and checked scenario a document describes, or None if it is not one of these."""
    schema = document.get("schema") if isinstance(document, Mapping) else None
    problem = PROBLEMS.get(schema) if isinstance(schema, str) else None
    return (problem, problem.scenario.model_validate(document)) if problem else None


def solve(document: Any) -> Record:
    """Run the experiment a scenario document describes."""
    posed = pose(document)
    if posed is None:
        raise ValueError(f"the scenario's schema must be one of {sorted(PROBLEMS)}")
    problem, scenario = posed
    return problem.execute(scenario)
