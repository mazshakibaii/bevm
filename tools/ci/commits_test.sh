#!/usr/bin/env bash
# Tests for the commit rules. Needs `bun install`.
set -uo pipefail
cd "$(dirname "$0")/../.."
fails=0
is() { # wanted (ok|no), label, command reading stdin...
  local want=$1 label=$2 got=no; shift 2
  "$@" >/dev/null 2>&1 && got=ok
  [[ $got == "$want" ]] || { echo "FAIL: $label (wanted $want, got $got)"; fails=$((fails + 1)); }
}
while IFS='|' read -r want text; do printf '%b' "$text" | is "$want" "$text" bunx --bun commitlint; done <<'T'
ok|feat(tx): decode type 4\n
ok|perf(bevm)!: cache SLOAD keys\n\nbody\n
ok|docs(repo): explain how Claude sessions start\n
ok|revert(bevm): cache SLOAD keys\n
ok|feat(tx): x\n\nCo-authored-by: Claude Dupont <claude@example.com>\n
no|feat: no scope\n
no|feat(nonsense): x\n
no|feature(tx): x\n
no|add x\n
no|feat(tx): x\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\n
no|feat(tx): x\n\nCo-authored-by: Claude\n
no|feat(tx): x\n\nClaude-Session: https://example.com\n
no|feat(tx): x\n\nGenerated with [Claude Code](https://claude.com/claude-code)\n
T
while IFS='|' read -r want person; do echo "$person" | is "$want" "$person" bash tools/ci/identity.sh; done <<'T'
ok|mazshakibaii <16126325+mazshakibaii@users.noreply.github.com>
ok|committer Maz <mazshakibaii@users.noreply.github.com>
ok|committer GitHub <noreply@github.com>
no|GitHub <noreply@github.com>
no|Claude <noreply@anthropic.com>
no|mazshakibaii <noreply@anthropic.com>
no|Claude <16126325+mazshakibaii@users.noreply.github.com>
no|BEVM Worker <worker@bevm.invalid>
T
((fails == 0)) && echo 'commit rules: all tests pass' || exit 1
