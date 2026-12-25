"""Where a number in a scenario or vehicle file came from, said beside the number.

    sources:
      engine.isp_s: "inferred: the paper's thrust is net of 27 degrees of cant"
      lander: chosen

A path covers everything beneath it, and the longest one wins. Nothing in a run reads these.
"""

from __future__ import annotations

from typing import Annotated, Any, Self

from pydantic import BaseModel, Field, model_validator

Source = Annotated[str, Field(pattern=r"^(published|measured|inferred|chosen)(: .+)?$")]


def absent(value: object) -> bool:
    """Fields added later are left out of records without them, so that old ones do not change."""
    return value is None


class Sourced(BaseModel):
    sources: dict[str, Source] | None = Field(default=None, exclude_if=absent)

    @model_validator(mode="after")
    def _of_something(self) -> Self:
        for path in self.sources or {}:
            node: Any = self
            for part in path.split("."):
                node = getattr(node, part, None)
            if node is None:
                raise ValueError(f"sources: there is no {path!r}")
        return self


def unsourced(document: dict[str, Any]) -> dict[str, Any]:
    """Without them, so that explaining a number does not make it another experiment."""
    return {k: v for k, v in document.items() if k != "sources"}
