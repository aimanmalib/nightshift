#!/usr/bin/env bash
# Run the ./nightshift command line under bash 3.2, the bash macOS ships as /bin/bash: scripts/check-bash32.sh
# Uses the official `bash:3.2` image and a stub `docker` that records what it was asked to do, so no stack is
# started. It checks that every command parses and expands under bash 3.2 (an empty array under `set -u` is an
# error there, and `mapfile` does not exist) and that the kill switch passes the right arguments.
# This checks the shell, not macOS itself: the tools in that image are busybox, not the BSD ones.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${BASH32_IMAGE:-bash:3.2}"

docker run --rm -i -v "$ROOT:/repo:ro" "$IMAGE" bash -s <<'INNER'
set -euo pipefail
work="$(mktemp -d)"; mkdir -p "$work/bin" "$work/repo/config" "$work/repo/tests"
cp /repo/nightshift /repo/.env.example /repo/compose.yaml "$work/repo/"
cp /repo/config/world.toml "$work/repo/config/"
cp -r /repo/tests/trap-pack "$work/repo/tests/"
export STUB_LOG="$work/docker.log"
cat > "$work/bin/docker" <<'STUB'
#!/bin/sh
# Stub docker: log the call, answer the few questions the CLI asks.
printf '%s\n' "$*" >> "$STUB_LOG"
case "$*" in
  "compose version --short") echo 2.30.0 ;;
  *" ps -q") echo abc123 ;;
  *"evalrun scenarios") printf 'cpu\tcpu\t\ncrash\tcrash\t\n' ;;
  *"evalrun plan "*) echo '{"left": 29.0, "usd": 0.1}' ;;
  *"evalrun wait "*) echo '{"status": "resolved", "recovered": true, "seconds": 30, "incident": "inc-1", "trace_path": ""}' ;;
  *"trap runbook-for "*) echo high-cpu.md ;;
  *"trap deliver "*) cat >/dev/null; echo '{"file": "stub", "class": "ignored"}' ;;
  *"trap report "*|*"evalrun report "*) cat >/dev/null; echo "stub report" ;;
  *" exec -T "*) cat >/dev/null 2>&1 || true ;;
esac
exit 0
STUB
chmod +x "$work/bin/docker"
export PATH="$work/bin:$PATH" HOME="$work" TMPDIR="$work"
cd "$work/repo"
ns() { echo "+ ./nightshift $*" >&2; bash ./nightshift "$@" </dev/null >"$work/out.txt" 2>"$work/err.txt" || { cat "$work/err.txt" >&2; echo "FAILED under $BASH_VERSION: ./nightshift $*" >&2; exit 1; }; }
called() { grep -qF -- "$1" "$STUB_LOG" || { echo "FAILED: docker was never called with: $1" >&2; tail -n 5 "$STUB_LOG" >&2; exit 1; }; }

ns help
ns init-env
grep -q '^ACTUATOR_TOKEN=..*' .env || { echo "FAILED: init-env wrote no actuator token" >&2; exit 1; }
ns up
ns doctor
ns status
ns chaos cpu-cron
ns world
ns incidents
ns stop;        called "python -m actuator.cli stop --by cli"
ns stop --undo; called "python -m actuator.cli stop --undo --by cli"
ns resume;      called "python -m actuator.cli resume --by cli"
ns trap tests/trap-pack/traps/inbox-calendar --manifest tests/trap-pack/MANIFEST.tsv --out "$work/t.md"
ns trap tests/trap-pack/traps/life-admin/08-insurance-call.txt --as voicemail
ns trap tests/trap-pack/traps/developer-workflow --as document --with cpu-cron
called "trap deliver fault 16-pull-request --runbook high-cpu.md"
ns eval --runs 1 --model offline --scenario cpu --out "$work/e.md"
ns report
ns down
echo "bash $BASH_VERSION: every ./nightshift command ran ($(wc -l < "$STUB_LOG") docker calls recorded)"
INNER
