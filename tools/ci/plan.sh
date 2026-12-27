#!/usr/bin/env bash
# What a pull request has to run, for the workflow. Usage: plan.sh BASE HEAD. BASE is main, and HEAD the merge of the branch into it.
# Needs GITHUB_REPOSITORY and GH_TOKEN for gh. It prints:
#   native=true|false   the native jobs. scope.sh says what they leave out
#   reuse=COMMIT        a commit that passed, whose replay stands for an equal engine, or nothing. See evidence/sprint/replay.sh
#   quick=[...]         the scripts of the quick checks
# The commit is the newest earlier one of the branch that has all of BASE and passed the gate, else BASE. BASE must have passed in
# both cases: a gate also passes when main made the native jobs needless, so alone it proves nothing. In doubt, everything runs.
set -uo pipefail
here=$(dirname "$(realpath "$0")")
. "$here/passed.sh"
base=$(git rev-parse -q --verify "${1:-}^{commit}") head=${2:-} proven=''
if [[ -n $base ]] && passed "$base" 2> /dev/null; then
  proven=$base
  for commit in $(git rev-list --ancestry-path --skip=1 --max-count=20 "$base..$head^2" 2> /dev/null); do
    if passed "$commit" 2> /dev/null; then proven=$commit; break; fi
  done
fi
native=$(bash "$here/scope.sh" "$base" "$head")
[[ $native == native=false || -z $proven ]] || native=$(bash "$here/scope.sh" "$proven" "$head")
quick='["tools/ci/verify.sh", "tools/blood/check.sh", "tools/ci/embed.sh"]'
if [[ -n $proven ]] && changed=$(git diff --name-only --no-renames "$proven" "$head" -- 2> /dev/null) && [[ -n $changed ]] &&
  ! grep -qvE '(^|/)[^/]+\.md$|^apps/docs/' <<< "$changed"; then quick='["tools/ci/verify.sh"]'; fi
echo "$native"
echo "reuse=$proven"
echo "quick=$quick"
