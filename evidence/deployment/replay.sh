#!/usr/bin/env bash
# Targeted #34 replay. After `. ~/sprint/env` at the checkout root: bash evidence/deployment/replay.sh NEW_DIR
set -euo pipefail
cd "$(dirname "$0")/../.."
S=${S:-$HOME/sprint}; out=$(realpath -m "$1"); mkdir "$out"; b=$out/bin; mkdir "$b"
for x in bevm_tx:bevm-tx eth_tx_cli:tx eth_trie_cli:eth-trie; do blood build ${x%:*}.cli.main --release -o "$b/${x#*:}"; done
export TX_DECODE=$b/tx BEVM_TX=$b/bevm-tx ETH_TRIE=$b/eth-trie STATE_REFERENCE=$S/state-target/release/state-reference \
  OSAKA_CASES=$S/osaka ROOT_PYTHON=$S/stateenv/bin/python TX_PYTHON=$S/txenv/bin/python
python3 -B -m unittest tests.test_deployment tests.test_execution_gate
score() { python3 -B adapters/state/corpus_score.py "$S/corpus29" --key 9f4514e8febc7abc42850a456285f6f46063e6697c5c5129b65800579fd526c2 \
  --engine "$1 $TX_PYTHON -B adapters/state/blood.py --decoder $TX_DECODE --engine $BEVM_TX" \
  --roots "$ROOT_PYTHON -B adapters/state/roots.py" --check-roots "$ETH_TRIE" --jobs 1 --out "$out/$2.jsonl" --summary "$out/$2.json"; }
# expect NAME EXIT STATUS CLASS: score's exit code and its only row must be exactly these. A crash is not a detection.
expect() { python3 -B - "$out/$1.jsonl" "$code" "$2" "$3" "$4" <<'PY'
import json, sys
path, code, want_code, status, kind = sys.argv[1:]
try:
    rows = [json.loads(line) for line in open(path)]
    got = (code, [(r["caseId"], r["status"], r.get("class")) for r in rows])
except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
    sys.exit(f"{path}: exit {code}, unreadable results: {error!r}")
want = (want_code, [("032a04587b0b16cf", status, kind or None)])
if got != want:
    sys.exit(f"{path}: expected {want}, got {got}")
PY
}
code=0; score "" deployment || code=$?
expect deployment 0 pass ""
for k in gas:gas-used post:state-root logs:logs; do
  code=0; score "python3 -B adapters/state/corpus_fault.py ${k%:*} 032a04587b0b16cf" "${k%:*}" || code=$?
  expect "${k%:*}" 1 fail "${k#*:}"
done
echo "replay ok"
