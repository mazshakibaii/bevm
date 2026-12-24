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
checker=(python3 -B tools/repro/gate.py score)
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

check 0 'Control, complete synthetic statuses' "${checker[@]}" "$manifest" "$fixtures" "$out/complete.jsonl"
check 1 'Missing result' "${checker[@]}" "$manifest" "$fixtures" "$out/missing.jsonl"
check 2 'Duplicate result' "${checker[@]}" "$manifest" "$fixtures" "$out/duplicate.jsonl"
check 1 'Unsupported case' "${checker[@]}" "$manifest" "$fixtures" "$out/unsupported.jsonl"
check 2 'Changed expected output' "${checker[@]}" "$manifest" "$out/changed-fixtures" "$out/complete.jsonl"
check 2 'Shortened selection' "${checker[@]}" "$out/short-manifest.jsonl" "$fixtures" "$out/short.jsonl"
check 0 'Known gap, the kit alone accepts the shortened selection' "${kit[@]}" "$out/short-manifest.jsonl" "$out/short.jsonl"
cp -r parity "$out/kit"
smoke=(python3 -B "$out/kit/tools/parity.py" smoke -- python3 -B tools/repro/echo.py parity/data/smoke.jsonl)
check 0 'Control, untouched smoke expectations' "${smoke[@]}"
jq -c 'if .id == "exact-42" then .expected.output |= sub("2a$"; "2b") else . end' \
  parity/data/smoke.jsonl > "$out/kit/data/smoke.jsonl"
check 1 'Changed smoke expectation, exact-42 ends 2b in place of 2a' "${smoke[@]}"
echo '## Input digests'
(cd "$out" && sha256sum -- *.jsonl "changed-fixtures/$path" kit/data/smoke.jsonl)
exit "$bad"
