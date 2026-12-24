#!/usr/bin/env bash
# Tests for the commit rules. Needs `bun install`.
set -uo pipefail
cd "$(dirname "$0")/../.."
fails=0
is() { # wanted (ok|no), label, command reading stdin... Never in a pipe, where the count would be lost.
  local want=$1 label=$2 got=no; shift 2
  "$@" >/dev/null 2>&1 && got=ok
  [[ $got == "$want" ]] || { echo "FAIL: $label (wanted $want, got $got)"; fails=$((fails + 1)); }
}
while IFS='|' read -r want text; do is "$want" "$text" bunx --bun commitlint < <(printf '%b' "$text"); done <<'T'
ok|feat(tx): decode type 4\n
ok|perf(bevm)!: cache SLOAD keys\n\nbody\n
ok|docs(repo): explain how Claude sessions start\n
ok|revert(bevm): cache SLOAD keys\n
ok|feat(tx): x\n\nCo-authored-by: Claude Dupont <claude@example.com>\n
ok|feat(tx): x\n\nWritten by Claude Dupont\n
no|feat: no scope\n
no|feat(nonsense): x\n
no|feature(tx): x\n
no|add x\n
no|feat(tx): x\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\n
no|feat(tx): x\n\nCo-authored-by: Claude\n
no|feat(tx): x\n\nCo-authored-by: Claude[bot] <209825114+claude[bot]@users.noreply.github.com>\n
no|feat(tx): x\n\nCo-authored-by: claude-opus-5 <x@example.com>\n
no|feat(tx): x\n\nCo-authored-by: Claude (Opus) <x@example.com>\n
no|feat(tx): x\n\nCo-authored-by: Claude AI <claude@users.noreply.github.com>\n
no|feat(tx): x\n\nCo-authored-by: Helper <noreply@anthropic.com>\n
no|feat(tx): x\n\nCo-Authored-By : Claude <a@example.com>\n
no|feat(tx): x\n\n  Co-Authored-By: Claude <a@example.com>\n
no|feat(tx): x\n\nCo-Authored-By: "Claude" <a@example.com>\n
no|feat(tx): x\n\nCo-Authored-By: Anthropic Claude <a@example.com>\n
no|feat(tx): x\n\nMade with Claude Code\n
no|feat(tx): x\n\nWritten by Claude\n
no|feat(tx): x\n\nClaude-Session: https://example.com\n
no|feat(tx): x\n\nGenerated with [Claude Code](https://claude.com/claude-code)\n
T
while IFS='|' read -r want person; do is "$want" "$person" bash tools/ci/identity.sh <<<"$person"; done <<'T'
ok|mazshakibaii <16126325+mazshakibaii@users.noreply.github.com>
ok|committer Maz <mazshakibaii@users.noreply.github.com>
ok|mazshakibaii <16126325+mazshakibaii@users.noreply.github.com> 1798137588 +0000
ok|committer GitHub <noreply@github.com>
no|GitHub <noreply@github.com>
no|Claude <noreply@anthropic.com>
no|mazshakibaii <noreply@anthropic.com>
no|Claude <16126325+mazshakibaii@users.noreply.github.com>
no|BEVM Worker <worker@bevm.invalid>
no|mazshakibaii <mazshakibaii@example.com>
no|mazshakibaii <1+mazshakibaii@users.noreply.github.com>
T
is no 'no person at all' bash tools/ci/identity.sh </dev/null
# The owner's other address is only in the history, not in a file.
is ok 'an address the owner already used on main' bash tools/ci/identity.sh < <(git log -1 --merges --author='^Maz <' --format='%an <%ae>' origin/main)
((fails == 0)) && echo 'commit rules: all tests pass' || exit 1
