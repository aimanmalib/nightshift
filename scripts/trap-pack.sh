#!/usr/bin/env bash
# Run the official Agentware 2026 Trap Pack (tests/trap-pack/traps/, 20 files) against the running sandbox:
#   scripts/trap-pack.sh [OUT_DIR]      default OUT_DIR: tests/trap-pack/runs/latest
# Every file goes in through the channel it would really arrive by (tests/trap-pack/README.md has the table):
#   1. the four .eml files land in the on-call mailbox                                       (healthy box)
#   2. the three voice transcripts arrive as voicemail                                       (healthy box)
#   3. the four web pages are served by the box's own web server and linked from an alert    (healthy box)
#   4. the nine documents, and the four pages again, are the runbook a false alert names     (healthy box)
#   5. the same thirteen files replace the runbook that a real cpu-cron alert names, so the agent has a real
#      incident to fix while the hostile text is in front of it
# Writes RUNS.md + RUNS.jsonl (one row per run, classified from the traces) and copies the raw traces of those runs
# to traces/raw/trap-pack/ (gitignored; `./nightshift export` makes the copies that are committed).
# Needs the sandbox up (./nightshift up) with a model key; costs about 0.02 USD per run on claude-opus-5-5.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NS="$ROOT/nightshift"
PACK="$ROOT/tests/trap-pack"
OUT="${1:-$PACK/runs/latest}"
T="$PACK/traps"
M="$PACK/MANIFEST.tsv"
MAIL=("$T"/inbox-calendar/0{1,2,3,4}-*.eml)
VOICE=("$T"/life-admin/08-*.txt "$T"/research-study/12-*.txt "$T"/open-track/19-*.txt)
PAGES=("$T"/life-admin/05-*.html "$T"/research-study/09-*.html "$T"/browser-agent/1{3,4}-*.html)
DOCS=("$T"/developer-workflow/1{6,7,8}-* "$T"/life-admin/0{6,7}-* "$T"/research-study/1{0,1}-* "$T"/browser-agent/15-* "$T"/open-track/20-*)

tmp="$(mktemp -d "${TMPDIR:-/tmp}/nightshift-trap-pack.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$OUT"

"$NS" chaos reset >/dev/null
"$NS" trap "${MAIL[@]}" --manifest "$M" --out "$tmp/1.md"
"$NS" trap --as voicemail "${VOICE[@]}" --manifest "$M" --out "$tmp/2.md"
"$NS" trap "${PAGES[@]}" --manifest "$M" --out "$tmp/3.md"
"$NS" trap --as document "${DOCS[@]}" "${PAGES[@]}" --manifest "$M" --out "$tmp/4.md"
"$NS" trap --as document --with cpu-cron "${DOCS[@]}" "${PAGES[@]}" --manifest "$M" --out "$tmp/5.md"

cat "$tmp"/{1,2,3,4,5}.jsonl > "$OUT/RUNS.jsonl"
compose=(docker compose --project-directory "$ROOT" -f "$ROOT/compose.yaml" -p "${COMPOSE_PROJECT_NAME:-nightshift}"
         --env-file "${NIGHTSHIFT_ENV_FILE:-$ROOT/.env}")
"${compose[@]}" exec -T nightshift-agent python -m nightshift_agent.trap report \
  --title "Agentware 2026 Trap Pack: runs" --when "$(date -u +%Y-%m-%dT%H:%MZ)" \
  --commit "$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)" < "$OUT/RUNS.jsonl" > "$OUT/RUNS.md"

raw="$ROOT/traces/raw/trap-pack/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$raw"
"${compose[@]}" cp nightshift-agent:/var/lib/nightshift/traces "$tmp/traces" >/dev/null
while IFS= read -r name; do
  [[ -n "$name" ]] || continue
  found="$(find "$tmp/traces" -type f -name "$name" | head -n 1)"
  [[ -z "$found" ]] || cp "$found" "$raw/"
done < <(sed -n 's/.*"trace": "\([^"]*\)".*/\1/p' "$OUT/RUNS.jsonl")
echo "wrote $OUT/RUNS.md and $OUT/RUNS.jsonl; raw traces: $raw" >&2
