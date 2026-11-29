#!/usr/bin/env bash
# Merge per-scenario eval rows into one table: scripts/eval-merge.sh OUT.md "TITLE" ROWS.jsonl...
# Rows are what `./nightshift eval --out X.md` writes next to X.md (X.jsonl). The table is computed by
# nightshift_agent.evalrun, the same code the eval itself uses; no number is typed by hand.
set -euo pipefail
out="${1:?usage: scripts/eval-merge.sh OUT.md TITLE ROWS.jsonl...}"; title="${2:?title}"; shift 2
[[ $# -ge 1 ]] || { echo "no rows given" >&2; exit 2; }
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
commits="$(grep -ho 'at commit `[0-9a-f]*`' "${@/%.jsonl/.md}" 2>/dev/null | grep -o '[0-9a-f]\{7,\}' | sort -u | paste -sd, -)"
cat "$@" | (cd "$root" && uv run --frozen python -m nightshift_agent.evalrun report --title "$title" \
  --when "$(date -u +%Y-%m-%dT%H:%MZ) (merged)" --commit "${commits:-unknown}") > "$out"
echo "wrote $out ($(cat "$@" | grep -c '') runs)" >&2
