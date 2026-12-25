"""Make GitHub-renderable Mermaid diagrams from the comments beside the logic."""

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "sales_forecasting"
DESTINATION = ROOT / "docs" / "BUSINESS_LOGIC.md"


def diagrams():
    found = {}
    for path in sorted(SOURCE.iterdir()):
        if path.suffix not in (".py", ".sql", ".html", ".js"):
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        for index, line in enumerate(lines):
            header = re.fullmatch(r"\s*(#|--|//) Diagram (\d+) \| (.+)", line)
            if not header:
                continue
            mark, number, title = header.groups()
            if number in found:
                raise ValueError("Duplicate diagram " + number)
            body = []
            for entry in lines[index + 1 :]:
                code = entry.lstrip().removeprefix(mark + " ")
                if code == "End diagram":
                    break
                body.append(code)
            else:
                raise ValueError("Unclosed diagram in " + str(path))
            if not body or not body[0].startswith("flowchart "):
                raise ValueError("Expected a Mermaid flowchart")
            found[number] = (title, path.name, index + 1, "\n".join(body))
    return dict(sorted(found.items()))


def markdown():
    parts = [
        "# Business logic",
        "These diagrams come from the source comments. Select a filename to read the implementation.",
    ]
    for number, (title, filename, line, body) in diagrams().items():
        parts.append(f"## {number} · {title}")
        parts.append(f"[{filename}](../sales_forecasting/{filename}#L{line})")
        parts.append("```mermaid\n" + body + "\n```")
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = markdown()
    if args.check:
        if DESTINATION.read_text(encoding="utf-8") != result:
            raise SystemExit(
                "Run python scripts/build_diagrams.py and review the generated diagrams."
            )
    else:
        DESTINATION.write_text(result, encoding="utf-8")
