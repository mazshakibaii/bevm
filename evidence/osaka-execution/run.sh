#!/usr/bin/env bash
# Score the frozen Osaka corpus with Blood. Usage: run.sh OUTDIR [corpus_score.py filters]. Exits 1 while any case does not pass.
set -euo pipefail
cd "$(dirname "$0")/../.."
S=${S:-$HOME/sprint} out=$1; shift
: "${TX:?eth_tx_cli.cli.main binary}" "${BEVM_TX:?bevm_tx.cli.main binary}" "${TRIE:?eth_trie_cli.cli.main binary}"
mkdir -p "$out"
exec python3 -B adapters/state/corpus_score.py "$S/corpus29" \
  --engine "$S/txenv/bin/python -B adapters/state/blood.py --timeout 60 --decoder $TX --engine $BEVM_TX" \
  --roots "$S/stateenv/bin/python -B adapters/state/roots.py" --check-roots "$TRIE" \
  --jobs 4 --timeout 130 --isolate 300 --out "$out/full.jsonl" --summary "$out/full.json" "$@"
