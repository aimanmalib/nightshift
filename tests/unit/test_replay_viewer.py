"""The recorded-runs viewer (docs/replay/, ADR 0018): every run it lists points at a committed trace whose hash chain
holds, so the page can never link a file that is missing or a trace that was edited."""

from __future__ import annotations

import json
from pathlib import Path

from nightshift_agent.trace import verify_trace

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "docs" / "replay"


def test_every_listed_run_is_a_committed_trace_with_an_intact_chain():
    runs = json.loads((VIEWER / "runs.json").read_text())
    assert len(runs) >= 6
    ids = [r["id"] for r in runs]
    assert len(ids) == len(set(ids))
    for r in runs:
        assert {"id", "group", "title", "path", "why"} <= r.keys(), r
        trace = (VIEWER / r["path"]).resolve()
        assert trace.is_relative_to(ROOT) and trace.suffix == ".jsonl", r["path"]
        assert trace.is_file(), r["path"]
        ok, why = verify_trace(trace)
        assert ok, (r["path"], why)


def test_the_page_uses_no_outside_script_or_style():
    page = (VIEWER / "index.html").read_text()
    assert "<script src" not in page and "<link rel=\"stylesheet\"" not in page
    assert "crypto.subtle.digest(\"SHA-256\"" in page          # the chain is recomputed in the browser
