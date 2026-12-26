#!/usr/bin/env bash
# Score the frozen Osaka corpus with Blood and the native precompile backend, then compare with an earlier run.
# Usage: run.sh OUTDIR [corpus_score.py filters]. Exits 1 on a regression or a root mismatch. BASE= skips the comparison.
set -euo pipefail
cd "$(dirname "$0")/../.."
S=${S:-$HOME/sprint} out=$(realpath -m "$1"); shift
: "${TX:?eth_tx_cli.cli.main binary}" "${BEVM_TX:?bevm_tx.cli.main binary}" "${TRIE:?eth_trie_cli.cli.main binary}"
: "${NATIVE_PRECOMPILE:?adapters/precompile binary}"
base=${BASE-$S/merged30/full.jsonl}
mkdir -p "$out"
quote() { python3 -c 'import shlex, sys; print(shlex.join(sys.argv[1:]))' "$@"; }
bridge=$(quote python3 -B adapters/precompile/bridge.py --engine "$(quote "$BEVM_TX" --native)" \
  --backend "$(quote "$NATIVE_PRECOMPILE")" --timeout 55 --stats "$out/bridge.jsonl")
driver=$(quote "$S/txenv/bin/python" -B adapters/state/blood.py --timeout 60 --decoder "$(quote "$TX")" --engine "$bridge")
status=0
python3 -B adapters/state/corpus_score.py "$S/corpus29" --engine "$driver" \
  --roots "$S/stateenv/bin/python -B adapters/state/roots.py" --check-roots "$(quote "$TRIE")" \
  --jobs 4 --timeout 130 --isolate 300 --out "$out/full.jsonl" --summary "$out/full.json" "$@" || status=$?
# Status 1 only says that some case does not pass yet.
[ "$status" -le 1 ] || exit "$status"
[ -n "$base" ] || exit "$status"
python3 -B evidence/precompiles/score_diff.py "$base" "$out/full.jsonl"
