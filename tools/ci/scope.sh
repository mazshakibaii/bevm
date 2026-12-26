#!/usr/bin/env bash
# Print native=false only if everything that changed between two commits is text or the version of the bevm package, else
# native=true. Text is a Markdown file or a page of the site. Usage: scope.sh BASE HEAD. Without two known commits, or with
# no change at all, the answer is native=true. A push to main doesn't ask, so a release is always verified before it's published.
set -uo pipefail
base=${1:-} head=${2:-} package=core/bevm/package.blood
# The package file with its one version number taken out. Fails unless there is exactly one.
rest() {
  local text version='^    version: "[0-9]+\.[0-9]+\.[0-9]+"$'
  text=$(git show "$1:$package" 2>/dev/null) && [[ $(grep -cE "$version" <<< "$text") == 1 ]] && sed -E "s/$version/VERSION/" <<< "$text"
}
changed=$(git diff --name-only --no-renames "$base" "$head" -- 2>/dev/null) || changed=''
code=$(grep -vE '(^|/)[^/]+\.md$|^apps/docs/content/.+\.mdx$' <<< "$changed")
if [[ $code == "$package" ]] && before=$(rest "$base") && after=$(rest "$head") && [[ $before == "$after" ]]; then code=''; fi
if [[ -n $base && -n $head && -n $changed && -z $code ]]; then
  echo native=false
else
  echo native=true
fi
