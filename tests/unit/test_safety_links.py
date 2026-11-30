"""SAFETY.md links each guardrail to a line of code; the links must keep pointing at real lines."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_safety_links", ROOT / "scripts" / "check-safety-links.py")
links = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(links)


def test_safety_md_links_point_at_real_lines():
    assert (ROOT / "SAFETY.md").read_text().count("#L") >= 20
    assert links.problems(ROOT / "SAFETY.md") == []


def test_broken_links_are_reported(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n\ny = 2\n")
    md = tmp_path / "S.md"
    md.write_text("[`a.py:1`](a.py#L1) [`a.py:2`](a.py#L2) [`a.py:9`](a.py#L9)\n"
                  "[`b.py:1`](b.py#L1) [`a.py:3`](a.py#L1)\n")
    out = links.problems(md, root=tmp_path)
    assert len(out) == 4
    assert any("blank" in p and "#L2" in p for p in out)
    assert any("missing" in p and "#L9" in p for p in out)
    assert any("does not exist" in p for p in out)
    assert any("different place" in p for p in out)

# What each SAFETY.md code link must point at. A link whose line no longer starts with one of these has drifted (the
# check above only proves the line exists): move the link to the line that now holds it. Second review, 1 Dec 2026.
LINK_TARGETS = {
    "box/actuator/auth.py": [
        "return hmac.compare_digest(value.encode(), expec"
    ],
    "compose.yaml": [
        "cap_drop: [ALL]"
    ],
    "nightshift_agent/policy.py": [
        "def evaluate(policy: dict, proposal: ops.Proposa",
        "# 1. HALT refuses everything.",
        "# 2. Known operation, arguments valid.",
        "def _scope(policy: dict, op: str, spec: ops.Acti",
        "def _evidence(ids: list[str], spec: ops.ActionSp",
        "# 5. Provenance: every service, path and pid in ",
        "def _limits(policy: dict, op: str, target: str, ",
        "def _window(policy: dict, op: str, args: ops._Ar",
        "def _verify(policy: dict, raw: dict | None, inci",
        "def _too_loose(lim: dict, raw: dict, alert_path:"
    ],
    "nightshift_agent/incident.py": [
        "decision = policy.evaluate(self.deps.policy, pro",
        "self.close(\"escalated\", \"the alert is flapping (",
        "self.close(\"escalated\", f\"LLM unavailable: {exc}"
    ],
    "nightshift_agent/evidence.py": [
        "ECHOED_LABELS = {\"http_check\": (\"path\",), \"read_",
        "def wrap_untrusted(source: str, text: str) -> st"
    ],
    "box/actuator/app.py": [
        "kwargs, target, labels, refusal = ops.check_acti",
        "if rt.state.halted():",
        "\"reason\": \"halted: no new leases until resumed i",
        "def halt_box(rt: Runtime, reason: str, undo: boo"
    ],
    "box/actuator/guard.py": [
        "def service(s: Settings, name: str) -> Refusal |",
        "def protected_hit(s: Settings, path: str) -> str",
        "def path(s: Settings, op: str, raw: str) -> tupl",
        "def rate(s: Settings, history: list[dict], op: s"
    ],
    "box/actuator/effects.py": [
        "Nothing here deletes a file: quarantine moves, l",
        "shutil.move(str(src), str(dest))"
    ],
    "nightshift_agent/journal.py": [
        "os.fsync(fd)"
    ],
    "nightshift_agent/verify.py": [
        "def verify_or_undo(incident_id: str, spec: ops.V"
    ],
    "nightshift_agent/web.py": [
        "@r.get(\"/api/events\")",
        "def spent_today(ledger: Ledger, now: float | Non"
    ],
    "nightshift_agent/killswitch.py": [
        "def stop(self, by: str, undo: bool = False) -> d"
    ],
    "box/actuator/state.py": [
        "def halt(self, reason: str, now: float | None = ",
        "os.killpg(run.proc.pid, signal.SIGKILL)",
        "if not lease_id or self.halted():",
        "def halted(self) -> bool:"
    ],
    "box/actuator/plans.py": [
        "def plan(ctx: dict, op: str, args: dict) -> dict"
    ],
    "box/actuator/cli.py": [
        "r = sub.add_parser(\"resume\", help=\"clear a HALT "
    ],
    "nightshift_agent/trace.py": [
        "\"prev_sha256\": self.prev, \"kind\": kind, **data}",
        "def verify_trace(path: str | os.PathLike, expect"
    ],
    "nightshift_agent/replay.py": [
        "def replay(events: list[dict], policy_cfg: dict)"
    ],
    "nightshift_agent/intake.py": [
        "flapping=len(fired) >= int(self.cfg[\"flap_cycles",
        "def retry_after(self, job: Job, status: str, llm"
    ]
}


def test_every_safety_link_points_at_the_code_it_describes():
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    text = (root / "SAFETY.md").read_text()
    seen = {}
    for m in re.finditer(r"\[`[^`]+`\]\(([^)#]+)#L(\d+)\)", text):
        path, n = m.group(1), int(m.group(2))
        line = (root / path).read_text().split("\n")[n - 1].strip()
        hits = [t for t in LINK_TARGETS.get(path, []) if line.startswith(t)]
        assert hits, f"SAFETY.md links {path}#L{n}, which is now: {line[:80]!r}"
        seen.setdefault(path, set()).update(hits)
    for path, targets in LINK_TARGETS.items():
        missing = set(targets) - seen.get(path, set())
        assert not missing, f"no SAFETY.md link reaches {path}: {missing}"
