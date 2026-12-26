#!/usr/bin/env bash
# Print native=false only if everything that changed between two commits is Markdown, the site (docs.yml builds it), the
# example project (embed.sh runs it) or the version of the bevm package, else native=true. Usage: scope.sh BASE HEAD.
# Without two known commits, or with no change at all, the answer is native=true. merged.sh answers for a push to main.
set -uo pipefail
base=${1:-} head=${2:-} package=core/bevm/package.blood
# The package file with its one version number taken out. Fails unless there is exactly one.
rest() {
  local text version='^    version: "[0-9]+\.[0-9]+\.[0-9]+"$'
  text=$(git show "$1:$package" 2>/dev/null) && [[ $(grep -cE "$version" <<< "$text") == 1 ]] && sed -E "s/$version/VERSION/" <<< "$text"
}
changed=$(git diff --name-only --no-renames "$base" "$head" -- 2>/dev/null) || changed=''
code=$(grep -vE '(^|/)[^/]+\.md$|^apps/docs/|^examples/embed/' <<< "$changed")
if [[ $code == "$package" ]] && before=$(rest "$base") && after=$(rest "$head") && [[ $before == "$after" ]]; then code=''; fi
if [[ -n $base && -n $head && -n $changed && -z $code ]]; then
  echo native=false
else
  echo native=true
fi
