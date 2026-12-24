"""Guidance found by name among installed packages. Each kind has its own entry-point group."""

from __future__ import annotations

from importlib.metadata import entry_points
from typing import Any


def names(group: str) -> list[str]:
    return sorted(e.name for e in entry_points(group=group))


def load(group: str, name: str, config: dict[str, Any], kind: type) -> Any:
    """The named algorithm, made with `config`, once it is known to be a `kind`."""
    found = [e for e in entry_points(group=group) if e.name == name]
    if len(found) != 1:
        raise ValueError(f"guidance {name!r} is not installed; available: {names(group)}")
    algorithm = found[0].load()(**config)
    if not isinstance(algorithm, kind):
        raise TypeError(f"{name!r} does not implement {kind.__name__}")
    return algorithm
