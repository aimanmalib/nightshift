#!/usr/bin/env python3
"""Cut the raw recording into the demo video: shorten long waits (labelled "+N s"), lay the narration over each scene,
burn English captions. Nothing in the footage is changed or added; time is only removed, or a scene's last frame is
held while its narration finishes.

    python3 video/sunting.py      # video/work/rakam/{rakaman.webm,garis-masa.json} -> video/work/rakam/mentah.mp4
    python3 video/sunting.py --sari-sahaja    # only video/demo.srt (captions file), no encode

A title card scene re-recorded with `rakam.py --kad-semula <scene>` (kad-<scene>.webm) is cut from that clip instead.

Then `pakej video akhir <repo> --masuk video/work/rakam/mentah.mp4` normalises loudness and writes video/demo.mp4.
Values (scene lines, gaps, labels) live in video/adegan.json; narration text in video/skrip.json.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

VD = Path(__file__).resolve().parent
RK = VD / "work" / "rakam"
SUARA = VD / "work" / "suara"
CFG = json.loads((VD / "adegan.json").read_text())


def scenes(marks: list[dict]) -> list[dict]:
    """Scene marks -> [{id, a, b, cuts: [(c0, c1, label)]}] in source seconds."""
    starts = [m for m in marks if m["kind"] in ("adegan", "tamat")]
    keep = float(CFG["tunggu_simpan_s"])
    out = []
    for m, nxt in zip(starts, starts[1:], strict=False):
        cuts = []
        for w in marks:
            if w["kind"] != "tunggu" or not (m["t"] <= w["t"] and w["tamat"] <= nxt["t"]):
                continue
            if w["tamat"] - w["t"] >= keep + float(CFG["lompat_min_s"]):
                c0, c1 = w["t"] + keep / 2, w["tamat"] - keep / 2
                label = CFG["label_lompat"].format(s=round(c1 - c0), apa=CFG["label_tunggu"].get(w["name"], w["name"]))
                cuts.append((c0, c1, label))
        out.append({"id": m["name"], "a": m["t"], "b": nxt["t"], "cuts": sorted(cuts)})
    return out


def duration(p: Path) -> float:
    argv = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]
    r = subprocess.run(argv, capture_output=True, text=True, check=True)  # noqa: S603,S607 (fixed program)
    return float(r.stdout)


def words(al: dict) -> list[tuple[str, float, float]]:
    """ElevenLabs character timings -> [(word, start, end)]."""
    out, cur, s, e = [], "", 0.0, 0.0
    timing = zip(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"], strict=True)
    for ch, a, b in timing:
        if ch.isspace():
            if cur:
                out.append((cur, s, e))
            cur = ""
            continue
        if not cur:
            s = a
        cur, e = cur + ch, b
    if cur:
        out.append((cur, s, e))
    return out


def caption_groups(text: str, spoken: list[tuple[str, float, float]], n: int) -> list[tuple[str, float, float]]:
    """Split caption text at sentence ends or every n words; map each group onto the spoken words by share of length."""
    groups, g = [], []
    for w in text.split():
        g.append(w)
        if len(g) >= n or re.search(r"[.!?:]$", w):
            groups.append(" ".join(g))
            g = []
    if g:
        groups.append(" ".join(g))
    total, acc, out = sum(len(x) for x in groups), 0, []
    for x in groups:
        k0 = min(int(acc / total * len(spoken)), len(spoken) - 1)
        acc += len(x)
        k1 = max(min(round(acc / total * len(spoken)) - 1, len(spoken) - 1), k0)
        out.append((x, spoken[k0][1], spoken[k1][2]))
    return out


def ts(t: float) -> str:
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
{fmt}
Style: Cap,Figtree,44,&H00FAFAFA,&H00FAFAFA,&H2A101010,&H2A101010,1,0,0,0,100,100,0,0,3,14,0,2,200,200,56,1
Style: Jump,Geist Mono,34,&H00101010,&H00101010,&H00FAFAFA,&H00FAFAFA,1,0,0,0,100,100,0,0,3,10,0,7,60,60,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""".replace("{fmt}", "Format: " + ", ".join((
    "Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline",
    "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
    "Encoding")))


def srt(caps: list[tuple[float, float, str]]) -> str:
    def stamp(t: float) -> str:
        ms = max(0, round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "".join(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n" for i, (a, b, text) in enumerate(caps, start=1))


def main() -> int:
    marks = json.loads((RK / "garis-masa.json").read_text())
    skrip = {b["id"]: b for b in json.loads((VD / "skrip.json").read_text())["baris"]}
    lines_of = {s["id"]: s["baris"] for s in CFG["adegan"]}
    filt, labels, audio, events, caps, n, t_out = [], [], [], [], [], 0, 0.0
    # a title card re-recorded on its own (rakam.py --kad-semula) replaces that scene's footage, same length
    redo = [k.stem.removeprefix("kad-") for k in sorted(RK.glob("kad-*.webm"))]
    clips = {sid: (i, json.loads((RK / f"kad-{sid}.json").read_text())["t"]) for i, sid in enumerate(redo, start=1)}
    for sc in scenes(marks):
        src, shift = clips.get(sc["id"], (0, sc["a"]))
        shift -= sc["a"]
        segs, pos = [], sc["a"]
        for c0, c1, label in sc["cuts"]:
            segs.append((pos, c0, None))
            pos = c1
            labels.append(label)
            segs.append((pos, None, label))   # placeholder joined below
        segs.append((pos, sc["b"], None))
        clean, pend = [], None
        for a, b, label in segs:
            if b is None:
                pend = label
                continue
            clean.append((a, b, pend))
            pend = None
        foot = sum(b - a for a, b, _ in clean)
        voice = [(lid, SUARA / f"{lid}.mp3") for lid in lines_of.get(sc["id"], [])]
        need = (CFG["awal_baris_s"] + sum(duration(p) for _, p in voice)
                + CFG["jarak_baris_s"] * max(len(voice) - 1, 0) + (CFG["ekor_adegan_s"] if voice else 0))
        hold = max(0.0, need - foot)
        t_scene = t_out
        for i, (a, b, label) in enumerate(clean):
            pad = f",tpad=stop_mode=clone:stop_duration={hold:.3f}" if (i == len(clean) - 1 and hold > 0) else ""
            cut = f"trim=start={a + shift:.3f}:end={b + shift:.3f},setpts=PTS-STARTPTS,fps=30{pad}"
            filt.append(f"[{src}:v]{cut}[v{n}]")
            if label:
                events.append(f"Dialogue: 1,{ts(t_out)},{ts(t_out + CFG['label_s'])},Jump,,0,0,0,,{label}")
            t_out += (b - a) + (hold if pad else 0)
            n += 1
        t = t_scene + CFG["awal_baris_s"]
        for lid, p in voice:
            d = duration(p)
            audio.append((p, t))
            al = json.loads((SUARA / f"{lid}.json").read_text())["al"]
            groups = caption_groups(skrip[lid]["sari"], words(al), CFG["sari_maks_perkataan"])
            for i, (text, s0, s1) in enumerate(groups):
                c0 = t + s0 - 0.05
                c1 = t + s1 + 0.2 if i + 1 == len(groups) else min(t + s1 + 0.2, t + groups[i + 1][1] - 0.1)
                events.append(f"Dialogue: 0,{ts(c0)},{ts(c1)},Cap,,0,0,0,,{text}")   # one caption on screen at a time
                caps.append((c0, c1, text))
            t += d + CFG["jarak_baris_s"]
    (RK / "sari.ass").write_text(ASS_HEAD + "\n".join(events) + "\n")
    (VD / "demo.srt").write_text(srt(caps))   # the same captions as a file, for the video host
    if "--sari-sahaja" in sys.argv:
        return 0
    inputs = ["-i", str(RK / "rakaman.webm")]
    for sid in redo:
        inputs += ["-i", str(RK / f"kad-{sid}.webm")]
    for p, _ in audio:
        inputs += ["-i", str(p)]
    filt.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cat]")
    fonts = (VD.parent / "web" / "fonts").as_posix()
    filt.append(f"[cat]ass={(RK / 'sari.ass').as_posix()}:fontsdir={fonts}[vout]")
    for i, (_, at) in enumerate(audio, start=1):
        filt.append(f"[{i + len(redo)}:a]aresample=48000,adelay={int(at * 1000)}:all=1[a{i}]")
    filt.append("".join(f"[a{i}]" for i in range(1, len(audio) + 1))
                + f"amix=inputs={len(audio)}:normalize=0,apad,atrim=end={t_out:.3f}[aout]")
    out = RK / "mentah.mp4"
    argv = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filt), "-map", "[vout]",
            "-map", "[aout]", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-t", f"{t_out:.3f}", str(out)]
    subprocess.run(argv, check=True)  # noqa: S603,S607 (fixed program)
    print(f"{out.relative_to(VD.parent)}: {t_out:.1f} s, {n} cuts, {len(audio)} lines, jumps: {labels}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
