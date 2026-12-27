#!/usr/bin/env bash
# Build one unmodified checkout from empty Blood and Cargo output, run every frozen Osaka and Amsterdam case, and accept only a whole pass.
#   S=<prepared dir>; . "$S/env"; S=$S bash evidence/sprint/replay.sh NEW_DIR
#   S=<prepared dir> bash evidence/sprint/replay.sh --check DIR              check saved full.jsonl, full.json, bridge.jsonl only
#   S=<prepared dir> bash evidence/sprint/replay.sh --check DIR amsterdam    the same for Amsterdam's, which a replay saves in NEW_DIR/amsterdam
#   ONLY_BUILD=1 stops after the build, and proves nothing.
#   REUSE=<commit whose whole replay passed> leaves out the two full corpora if that commit recorded the same four Blood binaries and
#   everything else that the replay reads is the same. The last line then names the commit, so package.py refuses the output.
# BASE=<earlier full.jsonl> adds a per-case comparison for Osaka. Exit 0 only if every check holds. See verify.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
S=$(realpath -m "${S:-$HOME/sprint}")

usage() { echo 'Usage: replay.sh NEW_DIR | --check DIR [osaka|amsterdam]' >&2; exit 2; }
declare -A folder=([osaka]=corpus29 [amsterdam]=amsterdam)
check() { python3 -I -B - "$1" "$S/${folder[$2]}/manifest.jsonl" "evidence/$2-corpus/summary.json" "$3" "$2" <<'PY'
from collections import Counter
import hashlib, json, pathlib, sys
out, manifest, pins, base, corpus = pathlib.Path(sys.argv[1]), *sys.argv[2:]
CASES, EXPECT, REVM = {"osaka": (14664, {"accepted": 13849, "invalid": 815}, 3),
                       "amsterdam": (16907, {"accepted": 15872, "invalid": 1035}, 11)}[corpus]
ADDRESSES = 18
problems = []
def need(ok, message):
    if not ok: problems.append(message)
def rows(path):
    return [json.loads(x) for x in pathlib.Path(path).read_text().splitlines()]
def label(r):
    return r["status"] if r["status"] in ("pass", "unsupported") else f"{r['status']} {r.get('class')}"
try:
    pinned = json.loads(pathlib.Path(pins).read_text())
    need(hashlib.sha256(pathlib.Path(manifest).read_bytes()).hexdigest() == pinned["sha256"]["manifest.jsonl"], "manifest digest")
    want = {r["caseId"]: r for r in rows(manifest)}
    got, summary, bridge = rows(out / "full.jsonl"), json.loads((out / "full.json").read_text()), rows(out / "bridge.jsonl")
    now = {r["caseId"]: r for r in got}
    need(len(want) == len(got) == len(now) == CASES, f"rows {len(got)}, unique {len(now)}, manifest {len(want)}, need {CASES}")
    need({i: r["key"] for i, r in now.items()} == {i: r["key"] for i, r in want.items()}, "case IDs or keys differ from the manifest")
    need(all(set(r) == {"key", "caseId", "status"} for r in got), "a row has other fields than a pass")
    need({r["status"] for r in got} == {"pass"}, "a case did not pass")
    tally = {}
    for i, r in now.items():
        tally.setdefault(want[i]["expect"] if i in want else "unknown", Counter())[r["status"]] += 1
    need(tally == {k: {"pass": n} for k, n in EXPECT.items()}, f"outcomes {tally}")
    need(summary.get("manifestCases") == summary.get("selected") == CASES and summary.get("status") == {"pass": CASES}, "summary totals")
    need(summary.get("expect") == {k: {"pass": n} for k, n in EXPECT.items()}, "summary outcomes")
    need(summary.get("class") == {} and summary.get("faults") == [] and summary.get("unreproducedFaults") == 0, "batch faults or failure classes")
    digests = {k.split(".")[0]: v for k, v in pinned["sha256"].items()} | {"results": hashlib.sha256((out / "full.jsonl").read_bytes()).hexdigest()}
    need(summary.get("sha256") == digests, "corpus or results digest")
    calls = Counter()
    for r in bridge: calls.update(r["requests"])
    need(len(calls) == ADDRESSES and min(calls.values()) > 0, f"the backend answered {len(calls)} addresses, need {ADDRESSES}")
    report = {"outcomes": tally, "notPassing": [{**r, "id": want.get(r["caseId"], {}).get("id")} for r in got if r["status"] != "pass"],
              "missing": [want[i].get("id", i) for i in want if i not in now], "backendRequests": sum(calls.values()),
              "revmLimitations": [{**r, "id": want[r["caseId"]]["id"], "blood": now.get(r["caseId"], {}).get("status")}
                                  for r in pinned["revm"]["nonPasses"]]}
    need(len(report["revmLimitations"]) == REVM, "pinned REVM non-passes")
    if base:
        old = {r["caseId"]: r for r in rows(base)}
        need({i: r["key"] for i, r in old.items()} == {i: r["key"] for i, r in now.items()}, "BASE covers other cases")
        report["base"] = {"sha256": hashlib.sha256(pathlib.Path(base).read_bytes()).hexdigest(),
                          "changes": Counter(f"{label(old[i])} -> {label(r)}" for i, r in now.items() if i in old),
                          "changed": [want[i]["id"] for i, r in now.items() if i in old and i in want and label(old[i]) != label(r)]}
    report["problems"] = problems
    (out / "check.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
    problems.append(f"unreadable: {error!r}")
for p in problems: print("REFUSED", p, file=sys.stderr)
sys.exit(1 if problems else 0)
PY
}

if [ "${1-}" = --check ]; then
  name=${3:-osaka}
  [[ $# -le 3 && -n ${2-} && -n ${folder[$name]-} ]] || usage
  check "$(realpath "$2")" "$name" "${BASE:-}"; exit
fi
[ $# = 1 ] || usage
out=$(realpath -m "$1")
[ ! -e "$out" ] || { echo "$out exists" >&2; exit 2; }
: "${REVM_FRAME:?source the prepared env first}"
used=(core adapters parity tools workspace.blood evidence/S02 evidence/osaka-corpus evidence/amsterdam-corpus evidence/state-baseline evidence/transactions)
[ -z "$(git status --porcelain -- "${used[@]}")" ] || { echo 'The code under test has local changes' >&2; exit 2; }
mkdir -p "$out/bin" "$out/amsterdam"
began=$SECONDS
step() { echo "[$((SECONDS - began)) s] $*" | tee -a "$out/steps.log"; }

# Empty Blood store, object cache and Cargo target. Only the toolchains and downloaded crates are reused.
export BLOOD_DB=$out/build/store BLOOD_OBJ_CACHE=$out/build/objs XDG_CACHE_HOME=$out/build/cache XDG_STATE_HOME=$out/build/state
mkdir -p "$XDG_CACHE_HOME" "$XDG_STATE_HOME"
step build
{ git rev-parse HEAD; blood --version; "${BLOOD_CC:-clang-18}" --version | head -1; rustc --version; python3 --version; uname -srm; } > "$out/toolchain.txt"
for x in bevm_frame:bevm-frame bevm_tx:bevm-tx eth_tx_cli:eth-tx eth_trie_cli:eth-trie; do
  blood build "${x%:*}.cli.main" --release -o "$out/bin/${x#*:}"
done > "$out/build.log" 2>&1 || { tail -20 "$out/build.log" >&2; exit 1; }
cargo build --release --offline --locked --manifest-path adapters/precompile/Cargo.toml --target-dir "$out/build/cargo" \
  >> "$out/build.log" 2>&1 || { tail -20 "$out/build.log" >&2; exit 1; }
cp "$out/build/cargo/release/native-precompile" "$out/bin/"
(cd "$out/bin" && sha256sum *) > "$out/binaries.sha256"
sha256sum < "$REVM_FRAME" | sed 's/-$/revm-frame (prebuilt)/' >> "$out/binaries.sha256"
[[ -z ${ONLY_BUILD:-} ]] || { step 'built only'; exit; }

# The binaries stand for core/. Documents and the scorer of the block tests aren't part of a replay.
reusable() { # COMMIT
  local rest=()
  mapfile -t rest < <(printf '%s\n' "${used[@]}" evidence/sprint/replay.sh .github/workflows .cargo rust-toolchain{,.toml} | grep -vx core)
  git diff --quiet "$1" HEAD -- "${rest[@]}" ':(exclude)*.md' ':(exclude)adapters/block' &&
    diff <(git show "$1:evidence/release-readiness/engine.sha256" | grep -v '^#') <(grep -E '  (bevm-frame|bevm-tx|eth-trie|eth-tx)$' "$out/binaries.sha256") > /dev/null
}
reused=''
if [[ -n ${REUSE:-} ]]; then
  if ! git cat-file -e "$REUSE^{commit}" 2> /dev/null; then step "not reused: $REUSE is not in this clone"
  elif reusable "$REUSE"; then reused=$REUSE; else step "not reused: the engine or its replay differs from $REUSE"; fi
fi

export TX=$out/bin/eth-tx BEVM_TX=$out/bin/bevm-tx TRIE=$out/bin/eth-trie NATIVE_PRECOMPILE=$out/bin/native-precompile
quote() { python3 -c 'import shlex, sys; print(shlex.join(sys.argv[1:]))' "$@"; }
driver() { # [BRIDGE OPTIONS...]
  local bridge
  bridge=$(quote python3 -B adapters/precompile/bridge.py --engine "$(quote "$BEVM_TX" --native)" --backend "$(quote "$NATIVE_PRECOMPILE")" --timeout 55 "$@")
  quote "$S/txenv/bin/python" -B adapters/state/blood.py --timeout 60 --decoder "$(quote "$TX")" --engine "$bridge"
}
roots="$(quote "$S/stateenv/bin/python") -B adapters/state/roots.py"
score() { # CORPUS NAME ENGINE [FILTER...]. The time limits are for each batch, whatever its size.
  local corpus=$1 name=$2 engine=$3; shift 3
  python3 -B adapters/state/corpus_score.py "$S/${folder[$corpus]}" --pins "evidence/$corpus-corpus/summary.json" --engine "$engine" \
    --roots "$roots" --check-roots "$(quote "$TRIE")" --batch 512 --jobs 2 --timeout 130 --isolate 300 --out "$name.jsonl" --summary "$name.json" "$@"
}
# Most of the time goes to starting programs, so the batches are large. The two corpora are about as long, so each has half the jobs.
if [[ -n $reused ]]; then
  step "full corpus of Osaka and of Amsterdam: the results of $reused, which has the same engine"
else
step 'full corpus of Osaka and of Amsterdam'
score osaka "$out/full" "$(driver --stats "$out/bridge.jsonl")" > "$out/run.log" 2>&1 & osaka=$!
code=0; score amsterdam "$out/amsterdam/full" "$(driver --stats "$out/amsterdam/bridge.jsonl")" > "$out/amsterdam/run.log" 2>&1 || code=$?
step "Amsterdam's corpus exit $code"
osaka_code=0; wait "$osaka" || osaka_code=$?
step "Osaka's corpus exit $osaka_code"
check "$out" osaka "${BASE:-}" || { tail -5 "$out/run.log" >&2; exit 1; }
check "$out/amsterdam" amsterdam '' || { tail -5 "$out/amsterdam/run.log" >&2; exit 1; }
[ "$code$osaka_code" = 00 ] || { echo "REFUSED corpus_score.py exit $osaka_code and $code" >&2; exit 1; }
fi

step 'transactions, 94'
"$S/txenv/bin/python" -B adapters/tx/oracle.py score --results "$out/transactions.jsonl" -- "$TX" > "$out/transactions.log"
cmp "$out/transactions.jsonl" evidence/transactions/results.jsonl
[ "$(grep -c '"status": "pass"' "$out/transactions.jsonl")" = 94 ] && [ "$(wc -l < "$out/transactions.jsonl")" = 94 ]

step 'sample, 20, and controls'
mkdir "$out/sample"
python3 -I -B - "$S/corpus29" "$out/sample" <<'PY'
import json, pathlib, sys
corpus, out = map(pathlib.Path, sys.argv[1:])
ids = {json.loads(x)["caseId"] for x in open("evidence/state-baseline/manifest.jsonl")}
for name in ("inputs.jsonl", "oracle.jsonl"):
    with open(corpus / name) as source, open(out / name, "w") as target:
        target.writelines(x for x in source if json.loads(x)["id"] in ids)
PY
# The committed sample manifest carries a digest for every row, which harness.py checks.
plain=$(driver)
sample() { python3 -B adapters/state/harness.py "$out/sample" --engine "$1$plain" --roots "$roots" \
  --check-roots "$(quote "$TRIE")" --out "$out/$2.jsonl"; }
sample '' sample > "$out/sample.log"
[ "$(cat "$out/sample.log")" = '20/20 pass' ] && [ "$(wc -l < "$out/sample.jsonl")" = 20 ]
# A wrong gas value and a wrong rejection reason must each fail their one case, for that cause.
cat > "$out/reason.py" <<'PY'
import json, subprocess, sys
done = subprocess.run(sys.argv[2:], stdin=sys.stdin, stdout=subprocess.PIPE, text=True)
for line in done.stdout.splitlines():
    row = json.loads(line)
    print(json.dumps({**row, "reason": "NOT_THE_REASON"} if row["id"] == sys.argv[1] else row))
sys.exit(done.returncode)
PY
read -r good bad < <(python3 -I -B -c 'import json, sys
rows = [json.loads(x) for x in open(sys.argv[1])]
print(*(next(r["id"] for r in rows if bool(r["exception"]) == kind) for kind in (False, True)))' "$out/sample/oracle.jsonl")
control() { # NAME CASE CLASS WRAPPER
  code=0; sample "$4 " "$1" > "$out/$1.log" || code=$?
  python3 -I -B - "$out/$1.jsonl" "$code" "$2" "$3" <<'PY'
import json, sys
rows = [json.loads(x) for x in open(sys.argv[1])]
got = sys.argv[2], len(rows), [(r["caseId"], r["status"], r["class"]) for r in rows if r["status"] != "pass"]
sys.exit(None if got == ("1", 20, [(sys.argv[3], "fail", sys.argv[4])]) else f"REFUSED control: {got}")
PY
}
control wrong-gas "$good" gas-used "python3 -B adapters/state/corpus_fault.py gas $good"
control wrong-reason "$bad" wrong-exception "$(quote python3 -B "$out/reason.py" "$bad")"

step "Amsterdam's controls"
read -r good bad < <(python3 -I -B -c 'import json, sys
rows = [json.loads(x) for x in open(sys.argv[1])]
print(*(next(r["caseId"] for r in rows if r["expect"] == kind) for kind in ("accepted", "invalid")))' "$S/amsterdam/manifest.jsonl")
amsterdam_control() { # NAME CASE CLASS WRAPPER
  local code=0
  score amsterdam "$out/amsterdam/$1" "$4 $plain" --key "$2" > "$out/amsterdam/$1.log" 2>&1 || code=$?
  python3 -I -B - "$out/amsterdam/$1.jsonl" "$code" "$2" "$3" <<'PY'
import json, sys
got = sys.argv[2], [(r["caseId"], r["status"], r.get("class")) for r in map(json.loads, open(sys.argv[1]))]
sys.exit(None if got == ("1", [(sys.argv[3], "fail", sys.argv[4])]) else f"REFUSED control: {got}")
PY
}
amsterdam_control wrong-gas "$good" gas-used "python3 -B adapters/state/corpus_fault.py gas $good" & gas=$!
amsterdam_control wrong-reason "$bad" wrong-exception "$(quote python3 -B "$out/reason.py" "$bad")"
wait "$gas"
if [[ -z $reused ]]; then
  (cd "$out/amsterdam" && sha256sum full.jsonl full.json bridge.jsonl > results.sha256)
  step 'Amsterdam holds: 16907 corpus, 2 controls'
fi

step 'frames, 235'
mkdir "$out/frames"
python3 -B adapters/smoke.py "$out/bin/bevm-frame" "$REVM_FRAME" "$out/frames" > "$out/frames.log" || { cat "$out/frames.log" >&2; exit 1; }
if [[ -n $reused ]]; then
  step "all other checks hold: 94 transactions, 20 sample, 4 controls, 235 frames. Both corpora are reused from $reused"
  sha256sum "$out"/{transactions.jsonl,sample.jsonl} | sed "s|$out/||" | tee "$out/results.sha256"
  exit
fi
step 'all checks hold: 14664 corpus, 94 transactions, 20 sample, 2 controls, 235 frames'
sha256sum "$out"/{full.jsonl,full.json,bridge.jsonl,transactions.jsonl,sample.jsonl} | sed "s|$out/||" | tee "$out/results.sha256"
