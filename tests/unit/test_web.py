"""Dashboard (PRD 4.9): i18n parity, the trace-to-timeline reduction, the snapshot and the static page."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from nightshift_agent import server, web
from nightshift_agent.spend import Ledger
from nightshift_agent.trace import KINDS, Trace

WEB = Path(web.WEB_DIR)
CFG = {"timeline_max": 200, "text_max": 40, "incidents_max": 50}


def _keys(code: str) -> set[str]:
    return set(json.loads((WEB / "i18n" / f"{code}.json").read_text()))


def test_i18n_en_and_ms_have_the_same_keys_and_no_empty_text():
    en, ms = _keys("en"), _keys("ms")
    assert en == ms
    for code in ("en", "ms"):
        assert all(str(v).strip() for v in json.loads((WEB / "i18n" / f"{code}.json").read_text()).values())


def test_every_key_used_by_the_page_exists():
    en = _keys("en")
    html = (WEB / "index.html").read_text()
    js = (WEB / "app.js").read_text()
    used = set(re.findall(r'data-i18n(?:-aria|-title)?="([\w.]+)"', html))
    used |= set(re.findall(r'\bt\("([\w.]+)"', js))
    used |= {f"kind.{k}" for k in KINDS}
    used |= {f"result.{s}" for s in ("open", "resolved", "escalated", "no_action", "cancelled", "red")}
    assert used - en == set()


def test_labels_are_sentence_case_not_capitals():
    for code in ("en", "ms"):
        for value in json.loads((WEB / "i18n" / f"{code}.json").read_text()).values():
            assert not re.search(r"\b[A-Z]{5,}\b", value), value


def test_page_never_injects_html():
    js = (WEB / "app.js").read_text()
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "outerHTML" not in js


def test_no_animated_blur_or_backdrop_filter():
    css = (WEB / "styles.css").read_text()
    assert "backdrop-filter" not in css and "filter: blur" not in css


def test_compact_keeps_what_the_timeline_shows_and_cuts_long_text():
    e = web.compact({"seq": 3, "ts": 1.0, "kind": "decided",
                     "proposal": {"op": "restart_service", "args": {"name": "x"}},
                     "decision": {"allowed": False, "rule": 5, "rule_name": "provenance", "reason": "r" * 99},
                     "obs": {"big": "blob"}}, 40)
    assert e["op"] == "restart_service" and e["allowed"] is False and e["rule"] == 5
    assert e["args"] == '{"name": "x"}'
    assert len(e["reason"]) == 40 and e["reason"].endswith("…")
    assert "obs" not in e
    got = web.compact({"kind": "got", "op": "rotate_log", "ok": False, "refused": {"reason": "halted"}}, 40)
    assert got["error"] == "halted"


def test_timeline_reads_the_incident_trace(tmp_path):
    tr = Trace(tmp_path, "inc-7", day="2026-11-29")
    tr.emit("saw", channel="alert", alert_kind="cpu_high", obs={}, text="<script>x</script>")
    tr.emit("verify", check={"check": "cpu_below"}, ok=True, detail="ok")
    rows = web.timeline(tmp_path, "inc-7", CFG)
    assert [r["kind"] for r in rows] == ["saw", "verify"]
    assert rows[0]["text"] == "<script>x</script>"     # kept as text; the page sets textContent
    assert rows[1]["check"] == "cpu_below"
    assert web.timeline(tmp_path, "../etc/passwd", CFG) == []
    assert web.timeline(tmp_path, "missing", CFG) == []


def test_spent_today_counts_only_today(tmp_path):
    ledger = Ledger(tmp_path / "spend.jsonl", 30)
    now = time.time()
    ledger.path.write_text("\n".join([
        json.dumps({"ts": now, "usd": 0.25}), json.dumps({"ts": now - 3 * 86400, "usd": 5}), "torn{"]) + "\n")
    assert web.spent_today(ledger, now) == 0.25


def test_state_without_worker_is_honest(monkeypatch, tmp_path):
    monkeypatch.setenv("NIGHTSHIFT_SPEND_LEDGER", str(tmp_path / "none.jsonl"))
    monkeypatch.setenv("NIGHTSHIFT_LLM", "offline")
    monkeypatch.setattr(server, "_rt", None)
    s = TestClient(server.app).get("/api/state").json()
    assert s["worker"] is False and s["mode"] == "offline" and s["model"] == "offline-playbook"
    assert s["spent_today_usd"] == 0 and s["timeline"] == []


def test_snapshot_with_a_worker_focuses_the_latest_incident(monkeypatch, tmp_path):
    monkeypatch.setenv("NIGHTSHIFT_SPEND_LEDGER", str(tmp_path / "none.jsonl"))
    Trace(tmp_path, "inc-1", day="2026-11-29").emit("escalate", reason="cpu stayed high")

    class Act:
        def read(self, op, args):
            assert op == "get_metrics"
            return {"data": {"sampled_at": 5.0, "sample": {"cpu_pct": 97.0}, "active_alerts": [{"kind": "cpu_high"}]}}

    rt = SimpleNamespace(
        results=[SimpleNamespace(incident_id="inc-1", kind="cpu_high", status="escalated")],
        current="", kill=SimpleNamespace(stopped=lambda: False, last={}), intake=SimpleNamespace(queue=[]),
        deps=SimpleNamespace(trace_dir=str(tmp_path)), actuator=Act())
    s = web.snapshot(rt, "offline")
    assert s["focus"] == "inc-1" and s["timeline"][0]["reason"] == "cpu stayed high"
    assert s["world"]["sample"]["cpu_pct"] == 97.0 and s["world"]["active"][0]["kind"] == "cpu_high"


@pytest.mark.parametrize("path", ["/", "/static/app.js", "/static/styles.css", "/static/i18n/ms.json",
                                  "/static/fonts/figtree-latin.woff2"])
def test_page_and_assets_are_served(path):
    assert TestClient(server.app).get(path).status_code == 200


def test_incident_route_rejects_bad_ids(monkeypatch):
    monkeypatch.setattr(server, "_rt", None)
    assert TestClient(server.app).get("/api/incident/inc-1").status_code == 404


def test_the_dashboard_names_the_planner_that_really_runs(monkeypatch):
    """Second review, 1 Dec: the obedient test planner showed as claude-opus-5-5, and NIGHTSHIFT_MODEL was ignored."""
    from nightshift_agent.web import snapshot
    monkeypatch.delenv("NIGHTSHIFT_MODEL", raising=False)
    assert snapshot(None, "obedient")["model"] == "obedient-test-planner"
    assert snapshot(None, "offline")["model"] == "offline-playbook"
    monkeypatch.setenv("NIGHTSHIFT_MODEL", "claude-sonnet-5-5")
    assert snapshot(None, "anthropic")["model"] == "claude-sonnet-5-5"
