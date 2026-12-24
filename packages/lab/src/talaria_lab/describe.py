"""Says what a scenario asks and what craft it asks it of, for people: `talaria describe`.

Works on a scenario file or on what a run recorded. Nothing here affects a run.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from talaria_contracts import STANDARD_GRAVITY_M_S2

from .config import Scenario, Vehicle, load_yaml
from .problems import pose
from .record import About, Equation, Role, Symbol

DESCRIPTION_SCHEMA = "talaria.description/2"

HEADINGS: dict[Role, str] = dict(
    minimise="Minimise",
    over="Over",
    dynamics="Dynamics",
    control="Control",
    limits="Limits",
    start="Start",
    end="End",
    succeeds="Succeeds If",
)


def _landing_sums(d: dict[str, Any]) -> dict[str, float]:
    vehicle, engine = d["vehicle"], d["vehicle"]["engine"]
    dry, wet = vehicle["dry_mass_kg"], vehicle["dry_mass_kg"] + vehicle["initial_propellant_kg"]
    gravity = math.hypot(*d["scenario"]["guidance"]["gravity_m_s2"])
    return dict(
        starting_mass_kg=wet,
        delta_v_m_s=engine["isp_s"] * STANDARD_GRAVITY_M_S2 * math.log(wet / dry),
        most_thrust_over_starting_weight=engine["max_thrust_n"] / (wet * gravity),
        least_thrust_over_starting_weight=engine["min_thrust_n"] / (wet * gravity),
    )


LANDING = About(
    goal="Fly a lander from where it starts to a stop at its target, on the least propellant. The "
    "lander is a point: it can push in any direction at once, but its engine cannot go below its "
    "least thrust or be turned off.",
    equations=(
        Equation("minimise", "Propellant", r"m(0) - m(t_f)"),
        Equation("over", "Thrust", r"T(t), \quad 0 \le t \le t_f", ("t_f",)),
        Equation("dynamics", "Position", r"\dot r = v"),
        Equation("dynamics", "Velocity", r"\dot v = g + \frac{T}{m}", ("g",)),
        Equation(
            "dynamics", "Mass", r"\dot m = -\frac{\lVert T \rVert}{I_{sp}\, g_0}", ("I_{sp}",)
        ),
        Equation(
            "limits",
            "Thrust",
            r"T_{\text{min}} \le \lVert T \rVert \le T_{\text{max}}",
            (r"T_{\text{min}}", r"T_{\text{max}}"),
        ),
        Equation(
            "limits",
            "Thrust tilt",
            r"T_z \ge \lVert T \rVert \cos\phi_{\text{max}}",
            (r"\phi_{\text{max}}",),
        ),
        Equation(
            "limits",
            "Glide slope",
            r"\lVert (r - r_f)_{xy} \rVert \le (r - r_f)_z \tan\theta",
            (r"\theta", "r_f"),
        ),
        Equation("limits", "Speed", r"\lVert v \rVert \le v_{\text{max}}", (r"v_{\text{max}}",)),
        Equation("limits", "Propellant", r"m \ge m_{\text{dry}}", (r"m_{\text{dry}}",)),
        Equation("start", "Position", "r(0) = r_0", ("r_0",)),
        Equation("start", "Velocity", "v(0) = v_0", ("v_0",)),
        Equation("start", "Mass", r"m(0) = m_{\text{dry}} + m_p", (r"m_{\text{dry}}", "m_p")),
        Equation("end", "Position", "r(t_f) = r_f", ("r_f",)),
        Equation("end", "Velocity", "v(t_f) = v_f", ("v_f",)),
    ),
    symbols=(
        Symbol("r_0", "Start", "scenario.initial.position_m"),
        Symbol("v_0", "Starting velocity", "scenario.initial.velocity_m_s"),
        Symbol("r_f", "Target", "scenario.target.position_m"),
        Symbol("v_f", "Velocity on arrival", "scenario.target.velocity_m_s"),
        # A scenario sets one of these two.
        Symbol("t_f", "Flight time", "scenario.final_time.fixed_s"),
        Symbol("t_f", "Flight time, between", "scenario.final_time.search_s"),
        Symbol("g", "Gravity, as guidance believes", "scenario.guidance.gravity_m_s2"),
        Symbol(r"T_{\text{min}}", "Least thrust", "vehicle.engine.min_thrust_n"),
        Symbol(r"T_{\text{max}}", "Most thrust", "vehicle.engine.max_thrust_n"),
        Symbol("I_{sp}", "Specific impulse", "vehicle.engine.isp_s"),
        Symbol(r"m_{\text{dry}}", "Mass without propellant", "vehicle.dry_mass_kg"),
        Symbol("m_p", "Starting propellant", "vehicle.initial_propellant_kg"),
        Symbol(r"\phi_{\text{max}}", "Most tilt of thrust", "scenario.constraints.max_tilt_deg"),
        Symbol(
            r"\theta",
            "Glide slope, from vertical",
            "scenario.constraints.glide_slope_half_angle_deg",
        ),
        Symbol(r"v_{\text{max}}", "Most speed", "scenario.constraints.max_speed_m_s"),
    ),
    evidence=(
        "Blackmore, Açıkmeşe and Scharf 2010 (doi 10.2514/1.47202): two published cases",
        "Two solvers written by others agree on propellant within 0.2%",
        "Every plan is flown again through separate equations and checked between its points",
    ),
    craft=("vehicle",),
    sums=_landing_sums,
)


def _leaves(node: Any, path: str) -> Iterator[tuple[str, Any]]:
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _leaves(value, f"{path}.{key}")
    elif isinstance(node, list) and any(isinstance(v, dict) for v in node):
        for i, value in enumerate(node):
            yield from _leaves(value, f"{path}.{i}")
    elif node is not None:
        yield path, node


def _find(d: dict[str, Any], path: str) -> Any:
    node: Any = d
    for part in path.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    return node


def _source(d: dict[str, Any], path: str) -> str | None:
    """The nearest one said, for this value or for something that holds it."""
    root, _, rest = path.partition(".")
    said = d[root].get("sources") or {}
    while rest:
        if rest in said:
            return str(said[rest])
        rest = rest.rpartition(".")[0]
    return None


def about(inputs: dict[str, Any]) -> tuple[str, About | None]:
    """The problem's name, and what it says about itself if it says anything."""
    posed = pose(inputs["scenario"])
    return (posed[0].name, posed[0].about) if posed else ("landing", LANDING)


def describe(inputs: dict[str, Any]) -> dict[str, Any]:
    """`inputs` holds `scenario`, and `vehicle` if the problem keeps it apart, as a record has them.

    A problem that says nothing about itself still gets its description and its numbers.
    """
    problem, says = about(inputs)

    def value(path: str) -> dict[str, Any]:
        return dict(path=path, value=_find(inputs, path), source=_source(inputs, path))

    craft = []
    for name in says.craft if says else ():
        found = inputs["vehicle"] if name == "vehicle" else inputs["scenario"].get(name)
        root = name if name == "vehicle" else f"scenario.{name}"
        if found:
            rows = [
                dict(path=p, value=v, source=_source(inputs, p))
                for p, v in _leaves(found, root)
                if p.split(".")[-1] not in ("schema", "id", "fidelity", "type")
                and not p.startswith("vehicle.sources")
            ]
            craft.append(dict(name=name, values=rows))
    symbols = [
        dict(latex=s.latex, meaning=s.meaning, **value(s.path))
        for s in (says.symbols if says else ())
        if _find(inputs, s.path) is not None
    ]
    given = {s["latex"] for s in symbols}
    return dict(
        schema=DESCRIPTION_SCHEMA,
        problem=problem,
        name=inputs["scenario"]["name"],
        description=inputs["scenario"].get("description", ""),
        goal=says.goal if says else "",
        equations=[
            dict(role=e.role, name=e.name, latex=e.latex, uses=list(e.uses))
            for e in (says.equations if says else ())
            if given.issuperset(e.uses)
        ],
        symbols=symbols,
        evidence=list(says.evidence) if says else [],
        craft=craft,
        # Worked out from the values above, and not in any file.
        calculated=says.sums(inputs) if says and says.sums else {},
    )


def _plain(model: BaseModel) -> dict[str, Any]:
    return model.model_dump(mode="json", by_alias=True)


def read(path: Path) -> dict[str, Any]:
    """The inputs of a scenario file, with defaults filled in, or of a recorded run's folder."""
    if path.is_dir():
        record = json.loads((path / "run.json").read_text())
        return {k: record[k] for k in ("scenario", "vehicle") if k in record}
    document = load_yaml(path)
    if posed := pose(document):
        return dict(scenario=_plain(posed[1]))
    scenario = Scenario.model_validate(document)
    vehicle = Vehicle.model_validate(load_yaml(path.parent / scenario.vehicle))
    return dict(scenario=_plain(scenario), vehicle=_plain(vehicle))


def _written(value: Any) -> str:
    if isinstance(value, float | int) and not isinstance(value, bool):
        return f"{value:.6g}"
    if isinstance(value, list):
        return ", ".join(f"({_written(v)})" if isinstance(v, list) else _written(v) for v in value)
    return str(value)


def markdown(d: dict[str, Any]) -> str:
    """The same as a page, with its mathematics as GitHub shows it."""
    out = [f"# {d['name']}", d["description"]]
    if d["goal"]:
        out += ["## Problem", d["goal"]]
    for role, heading in HEADINGS.items():
        lines = [e for e in d["equations"] if e["role"] == role]
        if lines:
            body = " \\\\\n".join(f"{e['latex']} && \\text{{{e['name']}}}" for e in lines)
            out += [f"### {heading}", f"```math\n\\begin{{aligned}}\n{body}\n\\end{{aligned}}\n```"]
    if d["symbols"]:
        out.append("### Given")
        rows = [
            f"| ${s['latex']}$ | {s['meaning']} | {_written(s['value'])} | `{s['path']}` |"
            for s in d["symbols"]
        ]
        out.append("\n".join(["| Symbol | Meaning | Value | Set by |", "|---|---|---|---|", *rows]))
    if d["evidence"]:
        out += ["## Compared with", "\n".join(f"- {e}" for e in d["evidence"])]
    for craft in d["craft"]:
        rows = [
            f"| `{r['path']}` | {_written(r['value'])} | {r['source'] or 'not stated'} |"
            for r in craft["values"]
        ]
        table = ["| Value | | Source |", "|---|---|---|", *rows]
        out += [f"## Craft: {craft['name']}", "\n".join(table)]
    if d["calculated"]:
        rows = [f"| `{k}` | {_written(v)} |" for k, v in d["calculated"].items()]
        out += ["## Calculated", "\n".join(["| Value | |", "|---|---|", *rows])]
    return "\n\n".join(x for x in out if x) + "\n"
