"""What every problem after the first shares: how it is found, recorded and replayed.

Landing came first and keeps its own `Run` and file format, which other tools read.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .verification import Check

RECORD_SCHEMA = "talaria.record/1"


class ScenarioBase(BaseModel):
    """One file describes the whole experiment."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_: str = Field(alias="schema")
    name: str = Field(pattern=r"^[a-z0-9_]+$")
    description: str = ""


@dataclass
class Record:
    problem: str
    scenario: ScenarioBase
    outcome: str
    achieved: bool  # whether that outcome is the one wanted
    checks: list[Check]
    backend: dict[str, Any]
    results: dict[str, float] = field(default_factory=dict)  # headline numbers; units in the names
    telemetry: dict[str, list[Any]] = field(default_factory=dict)
    guidance: dict[str, Any] | None = None

    @property
    def passed(self) -> bool:
        return self.achieved and bool(self.checks) and all(c.passed for c in self.checks)

    @property
    def telemetry_sha256(self) -> str:
        return hashlib.sha256(json.dumps(self.telemetry, sort_keys=True).encode()).hexdigest()

    @property
    def document(self) -> dict[str, Any]:
        return dict(
            schema=RECORD_SCHEMA,
            problem=self.problem,
            scenario=self.scenario.model_dump(mode="json", by_alias=True),
            outcome=self.outcome,
            passed=self.passed,
            checks=[c.as_dict() for c in self.checks],
            results=self.results,
            guidance=self.guidance,
            backend=self.backend,
            telemetry=self.telemetry,
        )

    @property
    def directory_name(self) -> str:
        inputs = json.dumps(self.document["scenario"], sort_keys=True)
        return f"{self.scenario.name}-{hashlib.sha256(inputs.encode()).hexdigest()[:8]}"


@dataclass(frozen=True)
class Problem:
    """A kind of experiment: its scenario file, how to run one, and how to draw the result."""

    name: str
    scenario: type[ScenarioBase]
    execute: Callable[[Any], Record]
    plot: Callable[[Record, Path], None]

    @property
    def schema(self) -> str:
        return f"talaria.{self.name}/1"
