#!/usr/bin/env python3
"""Render brand/logo.svg onto a dark rounded tile as PNG (the README header logo).

    python3 brand/render-png.py [SIZE ...]      (default: 512)   -> brand/logo-<SIZE>.png

The mark is drawn for dark backgrounds (light moon, accent undo arrow), so the tile uses the dark background token
from docs/DESIGN.md and stays readable on GitHub's light and dark themes. Needs the Python `playwright` package
with Chromium on the machine that runs it (not a project dependency).
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
TILE = "#0b1010"        # warna.gelap.latar
RADIUS = 0.22           # corner radius as a share of the tile
MARK = 0.72             # mark size as a share of the tile


def page_html(svg: str, size: int) -> str:
    return (f"<html><body style='margin:0;background:transparent'><div id='tile' style='width:{size}px;height:{size}px;"
            f"border-radius:{RADIUS * size}px;background:{TILE};display:grid;place-items:center'>"
            f"<div style='width:{MARK * size}px;height:{MARK * size}px'>"
            f"{svg.replace('width=\"64\" height=\"64\"', 'width=\"100%\" height=\"100%\"')}</div></div></body></html>")


def main(sizes: list[int]) -> int:
    svg = (HERE / "logo.svg").read_text(encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for size in sizes:
            page.set_viewport_size({"width": size, "height": size})
            page.set_content(page_html(svg, size))
            out = HERE / f"logo-{size}.png"
            page.locator("#tile").screenshot(path=str(out), omit_background=True)
            print(out)
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main([int(a) for a in sys.argv[1:]] or [512]))
