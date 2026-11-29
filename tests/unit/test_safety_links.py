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
