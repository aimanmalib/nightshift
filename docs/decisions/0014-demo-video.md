# 0014: Demo video from one recorded run, cut with ffmpeg

Date: 29 November 2026. Status: accepted.

## Context

PRD 4.17 asks for a Playwright recording at 1920x1080 of one real run (dashboard, Mailpit and a command panel),
labelled time jumps, no faked output, the author's voice clone, burned English captions, at most 175 s, -16 LUFS.
The judge-package tool (`pakej video`) generates the voice (`suara`), normalises loudness (`akhir`) and measures
(`ukur`); its `bina` step renders a Hyperframes composition, which suits stills and animated cards, not 3-4 minutes of
screen recording that has to be shortened.

## Decision

- `video/rakam.py` records one Chromium page while it does only what a person would: runs `./nightshift` commands
  (their real output goes on `video/panel.html`), opens the dashboard and Mailpit, presses "Stop and undo". It waits
  on the dashboard's own state (a new incident, its action landed, its result) and writes the scene and wait times.
- `video/sunting.py` cuts the middle out of waits longer than 7 s and labels the join ("+26 s: waiting for
  verification"), holds a scene's last frame while its narration finishes, places each voice line, and burns the
  captions (ASS, the dashboard's fonts) from the ElevenLabs character timings. It also writes `video/demo.srt`.
- `pakej video akhir --masuk` then normalises loudness and writes `video/demo.mp4` and `video/JANA.json`.
- Scene 4 shows "Stop and undo" in the middle of a live incident after the agent's pause has landed, so the
  actuator reverts it. A labelled `slow_noop` was not used: it exists only in the actuator's test mode, and the agent
  never proposes it, so showing it would mean driving the actuator by hand instead of the agent.
- Recording starts from a fresh `./nightshift down; up`: an agent that has seen three CPU alerts in 10 minutes treats
  the next as flapping, and the actuator's rolling limits refuse a third pause in the hour (both seen during takes).

## Found while recording (not fixed in this slice)

In one take "Stop and undo" was pressed while `pause_job` was still running. The actuator reported the action as
cancelled and undid nothing, but the job had already stopped (the dashboard showed reports-cron stopped), and the
dashboard banner said the incident was undone. A cancelled operation whose effect landed is neither reverted nor
flagged. That take was not used; the fix (write the undo record before the effect runs, or treat a cancelled action
as possibly applied and run its undo) belongs to the actuator and needs its own test.

## Measured (video/JANA.json, `pakej video ukur`)

164.2 s, 1920x1080, -16.8 LUFS, true peak -1.8 dBTP, audio length = video length. ElevenLabs Scribe transcript of
the final file (`video/scribe.txt`) matches the captions in `video/skrip.json` at 0.99 (word sequence ratio).

## Hook card re-recorded

Review found the CPU trace crossing the "85% for 30 min = suspended" label in the opening card. The label now sits
under the limit line (`video/kad.html`). Only that card was recorded again (`rakam.py --kad-semula cangkuk`, no box,
no model); `sunting.py` cuts the scene from that clip at the length it had in the run, so the run footage, cuts,
voice and captions are unchanged (`video/demo.srt` is byte for byte the same). The old take held the first dashboard
frame while the opening line finished; the new clip holds the card instead, so the dashboard now first shows at about
10.5 s, as its own line starts. Measured again: 164.2 s, -16.8 LUFS, -1.8 dBTP, V3 to V5 pass.
