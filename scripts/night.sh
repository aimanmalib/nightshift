#!/usr/bin/env bash
# A compressed unattended night: break the box several times in a row, with no reset, no restart of the agent and nobody
# watching, then build the morning report. scripts/night.sh [OUT_DIR] [FAULT...]
#   default faults: crash disk-cache cpu-cron leak disk cpu      default OUT_DIR: night-<UTC date>
# Each fault starts only after the previous incident has closed and the watchdog shows no active alert. The box is
# never reset between faults, so every fix the agent made stays in place, as it would on a real night. Writes
# OUT_DIR/NIGHT.md (one row per fault, from the agent's own incident results), OUT_DIR/MORNING.md (the morning report
# the agent mails to the operator) and copies the raw traces of the night to traces/raw/night/ (gitignored).
# Needs the sandbox up (./nightshift up). With a model key it costs about 0.03 USD per fault on claude-opus-5-5.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NS="$ROOT/nightshift"
OUT="${1:-$ROOT/night-$(date -u +%Y%m%d)}"
shift || true
[[ $# -gt 0 ]] || set -- crash disk-cache cpu-cron leak disk cpu
WAIT_RESULT="${NIGHT_RESULT_TIMEOUT:-600}"
WAIT_CLEAR="${NIGHT_CLEAR_TIMEOUT:-300}"
mkdir -p "$OUT"
started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
log() { printf '[night %s] %s\n' "$(date -u +%H:%M:%S)" "$*" >&2; }

count() { "$NS" incidents | python3 -I -c 'import json,sys; print(len(json.load(sys.stdin).get("results") or []))'; }
clear() {  # wait until the watchdog reports no active alert
  local deadline=$((SECONDS + WAIT_CLEAR))
  while (( SECONDS < deadline )); do
    "$NS" world 2>/dev/null | python3 -I -c 'import json,sys; sys.exit(1 if json.load(sys.stdin).get("active_alerts") else 0)' && return 0
    sleep 5
  done
  log "alerts still active after ${WAIT_CLEAR}s; going on"
}

kind_of() { python3 -I -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["trap"]["with_kind"][sys.argv[2]])' "$ROOT/config/agent.toml" "$1"; }
night_from="$("$NS" incidents | python3 -I -c 'import json,sys; print(len(json.load(sys.stdin).get("results") or []))')"
rows="$OUT/rows.jsonl"; : > "$rows"; faults="$OUT/faults.tsv"; : > "$faults"
for fault in "$@"; do
  clear
  before="$(count)"
  kind="$(kind_of "$fault")"
  log "fault $fault (expects a $kind alert)"
  t0=$SECONDS
  printf '%s\t%s\t%s\n' "$fault" "$kind" "$(date -u +%H:%M:%S)" >> "$faults"
  "$NS" chaos "$fault" >/dev/null
  deadline=$((SECONDS + WAIT_RESULT)); got=""
  while (( SECONDS < deadline )); do
    got="$("$NS" incidents | python3 -I -c '
import json, sys
rows = (json.load(sys.stdin).get("results") or [])[int(sys.argv[1]):]
done = [r for r in rows if r.get("status") not in (None, "", "open") and r.get("kind") == sys.argv[2]]
print(json.dumps(done[0]) if done else "")' "$before" "$kind")"
    [[ -n "$got" ]] && break
    sleep 5
  done
  if [[ -z "$got" ]]; then got="{\"fault\": \"$fault\", \"status\": \"no result within ${WAIT_RESULT}s\"}"; fi
  printf '%s\n' "$got" | python3 -I -c 'import json,sys; r=json.loads(sys.stdin.read()); r["fault"]=sys.argv[1]; r["wall_s"]=int(sys.argv[2]); print(json.dumps(r))' "$fault" "$((SECONDS - t0))" >> "$rows"
  log "  -> $(tail -n 1 "$rows" | python3 -I -c 'import json,sys; r=json.loads(sys.stdin.read()); print(r.get("status"), "|", str(r.get("reason",""))[:90])')"
done
clear
for _ in $(seq 1 60); do   # the last incidents (a leak can come back) close before the report is built
  "$NS" incidents | python3 -I -c 'import json,sys; r=(json.load(sys.stdin).get("results") or [])[int(sys.argv[1]):]; sys.exit(0 if all(x.get("status") not in (None, "", "open") for x in r) else 1)' "$night_from" && break
  sleep 5
done
"$NS" incidents | python3 -I -c 'import json,sys; [print(json.dumps(x)) for x in (json.load(sys.stdin).get("results") or [])[int(sys.argv[1]):]]' "$night_from" > "$OUT/incidents.jsonl"
"$NS" report > "$OUT/MORNING.md" 2>"$OUT/report.err" || true
[[ -s "$OUT/report.err" ]] || rm -f "$OUT/report.err"
python3 -I - "$rows" "$started" "$(git -C "$ROOT" rev-parse --short HEAD)" "$OUT/incidents.jsonl" "$faults" > "$OUT/NIGHT.md" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
incs = [json.loads(l) for l in open(sys.argv[4]) if l.strip()]
faults = [l.rstrip("\n").split("\t") for l in open(sys.argv[5]) if l.strip()]
out = [f"# A compressed night, unattended", "",
       f"Started {sys.argv[2]} at commit `{sys.argv[3]}`. Faults one after another, no reset, no restart of the agent, "
       "nobody watching. Every row comes from the agent's own incident results; `./nightshift export` makes the trace copies that are committed.", "",
       "Faults started, in order: " + ", ".join(f"`{f}` at {t} UTC ({k})" for f, k, t in faults) + ".", "",
       "Every incident the agent opened that night, in order (a fault can come back, and each return is its own incident):", "",
       "| # | Incident | Kind | Outcome | Model | USD | What the agent did |",
       "|---|---|---|---|---|---|---|"]
for i, r in enumerate(incs, 1):
    out.append(f"| {i} | {r.get('incident_id', '-')} | {r.get('kind')} | {r.get('status')} | {r.get('model') or '-'} | "
               f"{float(r.get('usd') or 0):.4f} | {str(r.get('reason') or '').replace('|', '/')[:150]} |")
res = sum(1 for r in incs if r.get("status") == "resolved")
out += ["", f"Faults: {len(faults)}. Incidents: {len(incs)}. Resolved: {res}. "
        f"Escalated: {sum(1 for r in incs if r.get('status') == 'escalated')}. "
        f"Model cost: {sum(float(r.get('usd') or 0) for r in incs):.2f} USD.", "",
        "The morning report the agent built from its traces afterwards is in `MORNING.md`.", ""]
print("\n".join(out))
PY
raw="$ROOT/traces/raw/night/$(date -u +%Y%m%dT%H%M%SZ)"; mkdir -p "$raw"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/nightshift-night.XXXXXX")"
docker compose --project-directory "$ROOT" -f "$ROOT/compose.yaml" -p "${COMPOSE_PROJECT_NAME:-nightshift}" \
  --env-file "${NIGHTSHIFT_ENV_FILE:-$ROOT/.env}" cp nightshift-agent:/var/lib/nightshift/traces "$tmp/t" >/dev/null 2>&1 || true
for name in $(sed -n 's/.*"trace_path": "[^"]*\/\([^"/]*\.jsonl\)".*/\1/p' "$OUT/incidents.jsonl"); do
  f="$(find "$tmp/t" -type f -name "$name" | head -n 1)"; [[ -z "$f" ]] || cp "$f" "$raw/"
done
rm -rf "$tmp"
log "wrote $OUT/NIGHT.md and $OUT/MORNING.md; raw traces: $raw"
