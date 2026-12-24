"""Write the documents as GitHub wiki pages: `python docs/wiki.py OUT_DIR`.

The files here stay the originals. The brief in `handoff/` is left out, being history.
"""

import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
URL = "https://github.com/chazzawarner/talaria"
SECTIONS = {
    "Start Here": ["problems", "architecture", "frames"],
    "Evidence": ["test-results", "verification", "math/pdg"],
    "Direction": ["plan", "decision-log", "open-questions", "design-review"],
}


def title(path: Path) -> str:
    return path.read_text().splitlines()[0].removeprefix("# ")


def page(path: Path) -> str:
    """The name of a document's page. Decision records are too long-winded for theirs."""
    if path.parent.name == "adr":
        number, _, rest = path.stem.partition("-")
        return f"ADR-{int(number):02}-{rest}"
    return re.sub(r"[^\w]+", "-", title(path)).strip("-")


def convert(path: Path, pages: dict[Path, str]) -> str:
    def link(match: re.Match[str]) -> str:
        target, hash_, anchor = match[1].partition("#")
        if "://" in target or not target:
            return match[0]
        file = Path(os.path.normpath(path.parent / target))
        if not file.exists():
            raise SystemExit(f"error: {path.relative_to(REPO)} links to {target}, which is missing")
        if file in pages:
            return f"]({URL}/wiki/{pages[file]}{hash_}{anchor})"
        kind = "tree" if file.is_dir() else "blob"
        return f"]({URL}/{kind}/main/{file.relative_to(REPO)}{hash_}{anchor})"

    text = re.sub(r"\]\(([^)\s]+)\)", link, path.read_text())
    # The wiki prints the page's name above it, which for a decision record is not its title.
    return text if path.parent.name == "adr" else text.split("\n", 1)[1].lstrip()


def main(out: Path) -> None:
    files = [f for f in sorted(DOCS.rglob("*.md")) if "handoff" not in f.parts]
    pages = {f: page(f) for f in files}
    if len({name.lower() for name in pages.values()}) < len(pages):
        raise SystemExit("error: two documents would have the same page")
    sections = {name: [DOCS / f"{d}.md" for d in docs] for name, docs in SECTIONS.items()}
    listed = {f for docs in sections.values() for f in docs}
    records = [f for f in files if f.parent.name == "adr"]
    sections["More"] = [f for f in files if f not in listed and f not in records]
    sections["Decision Records"] = records

    def contents(level: str) -> str:
        return "\n".join(
            f"{level} {name}\n\n"
            + "".join(f"- [{title(f)}]({URL}/wiki/{pages[f]})\n" for f in docs)
            for name, docs in sections.items()
            if docs
        )

    out.mkdir(parents=True, exist_ok=True)
    for file, name in pages.items():
        (out / f"{name}.md").write_text(convert(file, pages))
    home = f"Talaria poses, flies and checks spacecraft guidance problems. [Repository]({URL})\n\n"
    (out / "Home.md").write_text(home + contents("##"))
    (out / "_Sidebar.md").write_text(f"[Home]({URL}/wiki)\n\n" + contents("###"))
    (out / "_Footer.md").write_text(
        f"Copied from [`docs/`]({URL}/tree/main/docs). Make changes there, not here.\n"
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
