#!/usr/bin/env bash
# Print tag=vX.Y.Z if the version in core/bevm/package.blood has no tag at REMOTE yet, else tag=. Run it from the root.
# Usage: untagged.sh REMOTE. If the version or the remote cannot be read, it prints nothing and fails.
set -euo pipefail
[[ $# == 1 ]] || { echo 'usage: untagged.sh REMOTE' >&2; exit 2; }
tag=v$(sed -n 's/^ *version: "\(.*\)"$/\1/p' core/bevm/package.blood)
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "Not a release version: $tag" >&2; exit 1; }
found=$(git ls-remote --refs "$1" "refs/tags/$tag")
[[ -z $found ]] && echo "tag=$tag" || echo 'tag='
