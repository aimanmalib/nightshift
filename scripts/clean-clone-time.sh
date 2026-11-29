#!/usr/bin/env bash
# Time the judge path from a fresh clone: clone -> cp .env.example .env -> build with no layer cache -> ./nightshift up
# -> dashboard answers HTTP 200. Prints one line "seconds=<n> commit=<sha>" and tears the stack down (down -v) on exit.
#
#   bash scripts/clean-clone-time.sh [REPO_URL] [REF]
#
# REPO_URL defaults to this checkout's origin remote; REF defaults to its HEAD commit. COMPOSE_PROJECT_NAME is honoured
# (default nightshift). Base images that Docker already holds are reused; every project layer is rebuilt (--no-cache).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
URL="${1:-$(git -C "$HERE" remote get-url origin)}"
REF="${2:-$(git -C "$HERE" rev-parse HEAD)}"
PROJECT="${COMPOSE_PROJECT_NAME:-nightshift}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/nightshift-clone.XXXXXX")"
DIR="$WORK/nightshift"

cleanup() {
  if [[ -f "$DIR/.env" ]]; then
    COMPOSE_PROJECT_NAME="$PROJECT" "$DIR/nightshift" down >/dev/null 2>&1 || true
  fi
  rm -rf "$WORK"
}
trap cleanup EXIT

start=$(date +%s)
git clone --quiet "$URL" "$DIR"
git -C "$DIR" checkout --quiet "$REF"
cp "$DIR/.env.example" "$DIR/.env"
docker compose --project-directory "$DIR" -f "$DIR/compose.yaml" -p "$PROJECT" --env-file "$DIR/.env" \
  build --no-cache --quiet
COMPOSE_PROJECT_NAME="$PROJECT" "$DIR/nightshift" up
port="$(sed -n 's/^NIGHTSHIFT_PORT=//p' "$DIR/.env" | tail -n 1)"
for _ in $(seq 1 60); do
  if curl -fsS -o /dev/null "http://127.0.0.1:$port/"; then
    echo "seconds=$(( $(date +%s) - start )) commit=$(git -C "$DIR" rev-parse --short HEAD)"
    exit 0
  fi
  sleep 2
done
echo "dashboard did not answer on port $port" >&2
exit 1
