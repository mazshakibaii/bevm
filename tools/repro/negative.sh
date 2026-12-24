#!/usr/bin/env bash
# Replay the S02 falsification controls. Usage: negative.sh NEW_DIR
# Statuses are synthetic. No Ethereum engine runs. Inputs stay in NEW_DIR.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $# == 1 ]] || { echo 'Usage: negative.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1"
out=$(realpath "$1")
[[ -z "$(ls -A "$out")" ]] || { echo "Use a new or empty directory: $out" >&2; exit 2; }
manifest=evidence/S02/osaka-transaction.jsonl
fixtures=evidence/S02/fixtures
bad=0
check() { # expected exit, label, command
  local want=$1 label=$2 got=0
  shift 2
  echo "## $label"
  echo "\$ ${*//$out/NEW_DIR}"
  "$@" 2>&1 | sed "s#$out#NEW_DIR#g" || got=${PIPESTATUS[0]}
  echo "exit $got, expected $want"
  [[ $got == "$want" ]] || bad=1
}
gate=(python3 -B tools/repro/gate.py score)
kit=(python3 -B parity/tools/parity.py score)

jq -c '{key, status: "pass"}' "$manifest" > "$out/complete.jsonl"
sed 1d "$out/complete.jsonl" > "$out/missing.jsonl"
{ cat "$out/complete.jsonl"; head -n 1 "$out/complete.jsonl"; } > "$out/duplicate.jsonl"
sed '1s/"pass"/"unsupported"/' "$out/complete.jsonl" > "$out/unsupported.jsonl"
head -n 1 "$manifest" > "$out/short-manifest.jsonl"
head -n 1 "$out/complete.jsonl" > "$out/short.jsonl"
cp -r "$fixtures" "$out/changed-fixtures"
path=$(jq -r .json_path "$out/short-manifest.jsonl")
id=$(jq -r .id "$out/short-manifest.jsonl")
jq --arg id "$id" '.[$id].result.Osaka.exception = "TransactionException.NONCE_OVERFLOW"' \
  "$fixtures/$path" > "$out/changed-fixtures/$path"

check 0 'Control, complete synthetic statuses' "${gate[@]}" "$manifest" "$fixtures" "$out/complete.jsonl"
check 1 'Missing result' "${gate[@]}" "$manifest" "$fixtures" "$out/missing.jsonl"
check 2 'Duplicate result' "${gate[@]}" "$manifest" "$fixtures" "$out/duplicate.jsonl"
check 1 'Unsupported case' "${gate[@]}" "$manifest" "$fixtures" "$out/unsupported.jsonl"
check 2 'Changed expected output' "${gate[@]}" "$manifest" "$out/changed-fixtures" "$out/complete.jsonl"
check 2 'Shortened selection' "${gate[@]}" "$out/short-manifest.jsonl" "$fixtures" "$out/short.jsonl"
check 0 'Known gap, the kit alone accepts the shortened selection' "${kit[@]}" "$out/short-manifest.jsonl" "$out/short.jsonl"
echo '## Input digests'
(cd "$out" && sha256sum -- *.jsonl "changed-fixtures/$path")
exit "$bad"
