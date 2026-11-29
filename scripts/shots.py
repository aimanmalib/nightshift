#!/usr/bin/env python3
"""Screenshot the running dashboard into docs/screens/ and fail on horizontal overflow.

    python3 scripts/shots.py [http://127.0.0.1:8080] [--only live-desktop,...] [--suffix -alarm] [--out docs/screens]

Needs the Python `playwright` package with Chromium and WebKit installed on the machine that runs it (it is not a
project dependency). Desktop = Chromium 1440x900; phone = WebKit iPhone 13; narrow = WebKit 320 px wide. Every view is
checked after scrolling: document scrollWidth must not exceed clientWidth.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEWS = [  # (file stem, engine, device or viewport, page hash, language)
    ("live-desktop", "chromium", {"viewport": {"width": 1440, "height": 900}}, "live", "en"),
    ("incidents-desktop", "chromium", {"viewport": {"width": 1440, "height": 900}}, "incidents", "en"),
    ("live-desktop-ms", "chromium", {"viewport": {"width": 1440, "height": 900}}, "live", "ms"),
    ("live-iphone13", "webkit", "iPhone 13", "live", "en"),
    ("incidents-iphone13", "webkit", "iPhone 13", "incidents", "en"),
    ("live-320", "webkit", {"viewport": {"width": 320, "height": 640}, "is_mobile": True, "has_touch": True},
     "live", "ms"),
    ("report-desktop", "chromium", {"viewport": {"width": 1440, "height": 900}}, "report", "en"),
    ("report-iphone13", "webkit", "iPhone 13", "report", "en"),
    ("report-320", "webkit", {"viewport": {"width": 320, "height": 640}, "is_mobile": True, "has_touch": True},
     "report", "ms"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url", nargs="?", default="http://127.0.0.1:8080")
    ap.add_argument("--only", default="", help="comma-separated file stems to take (default: all)")
    ap.add_argument("--suffix", default="", help="added to each file stem, e.g. -alarm")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "docs" / "screens"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    bad = 0
    with sync_playwright() as p:
        for stem, engine, ctx, page_hash, lang in VIEWS:
            if args.only and stem not in args.only.split(","):
                continue
            stem += args.suffix
            browser = getattr(p, engine).launch()
            opts = p.devices[ctx] if isinstance(ctx, str) else ctx
            context = browser.new_context(**opts, color_scheme="dark")
            context.add_init_script(f"localStorage.setItem('nightshift.lang', '{lang}')")
            page = context.new_page()
            page.goto(f"{args.url.rstrip('/')}/#{page_hash}", wait_until="networkidle")
            page.wait_for_timeout(1500)
            if page_hash == "incidents" and page.locator("#results button").count():
                page.locator("#results button").first.click()
                page.wait_for_timeout(800)
            page.evaluate("window.scrollBy(0, 600)")
            page.wait_for_timeout(300)
            sw, cw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path=str(out / f"{stem}.png"), full_page=True)
            ok = sw <= cw
            bad += not ok
            print(f"{stem}: {engine} scrollWidth={sw} clientWidth={cw} {'ok' if ok else 'OVERFLOW'}")
            browser.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
