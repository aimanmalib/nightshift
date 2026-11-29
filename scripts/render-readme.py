#!/usr/bin/env python3
"""Render the READMEs the way a judge's browser shows them and fail on a broken image, file link or anchor.

    python3 scripts/render-readme.py [--out DIR]

Needs the Python packages `markdown-it-py` and `playwright` with Chromium and WebKit (not project
dependencies). Each README is rendered to HTML with the repository root as its base URL, then opened in Chromium
1280x900 and WebKit iPhone 13. Checks:
- every repository-relative image loads (naturalWidth > 0) and every relative link points at a tracked file;
- every in-page link (#name) matches a heading slug computed with GitHub's rule;
- the page has no horizontal overflow outside code blocks.
External images (CI badge, shields.io) are reported but do not fail the run: the CI badge of a private repository
only loads for signed-in users. Screenshots go to --out (default $AUTOPILOT_BUKTI_DIR or ./readme-shots).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from markdown_it import MarkdownIt
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["README.md", "README.ms.md"]
VIEWS = [("desktop", "chromium", {"viewport": {"width": 1280, "height": 900}}), ("iphone13", "webkit", "iPhone 13")]
STYLE = (
    "body{font-family:-apple-system,system-ui,sans-serif;max-width:880px;margin:0 auto;padding:16px;line-height:1.5}"
    "img{max-width:100%;height:auto}pre{overflow:auto}table{display:block;overflow:auto}"
)


def slug(text: str) -> str:
    """GitHub heading anchor: lower case, drop punctuation except '-' and '_', spaces become '-'."""
    s = text.strip().lower()
    s = re.sub(r"[^\w\- ]", "", s)
    return s.replace(" ", "-")


def heading_slugs(md: str) -> set[str]:
    seen: dict[str, int] = {}
    out = set()
    tokens = MarkdownIt("commonmark").enable("table").parse(md)
    for i, tok in enumerate(tokens):
        if tok.type == "heading_open":
            text = re.sub(r"`|\*|_(?=\w)|\[|\]\([^)]*\)", "", tokens[i + 1].content)
            base = slug(text)
            n = seen.get(base, 0)
            seen[base] = n + 1
            out.add(base if n == 0 else f"{base}-{n}")
    return out


def render(name: str) -> Path:
    md = (ROOT / name).read_text(encoding="utf-8")
    body = MarkdownIt("commonmark", {"html": True}).enable("table").render(md)
    html = (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<base href="{ROOT.as_uri()}/"><style>{STYLE}</style></head><body>{body}</body></html>')
    out = ROOT / f".render-{name}.html"
    out.write_text(html, encoding="utf-8")
    return out


CHECK_JS = """() => {
  const imgs = [...document.images].map(i => ({src: i.getAttribute('src'), ok: i.complete && i.naturalWidth > 0}));
  const links = [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href'));
  const doc = document.documentElement;
  return {imgs, links, overflow: doc.scrollWidth > doc.clientWidth};
}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.environ.get("AUTOPILOT_BUKTI_DIR") or str(ROOT / "readme-shots"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    git = ["git", "-C", str(ROOT), "ls-files"]
    tracked = set(subprocess.run(git, capture_output=True, text=True, check=True).stdout.split())  # noqa: S603,S607 (fixed program)
    problems: list[str] = []
    files = {name: render(name) for name in PAGES}
    try:
        with sync_playwright() as p:
            for view, engine, device in VIEWS:
                browser = getattr(p, engine).launch()
                opts = p.devices[device] if isinstance(device, str) else device
                for name, html in files.items():
                    slugs = heading_slugs((ROOT / name).read_text(encoding="utf-8"))
                    page = browser.new_context(**opts).new_page()
                    page.goto(html.as_uri(), wait_until="load")
                    page.wait_for_timeout(1500)
                    r = page.evaluate(CHECK_JS)
                    for img in r["imgs"]:
                        external = img["src"].startswith("http")
                        if not img["ok"]:
                            msg = f"{view} {name}: image did not load: {img['src']}"
                            if external:
                                print("note:", msg, "(external)")
                            else:
                                problems.append(msg)
                    for href in r["links"]:
                        if href.startswith("#"):
                            if href[1:] not in slugs:
                                problems.append(f"{view} {name}: anchor without heading: {href}")
                        elif not re.match(r"[a-z]+:", href) and href.split("#")[0] not in tracked:
                            problems.append(f"{view} {name}: link to an untracked file: {href}")
                    if r["overflow"]:
                        problems.append(f"{view} {name}: horizontal overflow")
                    page.screenshot(path=str(out / f"readme-{name.split('.')[1] if name.count('.') > 1 else 'en'}"
                                                 f"-{view}.png"), full_page=True)
                    print(f"{view} {name}: {len(r['imgs'])} images, {len(r['links'])} links checked")
                browser.close()
    finally:
        for html in files.values():
            html.unlink(missing_ok=True)
    for line in problems:
        print("FAIL:", line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
