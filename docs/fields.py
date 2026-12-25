"""Write `docs/scenario-fields.md`, every field of every input file: `uv run python docs/fields.py`.

It reads the models that check those files, and the comments beside their fields. A test fails if
the document is out of date.
"""

import inspect
import io
import tokenize
from pathlib import Path
from typing import Any, get_args

from pydantic import BaseModel
from talaria_lab.campaign import Campaign
from talaria_lab.config import Scenario, Vehicle
from talaria_lab.problems import PROBLEMS

OUT = Path(__file__).with_name("scenario-fields.md")
NEEDED = "needed"
SHARED = {"schema", "name", "description", "frame", "sources"}  # explained in interfaces.md


def comments(model: type[BaseModel]) -> dict[str, str]:
    """What is written beside or just above each field."""
    said: dict[str, str] = {}
    for owner in reversed(model.__mro__):
        if not issubclass(owner, BaseModel) or owner is BaseModel:
            continue
        above: list[str] = []
        name = ""
        for line in tokenize.generate_tokens(io.StringIO(inspect.getsource(owner)).readline):
            text = line.string.removeprefix("#").strip()
            first = line.start[1] == 4 and line.line[:4].isspace()
            if line.type == tokenize.COMMENT and first:
                above.append(text)
            elif line.type == tokenize.COMMENT and name:
                said[name] = text
            elif line.type == tokenize.NAME and first:
                name = line.string if line.string in owner.model_fields else ""
                if name and above:
                    said[name] = " ".join(above)
                above = []
    return said


def models(annotation: Any) -> list[type[BaseModel]]:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    return [m for part in get_args(annotation) for m in models(part)]


def accepts(schema: dict[str, Any]) -> str:
    if options := schema.get("anyOf"):
        return " or ".join(accepts(o) for o in options if o.get("type") != "null")
    if "const" in schema:
        return f"`{schema['const']}`"
    if "enum" in schema:
        return " or ".join(f"`{v}`" for v in schema["enum"])
    kind = schema.get("type")
    if parts := schema.get("prefixItems"):
        each = {accepts(p).strip() for p in parts}
        limits = "" if each == {"number"} else ", each " + ", ".join(sorted(each))
        limits = limits.replace("number ", "")
        return f"{len(parts)} numbers{limits}"
    if kind in ("number", "integer"):
        limits = [
            f"{sign} {schema[key]:g}"
            for key, sign in (
                ("exclusiveMinimum", ">"),
                ("minimum", "≥"),
                ("exclusiveMaximum", "<"),
                ("maximum", "≤"),
            )
            if key in schema
        ]
        return " ".join(["whole number" if kind == "integer" else "number", ", ".join(limits)])
    if kind == "array":
        return "list of " + accepts(schema["items"]).strip()
    return {"string": "text", "object": "a map", "boolean": "true or false"}.get(str(kind), "")


def prose(notes: list[str]) -> str:
    """Notes as sentences on one line."""
    lines = [" ".join(n.split()).rstrip(".") for n in notes if n]
    return " ".join(n[0].upper() + n[1:] + "." for n in lines)


def rows(model: type[BaseModel], path: str = "") -> list[tuple[str, str, str, str]]:
    out = []
    schema = model.model_json_schema(by_alias=True)
    said = comments(model)
    for name, field in model.model_fields.items():
        key = field.alias or name
        if not path and key in SHARED:
            continue
        inner = models(field.annotation)
        if field.is_required():
            default = NEEDED
        elif field.default is None or isinstance(field.default, BaseModel):
            default = ""
        else:
            value = field.default
            default = f"`{list(value) if isinstance(value, tuple) else value}`"
        meaning = said.get(name) or field.description or ""
        if inner:
            many = "[]" if "tuple" in str(field.annotation) else ""
            notes = [meaning] if meaning else []
            notes += [i.__doc__.split("\n\n")[0] for i in inner if i.__doc__ and len(inner) == 1]
            kind = "one of these" if len(inner) > 1 else "a list" if many else "a group"
            out.append((f"{path}{key}{many}", kind, default, prose(notes)))
            for each in inner:
                out += rows(each, f"{path}{key}{many}.")
            continue
        out.append(
            (f"{path}{key}", accepts(schema["properties"][key]).strip(), default, prose([meaning]))
        )
    return out


def table(model: type[BaseModel]) -> str:
    lines = ["| Field | Accepts | If left out | Meaning |", "|---|---|---|---|"]
    lines += [
        f"| `{a}` | {b} | {c} | {d.replace('|', chr(92) + '|')} |" for a, b, c, d in rows(model)
    ]
    return "\n".join(lines) + "\n"


def write() -> str:
    parts = [
        "# Input Fields\n",
        "Written by `docs/fields.py` from the code that checks these files. "
        "[Interfaces](interfaces.md) explains how they fit together, and the fields every file "
        "has: `schema`, `name`, `description`, `frame` and `sources`. Units are in the names: "
        "`_m_s2` is m/s², `_n_s_m` is N s/m.\n",
        '"Needed" means the file is refused without it. A blank means it may be left out, and is '
        "then off, unlimited, or filled in from its own parts.\n",
        "## Powered Descent: Scenario\n",
        "`talaria.scenario/1`\n",
        table(Scenario),
        "## Powered Descent: Vehicle\n",
        "`talaria.vehicle/1`\n",
        table(Vehicle),
        "## Campaign\n",
        "`talaria.campaign/1`\n",
        table(Campaign),
    ]
    for schema, problem in PROBLEMS.items():
        title = problem.name.replace("_", " ").title()
        parts += [f"## {title}\n", f"`{schema}`\n", table(problem.scenario)]
    return "\n".join(parts)


if __name__ == "__main__":
    OUT.write_text(write())
