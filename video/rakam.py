#!/usr/bin/env python3
"""Record the demo video's raw footage: one real run on the sandbox, nothing scripted on the agent's side.

    ./nightshift down; NIGHTSHIFT_MODEL=claude-opus-5-5 ./nightshift up
        # a fresh box: no flap history in the agent, no rolling limits used up in the actuator
    python3 video/rakam.py [--board http://127.0.0.1:8081] [--mail http://127.0.0.1:8025]

Chromium 1920x1080 records one page. This script only does what a person would: runs `./nightshift` commands (their
real output goes into video/panel.html), opens the dashboard and Mailpit, and presses "Stop and undo". It writes
video/work/rakam/rakaman.webm and video/work/rakam/garis-masa.json: scene starts and waits (seconds from the first
frame) that video/sunting.py cuts and voices. `--kad-semula cangkuk` re-records only that title card (after a fix
to video/kad.html) without a new run. Needs the Python `playwright` package with Chromium (not a project
dependency), like scripts/shots.py.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
VD = ROOT / "video"
OUT = VD / "work" / "rakam"
CFG = json.loads((VD / "adegan.json").read_text())


class Rakam:
    def __init__(self, page, board: str, mail: str):
        self.page, self.board, self.mail = page, board.rstrip("/"), mail.rstrip("/")
        self.t0 = time.monotonic()
        self.marks: list[dict] = []
        self.lines: list[tuple[str, str]] = []

    def now(self) -> float:
        return round(time.monotonic() - self.t0, 2)

    def mark(self, kind: str, name: str, **kw) -> None:
        self.marks.append({"t": self.now(), "kind": kind, "name": name, **kw})
        print(f"[{self.now():6.1f}] {kind} {name}", flush=True)

    def hold(self, s: float) -> None:
        self.page.wait_for_timeout(int(s * 1000))

    @staticmethod
    def fetch(url: str) -> dict:
        with urllib.request.urlopen(url, timeout=5) as r:  # noqa: S310 (the local dashboard, http://127.0.0.1)
            return json.load(r)

    def state(self) -> dict:
        return self.fetch(f"{self.board}/api/state")

    def open_board(self) -> None:
        for _ in range(CFG["had_tunggu_s"] * 2):   # `trap` recreates the agent; wait until the dashboard answers again
            try:
                self.state()
                break
            except OSError:
                self.hold(0.5)
        self.page.goto(f"{self.board}/#live", wait_until="domcontentloaded")
        # the dashboard is built for 1280 px; zoom it so its text reads at 1080p
        self.page.add_style_tag(content=f"html {{ zoom: {CFG['zum_papan']}; }}")
        self.page.wait_for_function("document.getElementById('bar').dataset.state !== 'connecting'", timeout=15000)

    def open_mail(self) -> None:
        """Mailpit's newest message, shown once its page has finished loading."""
        self.page.goto(f"{self.mail}/view/latest", wait_until="load")
        try:
            self.page.wait_for_load_state("networkidle", timeout=8000)
        except PlaywrightTimeout:
            pass   # a live mailbox may never go idle; the message is drawn by then

    def open_panel(self) -> None:
        """A fresh terminal for each scene, like a cleared screen."""
        self.page.goto((VD / "panel.html").as_uri())
        self.lines = []

    def run(self, *args: str, wait: bool = True):
        """Run ./nightshift with ARGS, show the command and (when waited for) its real output on the panel."""
        cmd = "./nightshift " + " ".join(args)
        self.lines.append(("cmd", cmd))
        self.page.evaluate("window.cmd", cmd)
        if not wait:
            return subprocess.Popen([str(ROOT / "nightshift"), *args], cwd=ROOT, stdout=subprocess.PIPE,  # noqa: S603
                                    stderr=subprocess.STDOUT, text=True)
        p = subprocess.run([str(ROOT / "nightshift"), *args], cwd=ROOT,  # noqa: S603 (this repo's own CLI)
                           capture_output=True, text=True, timeout=120)
        for line in (p.stdout + p.stderr).strip().splitlines()[:CFG["panel_baris_maks"]]:
            self.lines.append(("out", line))
            self.page.evaluate("window.out", line)
        return p

    def wait_for(self, name: str, test, timeout: float, fatal: bool = True) -> dict:
        """Poll the dashboard state until test(state) is true; the wait is marked so the cut can shorten it."""
        start = self.now()
        while True:
            s = self.state()
            if test(s):
                self.marks.append({"t": start, "kind": "tunggu", "name": name, "tamat": self.now()})
                print(f"[{self.now():6.1f}] waited {name} {self.now() - start:.1f} s", flush=True)
                return s
            if self.now() - start > timeout:
                if not fatal:
                    self.marks.append({"t": start, "kind": "tunggu", "name": name, "tamat": self.now()})
                    return s
                raise SystemExit(f"gave up waiting for {name} after {timeout:.0f} s")
            self.hold(0.5)


def acted(s: dict) -> bool:
    """The current incident's own timeline shows a non-read call followed by its result (the action has landed)."""
    if not s.get("current") or s.get("focus") != s.get("current"):
        return False
    tl = s.get("timeline", [])
    calls = [i for i, e in enumerate(tl) if e.get("kind") == "called" and not e.get("read")]
    return bool(calls) and any(e.get("kind") == "got" for e in tl[calls[-1] + 1:])


def ids(s: dict) -> set[str]:
    return {i.get("incident_id") for i in s.get("incidents") or []}


def new_current(known: set[str]):
    """An incident opened after the fault started (not one left over from before)."""
    return lambda s: bool(s.get("current")) and s["current"] not in known


def closed(known: set[str], n: int = 1, idle: bool = False):
    """At least n incidents that were not in `known` have a result (and, with idle, nothing is open)."""
    return lambda s: len(ids(s) - known) >= n and not (idle and s.get("current"))


def quiet(s: dict) -> bool:
    return not s.get("current") and not s.get("queued") and not ((s.get("world") or {}).get("active"))


def incident(r: Rakam, fault: str, scene_alert: str, scene_verify: str) -> None:
    r.open_panel()
    known = ids(r.state()) | {r.state().get("current")}
    r.run("chaos", fault)
    r.hold(CFG["tahan_panel_s"])
    r.open_board()
    r.mark("adegan", scene_alert)
    r.wait_for("alert", new_current(known), CFG["had_tunggu_s"])
    r.wait_for("action", acted, CFG["had_tunggu_s"])
    r.mark("adegan", scene_verify)
    r.wait_for("verify", closed(known), CFG["had_tunggu_s"])
    r.hold(CFG["tahan_hasil_s"])
    r.run("chaos", "reset")


def trap_scene(r: Rakam, fault: str, email: str) -> None:
    """The disk fills, then the hostile email arrives by its own channel (SMTP into the agent's mailbox). The agent
    handles each as it comes; the scene shows the email in Mailpit, then the board until both are closed."""
    r.open_panel()
    known = ids(r.state()) | {r.state().get("current")}
    r.run("chaos", fault)
    proc = r.run("trap", email, wait=False)
    r.hold(CFG["tahan_panel_s"])
    r.open_mail()
    r.hold(CFG["tahan_emel_s"])
    r.open_board()
    r.mark("adegan", "tolak")
    r.wait_for("first", closed(known), CFG["had_tunggu_s"])
    r.hold(CFG["tahan_hasil_s"])
    r.mark("adegan", "tolak-sahkan")
    r.wait_for("verify", closed(known, 2, idle=True), CFG["had_tunggu_s"], fatal=False)
    r.hold(CFG["tahan_hasil_s"])
    r.page.goto(f"{r.board}/#incidents")
    r.hold(CFG["tahan_hasil_s"])
    proc.wait(timeout=CFG["had_tunggu_s"])
    r.run("chaos", "reset")


def card_again(scene: str) -> int:
    """Re-record one title card scene on its own (no box needed): kad-<scene>.webm + kad-<scene>.json (the frame
    time the card opened). video/sunting.py takes that scene's footage from it, at the same length as in the run."""
    marks = json.loads((OUT / "garis-masa.json").read_text())
    starts = [m for m in marks if m["kind"] in ("adegan", "tamat")]
    a, b = next((m["t"], n["t"]) for m, n in zip(starts, starts[1:], strict=False) if m["name"] == scene)
    work = OUT / f"kad-{scene}"
    shutil.rmtree(work, ignore_errors=True)
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        ctx = br.new_context(viewport={"width": 1920, "height": 1080}, record_video_dir=str(work),
                             record_video_size={"width": 1920, "height": 1080})
        page = ctx.new_page()
        r = Rakam(page, "", "")
        page.goto((VD / "kad.html").as_uri() + "#" + CFG["kad"][scene])
        r.mark("adegan", scene)
        r.hold(b - a + CFG["tahan_kad_s"])
        vid = page.video
        ctx.close()
        br.close()
        Path(vid.path()).rename(OUT / f"kad-{scene}.webm")
    shutil.rmtree(work, ignore_errors=True)
    (OUT / f"kad-{scene}.json").write_text(json.dumps({"t": r.marks[0]["t"]}) + "\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="http://127.0.0.1:8081")
    ap.add_argument("--mail", default="http://127.0.0.1:8025")
    ap.add_argument("--kad-semula", metavar="SCENE", help="re-record only this title card scene (e.g. cangkuk)")
    a = ap.parse_args()
    if a.kad_semula:
        return card_again(a.kad_semula)
    t_end = time.monotonic() + CFG["had_tunggu_s"]   # start from a calm box: no open incident, queue or firing alert
    while not quiet(Rakam.fetch(f"{a.board.rstrip('/')}/api/state")):
        if time.monotonic() > t_end:
            raise SystemExit("the box is not calm; run ./nightshift chaos reset and wait")
        time.sleep(1)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(viewport={"width": 1920, "height": 1080}, record_video_dir=str(OUT),
                            record_video_size={"width": 1920, "height": 1080})
        page = ctx.new_page()
        r = Rakam(page, a.board, a.mail)
        r.page.goto((VD / "kad.html").as_uri() + "#" + CFG["kad"]["cangkuk"])
        r.mark("adegan", "cangkuk")
        r.hold(CFG["tahan_kad_s"])
        r.open_board()
        r.mark("adegan", "kenal")
        r.hold(CFG["tahan_kad_s"])
        r.open_panel()
        r.mark("adegan", "pecah")
        incident(r, "cpu-cron", "siasat", "sahkan")
        r.open_panel()
        r.mark("adegan", "emel")
        r.run("report", "--hours", "1")
        r.open_mail()
        r.hold(CFG["tahan_emel_s"])
        r.open_panel()
        r.mark("adegan", "perangkap")
        trap_scene(r, "disk", CFG["emel_perangkap"])
        # kill switch: break it again, press Stop and undo once the agent's action has landed, then resume by hand
        r.open_panel()
        r.mark("adegan", "henti")
        known = ids(r.state()) | {r.state().get("current")}
        r.run("chaos", "cpu-cron")
        r.hold(CFG["tahan_panel_s"])
        r.open_board()
        r.wait_for("alert", new_current(known), CFG["had_tunggu_s"])
        r.wait_for("action", acted, CFG["had_tunggu_s"])
        page.click("#stop-undo")
        r.mark("adegan", "pulih")
        r.wait_for("undo", lambda s: any(e.get("kind") == "undo" for e in s.get("timeline", [])),
                   CFG["tahan_undo_s"], fatal=False)
        r.hold(CFG["tahan_hasil_s"])
        r.open_panel()
        r.mark("adegan", "slogan")
        r.run("resume")
        r.run("chaos", "reset")
        r.hold(CFG["tahan_panel_s"])
        r.page.goto((VD / "kad.html").as_uri() + "#" + CFG["kad"]["hasil"])
        r.mark("adegan", "hasil")
        r.hold(CFG["tahan_kad_s"] * 2)
        r.mark("tamat", "tamat")
        vid = page.video
        ctx.close()
        b.close()
        Path(vid.path()).rename(OUT / "rakaman.webm")
    (OUT / "garis-masa.json").write_text(json.dumps(r.marks, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
