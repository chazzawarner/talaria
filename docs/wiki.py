"""Write the documents as GitHub wiki pages: `python docs/wiki.py OUT_DIR`.

The files here stay the originals. The brief in `handoff/`, the decision records and the
project's own planning are left out; links to them go to the repository.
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
    "Build On It": ["make-your-own", "interfaces", "scenario-fields"],
    "Evidence": ["test-results", "verification", "math/pdg"],
}
LEFT_OUT = {
    "handoff",
    "adr",
    "plan.md",
    "decision-log.md",
    "open-questions.md",
    "design-review.md",
    "keep-out-zones.md",
}


def title(path: Path) -> str:
    return path.read_text().splitlines()[0].removeprefix("# ")


def page(path: Path) -> str:
    """The name of a document's page."""
    return re.sub(r"[^\w]+", "-", title(path)).strip("-")


def convert(path: Path, pages: dict[Path, str]) -> str:
    def find(target: str) -> Path:
        file = Path(os.path.normpath(path.parent / target))
        if not file.exists():
            raise SystemExit(f"error: {path.relative_to(REPO)} links to {target}, which is missing")
        return file

    def link(match: re.Match[str]) -> str:
        target, hash_, anchor = match[1].partition("#")
        if "://" in target or not target:
            return match[0]
        file = find(target)
        if file in pages:
            return f"]({URL}/wiki/{pages[file]}{hash_}{anchor})"
        kind = "tree" if file.is_dir() else "blob"
        return f"]({URL}/{kind}/main/{file.relative_to(REPO)}{hash_}{anchor})"

    def picture(match: re.Match[str]) -> str:
        if "://" in match[2]:
            return match[0]
        return f'{match[1]}="{URL}/raw/main/{find(match[2]).relative_to(REPO)}"'

    text = re.sub(r"\]\(([^)\s]+)\)", link, path.read_text())
    text = re.sub(r'\b(src|srcset)="([^"]+)"', picture, text)
    return text.split("\n", 1)[1].lstrip()  # the wiki prints the title above the page


def main(out: Path) -> None:
    files = [f for f in sorted(DOCS.rglob("*.md")) if not LEFT_OUT & set(f.relative_to(DOCS).parts)]
    pages = {f: page(f) for f in files}
    if len({name.lower() for name in pages.values()}) < len(pages):
        raise SystemExit("error: two documents would have the same page")
    sections = {name: [DOCS / f"{d}.md" for d in docs] for name, docs in SECTIONS.items()}
    listed = {f for docs in sections.values() for f in docs}
    sections["More"] = [f for f in files if f not in listed]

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
