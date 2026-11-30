#!/usr/bin/env bash
# End-to-end run of the real stack in no-LLM mode: scripts/e2e.sh <scenario...>
#   scenarios: cpu crash cpu-cron disk disk-cache leak stop   (default: cpu crash stop)
# Works from a clean clone or `git archive` with no .env: it writes its own env file from .env.example, forces
# NIGHTSHIFT_LLM=offline, and always takes the stack down (down -v) on exit. Honours COMPOSE_PROJECT_NAME.
# Needs Docker with Compose v2 and python3 on the host.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-nightshift}"
export NIGHTSHIFT_ENV_FILE="$ROOT/.env.e2e-$COMPOSE_PROJECT_NAME"
NS="$ROOT/nightshift"
CHECK=(python3 -I "$ROOT/scripts/e2e_check.py")
RESULT_TIMEOUT="${E2E_RESULT_TIMEOUT:-180}"
CLEAR_TIMEOUT="${E2E_CLEAR_TIMEOUT:-90}"

[[ $# -gt 0 ]] || set -- cpu crash stop
started=$SECONDS
log() { printf '[e2e %3ds] %s\n' "$((SECONDS - started))" "$*"; }

cleanup() {
  local rc=$?
  "$NS" down >/dev/null 2>&1 || true
  rm -f "$NIGHTSHIFT_ENV_FILE"
  log "done rc=$rc"
  exit "$rc"
}
trap cleanup EXIT

env_get() { sed -n "s/^$1=//p" "$NIGHTSHIFT_ENV_FILE" | tail -n 1; }

rm -f "$NIGHTSHIFT_ENV_FILE"
"$NS" init-env >/dev/null
# no key, offline forced: nothing here can call an LLM or spend money
# (no `sed -i`: GNU and BSD sed disagree on its argument)
grep -v -e '^ANTHROPIC_API_KEY=' -e '^OPENAI_API_KEY=' -e '^NIGHTSHIFT_LLM=' "$NIGHTSHIFT_ENV_FILE" > "$NIGHTSHIFT_ENV_FILE.tmp" || true
printf 'NIGHTSHIFT_LLM=offline\n' >> "$NIGHTSHIFT_ENV_FILE.tmp"
chmod 600 "$NIGHTSHIFT_ENV_FILE.tmp"
mv "$NIGHTSHIFT_ENV_FILE.tmp" "$NIGHTSHIFT_ENV_FILE"

log "project $COMPOSE_PROJECT_NAME: building and starting"
"$NS" up | sed 's/^/  /'
AGENT="http://127.0.0.1:$(env_get NIGHTSHIFT_PORT)"
MAILPIT="http://127.0.0.1:$(env_get MAILPIT_PORT)"
"${CHECK[@]}" stopped "$AGENT" false >/dev/null

alerts_clear() {  # wait until the watchdog reports no active alert
  local deadline=$((SECONDS + CLEAR_TIMEOUT))
  while (( SECONDS < deadline )); do
    if "$NS" world 2>/dev/null | python3 -I -c 'import json,sys; sys.exit(1 if json.load(sys.stdin).get("active_alerts") else 0)'; then
      return 0
    fi
    sleep 3
  done
  log "alerts did not clear within ${CLEAR_TIMEOUT}s"; return 1
}

scenario_stop() {
  "$NS" stop | sed 's/^/  /'
  "${CHECK[@]}" stopped "$AGENT" true
  "$NS" resume | sed 's/^/  /'
  "${CHECK[@]}" stopped "$AGENT" false
}

for scenario in "$@"; do
  if [[ $scenario == stop ]]; then
    log "scenario stop: kill switch and resume"
    scenario_stop
    continue
  fi
  kind="$("${CHECK[@]}" kind "$scenario")"
  before="$("${CHECK[@]}" count "$AGENT")"
  log "scenario $scenario: chaos on, waiting for the $kind incident"
  "$NS" chaos "$scenario" | sed 's/^/  /'
  "${CHECK[@]}" result "$AGENT" "$scenario" --after "$before" --timeout "$RESULT_TIMEOUT"
  "${CHECK[@]}" mail "$MAILPIT" "$kind"
  "$NS" chaos reset | sed 's/^/  /'
  alerts_clear
done
log "all scenarios passed: $*"
