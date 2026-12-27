"""Runs one plugin alone in a process of its own, and writes down what it did. Judges nothing.

The parent starts this file by path, so that nothing here imports `talaria_lab`: whatever part of
the lab or a simulator turns up in memory was brought in by the plugin. A plugin that hangs or ends
the process takes only this process with it.

The problems are made up, in round numbers, to test software. They describe no craft.
"""

from __future__ import annotations

import hashlib
import json
import signal
import sys
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, fields, is_dataclass, replace
from enum import Enum
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from talaria_contracts import (
    NS_PER_S,
    AttitudeConstraints,
    AttitudeDescentProblem,
    AttitudeGuidance,
    AttitudeSolution,
    Capability,
    FlatGravityPointMass,
    GuidanceAlgorithm,
    GuidanceSolution,
    GuidanceStatus,
    ImpulsiveGuidance,
    NavigationState,
    PathConstraints,
    PoweredDescentProblem,
    RelativeNavigation,
    RendezvousProblem,
    RendezvousSolution,
    RigidCapability,
    RigidNavigation,
)

FORBIDDEN = {"talaria_lab", "talaria_basilisk", "Basilisk", "mujoco"}
ORDINARY, ELSEWHERE, IMPOSSIBLE = "ordinary", "elsewhere", "impossible"
AGAIN, IN_FLIGHT = "ordinary, again", "in flight"
ASKS = 40  # how often it is asked for a new plan, over the length of the first
UNKNOWN_SETTING = "no_such_setting"


@dataclass(frozen=True)
class Kind:
    protocol: type
    solution: type
    cases: Callable[[], dict[str, Any]]


def vec(*numbers: float) -> NDArray[np.float64]:
    return np.array(numbers, dtype=float)


def landing_cases() -> dict[str, Any]:
    engine = Capability(dry_mass_kg=60, min_thrust_n=10, max_thrust_n=400, isp_s=300)
    ordinary = PoweredDescentProblem(
        NavigationState(0, vec(10, -5, 100), vec(0, 0, -5), 100.0),
        np.zeros(3),
        np.zeros(3),
        20.0,
        engine,
        FlatGravityPointMass(vec(0, 0, -1.0)),
        PathConstraints(glide_slope_half_angle_deg=60, max_speed_m_s=30, max_tilt_deg=60),
    )
    return {
        ORDINARY: ordinary,
        # Not from time zero, not to the origin, not to rest, and with the optional limits left out.
        ELSEWHERE: replace(
            ordinary,
            initial=NavigationState(7_000_000_001, vec(-10, 40, 90), vec(1, 0, -4), 100.0),
            target_position_m=vec(20, 30, 5),
            target_velocity_m_s=vec(0, 0, -1.0),
            final_time_s=18.0,
            constraints=PathConstraints(),
        ),
        # Empty, it still weighs twice what the engine can lift. Falling, it can never stop.
        IMPOSSIBLE: replace(ordinary, capability=replace(engine, max_thrust_n=30)),
    }


def attitude_cases() -> dict[str, Any]:
    engine = RigidCapability(1.0, 1.0, 5.0, 10.2, 20.0, np.full(3, 0.01), vec(0, 0, -0.01))
    start = RigidNavigation(0, vec(4, 0, 4), vec(-2, 0, 0), vec(1, 0, 0, 0), np.zeros(3), 2.0)
    ordinary = AttitudeDescentProblem(
        initial=start,
        attitude_free=True,
        target_position_m=np.zeros(3),
        target_velocity_m_s=vec(0, 0, -0.1),
        gravity_m_s2=vec(0, 0, -1.0),
        capability=engine,
        constraints=AttitudeConstraints(70, 90, 60),
    )
    return {
        ORDINARY: ordinary,
        ELSEWHERE: replace(
            ordinary,
            initial=replace(
                start, time_ns=7_000_000_001, position_m=vec(1, 2, 5), velocity_m_s=vec(0, 0, 0)
            ),
            attitude_free=False,
            target_position_m=vec(1, 1, 1),
            constraints=AttitudeConstraints(),
        ),
        IMPOSSIBLE: replace(
            ordinary,
            initial=replace(start, velocity_m_s=vec(0, 0, -2)),
            capability=replace(engine, min_thrust_n=0.1, max_thrust_n=0.5),
        ),
    }


def impulsive_cases() -> dict[str, Any]:
    ordinary = RendezvousProblem(
        RelativeNavigation(0, vec(1000, 0, 0), np.zeros(3)), np.zeros(3), np.zeros(3), 1e-3, 6000.0
    )
    return {
        ORDINARY: ordinary,
        ELSEWHERE: replace(
            ordinary,
            initial=RelativeNavigation(7_000_000_001, vec(-500, 200, 100), vec(0.1, 0, -0.1)),
            final_position_m=vec(100, 0, 50),
            duration_s=4000.0,
        ),
        # None is impossible: with burns of any size, there is always a way.
    }


KINDS = {
    "talaria.guidance": Kind(GuidanceAlgorithm, GuidanceSolution, landing_cases),
    "talaria.attitude_guidance": Kind(AttitudeGuidance, AttitudeSolution, attitude_cases),
    "talaria.impulsive_guidance": Kind(ImpulsiveGuidance, RendezvousSolution, impulsive_cases),
}


def plain(value: Any) -> Any:
    """As JSON holds it. Floats come back exactly as they were."""
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: plain(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, np.ndarray | np.generic):
        return value.tolist()
    if isinstance(value, Mapping):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [plain(v) for v in value]
    if value is None or isinstance(value, bool | int | float | str):
        return value
    raise TypeError(f"it holds a {type(value).__name__}")


def digest(root: Path) -> str:
    """Of a file, or of every file in a folder and its name there, but not what Python compiled."""
    found = hashlib.sha256()
    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    for path in files:
        if "__pycache__" not in path.parts:
            body = path.read_bytes()
            name = path.name if path == root else path.relative_to(root).as_posix()
            found.update(f"{name}\0{len(body)}\0".encode() + body)
    return found.hexdigest()


def source_sha256(module: str) -> str | None:
    top = sys.modules[module.split(".")[0]]
    if folders := getattr(top, "__path__", None):
        return digest(Path(next(iter(folders))))
    return digest(Path(top.__file__)) if top.__file__ else None


def wrong(kind: Kind, answer: Any) -> str:
    """Why this is not an answer at all, or nothing."""
    if not isinstance(answer, kind.solution):
        return f"it returned {type(answer).__name__}, not {kind.solution.__name__}"
    if not isinstance(answer.status, GuidanceStatus):  # type: ignore[attr-defined]
        return "its status is not a GuidanceStatus"
    return ""


def ask(kind: Kind, call: Callable[..., Any], problem: Any, *more: Any) -> dict[str, Any]:
    before = plain(problem)
    try:
        answer = call(problem, *more)
        if more and answer is None:
            return {}
        error = wrong(kind, answer)
        said = None if error else plain(answer)
    except BaseException as raised:  # SystemExit too: a plugin must not end the run
        error, said = f"{type(raised).__name__}: {raised}", None
    return dict(error=error, answer=said, changed=plain(problem) != before)


def fly(kind: Kind, make: Callable[[], Any], problem: PoweredDescentProblem) -> dict[str, Any]:
    """Asks for new plans along the first one, exactly on it, as though each were turned down."""
    algorithm = make()
    if not hasattr(algorithm, "update"):
        return dict(asked=0)
    plan = algorithm.solve(problem).trajectory
    if plan is None:
        return dict(asked=None)
    offers = []
    for k in range(ASKS):
        t = plan.duration_s * k / ASKS
        now = plan.epoch_ns + round(t * NS_PER_S)
        r, v, m, _ = plan.sample(t)
        nav = NavigationState(now, r, v, m)
        posed = replace(problem, initial=nav, final_time_s=plan.duration_s - t)
        if offer := ask(kind, algorithm.update, posed, plan):
            offers.append(dict(time_ns=now, **offer))
    return dict(asked=ASKS, offers=offers)


def main(request_file: str, notes_file: str) -> None:
    request = json.loads(Path(request_file).read_text())
    sys.path[:] = request["path"]
    kind, config = KINDS[request["group"]], request["config"]
    notes = open(notes_file, "w", buffering=1)  # noqa: SIM115 - open until the process ends

    @contextmanager
    def step(name: str) -> Iterator[dict[str, Any]]:
        print(json.dumps(dict(began=name)), file=notes)
        # Nothing catches this signal, so it ends the process, even in the middle of compiled code.
        signal.setitimer(signal.ITIMER_REAL, request["limit_s"])
        note: dict[str, Any] = {}
        yield note
        signal.setitimer(signal.ITIMER_REAL, 0)
        brought = sorted(FORBIDDEN & {m.split(".")[0] for m in list(sys.modules)})
        print(json.dumps(dict(step=name, brought=brought, **note)), file=notes)

    entry = EntryPoint("plugin", request["entry"], request["group"])
    algorithm: Any = None
    make: Callable[..., Any] = lambda: None  # noqa: E731
    with step("load") as note:
        try:
            make = entry.load()
            algorithm = make(**config)
            note["sha256"] = source_sha256(entry.module)
            fits = isinstance(algorithm, kind.protocol) and callable(
                getattr(algorithm, "solve", None)
            )
            note["error"] = "" if fits else f"it does not implement {kind.protocol.__name__}"
        except BaseException as raised:
            note["error"] = f"{type(raised).__name__}: {raised}"
    if note["error"]:
        return
    with step("settings") as note:
        try:
            make(**config, **{UNKNOWN_SETTING: 1})
            note["refused"] = False
        except Exception:
            note["refused"] = True
    for name in request["ask"]:
        if name == IN_FLIGHT:
            with step(name) as note:
                try:
                    note.update(fly(kind, lambda: make(**config), kind.cases()[ORDINARY]))
                except BaseException as raised:
                    note["error"] = f"{type(raised).__name__}: {raised}"
        else:
            with step(name) as note:
                # Made anew each time, in case the plugin changed the last one.
                posed = kind.cases()[ORDINARY if name == AGAIN else name]
                note.update(ask(kind, algorithm.solve, posed))
    print(json.dumps(dict(began="end")), file=notes)


if __name__ == "__main__":
    main(*sys.argv[1:])
