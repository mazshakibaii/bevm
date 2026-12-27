#!/usr/bin/env bash
# What a pull request has to run, for the workflow. Usage: plan.sh BASE BEFORE HEAD. BASE is main, HEAD the merge of the branch into
# it, and BEFORE the branch as it was before its last push, or nothing. Needs GITHUB_REPOSITORY and GH_TOKEN for gh. It prints:
#   native=true|false   the native jobs. scope.sh says what they leave out
#   reuse=COMMIT        a commit that passed, whose replay stands for an equal engine, or nothing. See evidence/sprint/replay.sh
#   quick=[...]         the scripts of the quick checks
# BEFORE counts only if it had all of BASE and both passed the gate: a gate also passes when main made the native jobs needless, so
# alone it proves nothing. In doubt, everything runs.
set -uo pipefail
here=$(dirname "$(realpath "$0")")
. "$here/passed.sh"
base=$(git rev-parse -q --verify "${1:-}^{commit}") head=${3:-} before=${2:-} proven=''
if [[ -n $base ]] && passed "$base" 2> /dev/null; then
  proven=$base
  if [[ $before =~ ^[0-9a-f]{40}$ ]] && git merge-base --is-ancestor "$base" "$before" 2> /dev/null && passed "$before" 2> /dev/null; then
    proven=$before
  fi
fi
native=$(bash "$here/scope.sh" "$base" "$head")
[[ $native == native=false || -z $proven ]] || native=$(bash "$here/scope.sh" "$proven" "$head")
quick='["tools/ci/verify.sh", "tools/blood/check.sh", "tools/ci/embed.sh"]'
if [[ -n $proven ]] && changed=$(git diff --name-only --no-renames "$proven" "$head" -- 2> /dev/null) && [[ -n $changed ]] &&
  ! grep -qvE '(^|/)[^/]+\.md$|^apps/docs/' <<< "$changed"; then quick='["tools/ci/verify.sh"]'; fi
echo "$native"
echo "reuse=$proven"
echo "quick=$quick"
