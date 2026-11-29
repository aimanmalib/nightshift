#!/usr/bin/env python3
"""Check that every code link in the given Markdown files points at a line that exists and is not blank.

A code link looks like [`path/to/file.py:42`](path/to/file.py#L42). The text, when it names a line, must name the
same line as the anchor. Paths are relative to the repository root (the parent of this script's folder).
Usage: scripts/check-safety-links.py [FILE.md ...]   (default: SAFETY.md). Exit 1 on any broken link.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\[`?([^`\]]+?)`?\]\(([^)#\s]+)#L(\d+)\)")


def problems(md: Path, root: Path = ROOT) -> list[str]:
    out = []
    for n, row in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
        for text, target, line in LINK.findall(row):
            where = f"{md.name}:{n}: {target}#L{line}"
            path = root / target
            if not path.is_file():
                out.append(f"{where}: file does not exist")
                continue
            lines = path.read_text(encoding="utf-8").splitlines()
            k = int(line)
            if k < 1 or k > len(lines) or not lines[k - 1].strip():
                out.append(f"{where}: line {k} is missing or blank ({len(lines)} lines)")
            named = re.fullmatch(r"(.+):(\d+)", text.strip())
            if named and (named.group(2) != line or not target.endswith(named.group(1))):
                out.append(f"{where}: link text '{text}' names a different place")
    return out


def main(argv: list[str]) -> int:
    files = [Path(a) for a in argv] or [ROOT / "SAFETY.md"]
    found = [p for f in files for p in problems(f)]
    for p in found:
        print(p)
    if not found:
        print(f"code links ok in {', '.join(f.name for f in files)}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
