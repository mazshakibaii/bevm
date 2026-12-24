#!/usr/bin/env bash
# Transfer Git history over the Boat API with inbound access closed. Run on
# the orchestrator host. Workers never need a GitHub token or a push remote.
set -euo pipefail
mode=${1:?prepare or collect}
box=${2:?Boat sandbox ID}
issue=${3:?GitHub issue number}
base=${4:?full dispatch commit}
[[ $issue =~ ^[1-9][0-9]*$ && $base =~ ^[0-9a-f]{40}$ && $box =~ ^bx_[a-z0-9]+$ ]]
git cat-file -e "$base^{commit}"
jq -e --argjson n "$issue" 'any(.[]; .number == $n)' discovery/queue.json >/dev/null
branch="slice/$issue"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT

remote() {
  boat --json exec --timeout 150 "$box" "set -eu; cd /home/user; $1" |
    jq -er 'if .exitCode == 0 and (.stdoutTruncated | not) then .stdout else error(.stderr) end'
}

case "$mode" in
  prepare)
    [[ $(git rev-parse HEAD) == "$base" ]]
    git bundle create "$temp/source" HEAD
    remote 'test ! -e bevm; : > /tmp/dispatch.bundle'
    # Keep messages below both the local argv and remote output limits.
    while IFS= read -r part; do
      remote "echo $part | base64 -d >> /tmp/dispatch.bundle" >/dev/null
    done < <(base64 -w 32000 "$temp/source")
    remote "git clone /tmp/dispatch.bundle bevm
      cd bevm
      git checkout -b $branch $base
      git remote remove origin
      rm /tmp/dispatch.bundle
      bash tools/ci/verify.sh >&2
      mkdir -p ~/.codex/skills
      for folder in /home/user/bevm/.agents/skills/*; do
        target=~/.codex/skills/\${folder##*/}
        test ! -e \"\$target\" && test ! -L \"\$target\" || exit 1
        ln -s \"\$folder\" \"\$target\"
      done
      git config user.name 'BEVM Worker'
      git config user.email worker@bevm.invalid
      git rev-parse HEAD"
    ;;
  collect)
    count=$(remote "cd bevm
      test \"\$(git branch --show-current)\" = '$branch'
      test -z \"\$(git status --porcelain)\"
      git merge-base --is-ancestor $base HEAD
      git bundle create /tmp/result.bundle refs/heads/$branch ^$base
      stat -c %s /tmp/result.bundle")
    [[ $count =~ ^[0-9]+$ ]]
    for ((i=0; i<count; i+=24000)); do
      remote "dd if=/tmp/result.bundle bs=24000 skip=$((i/24000)) count=1 status=none | base64 -w0" |
        base64 -d >> "$temp/result"
    done
    git bundle verify "$temp/result"
    git fetch --no-tags "$temp/result" "refs/heads/$branch"
    git merge-base --is-ancestor "$base" FETCH_HEAD
    if git rev-parse --verify -q "refs/heads/$branch" >/dev/null; then
      git merge-base --is-ancestor "$branch" FETCH_HEAD
    fi
    git branch -f "$branch" FETCH_HEAD
    git merge-base --is-ancestor "$base" "$branch"
    git diff --stat "$base" "$branch"
    ;;
  *) exit 2 ;;
esac
