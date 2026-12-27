#!/usr/bin/env bash
# Plant one fault at a time in a copy of the engine and count how many generated cases it takes to find each.
#   . "$S/env"; bash adapters/fuzz/faults.sh BUILD_DIR NEW_DIR [CASES] [SEED] [Osaka|Amsterdam]
# BUILD_DIR is that of run.sh. Exit 0 only if every fault is found. The working tree is not changed.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $# -ge 2 && ${5:-Osaka} =~ ^(Osaka|Amsterdam)$ ]] || { sed -n 2,5p "$0" >&2; exit 2; }
build=$(realpath -m "$1") cases=${3:-10000} seed=${4:-faults} fork=${5:-Osaka}
mkdir "$2"
out=$(realpath "$2")
blood build bevm_tx.cli.main --release -o "$out/bevm-tx" >&2
bad=0

fault() { # name, file, sed expression
  local dir=$out/$1 code=0
  mkdir -p "$dir/core"
  cp workspace.blood "$dir/"
  cp -r core/bevm core/bevm_tx "$dir/core/"
  sed -i "$3" "$dir/core/bevm/$2"
  ! cmp -s "core/bevm/$2" "$dir/core/bevm/$2" || { echo "$1 changed nothing"; bad=1; return; }
  # Its own store: with the checkout's, the compiler builds the checkout. Neither may lie inside the copy.
  (cd "$dir" && export BLOOD_DB=$out/cache/store BLOOD_OBJ_CACHE=$out/cache/objs && blood build bevm_tx.cli.main --release -o "$dir/bevm-tx") \
    > "$dir/build.log" 2>&1 || { cat "$dir/build.log"; bad=1; return; }
  rm -rf "$out/cache"
  ! cmp -s "$dir/bevm-tx" "$out/bevm-tx" || { echo "$1 built the unchanged engine"; bad=1; return; }
  # The gas follow-ups of a batch come after its cases, so `found` can be up to one batch late.
  BEVM_TX=$dir/bevm-tx bash adapters/fuzz/run.sh "$build" run "$dir/found" --fork "$fork" --cases "$cases" --seed "$seed" --batch 50 --keep 1 --stop \
    --shrink 60 --known 'refusal: |account with only storage: |gas limit over 32 bits: ' > "$dir/run.log" 2>&1 || code=$?
  [[ $code == 1 ]] || { echo "$1: exit $code after $cases cases"; bad=1; return; }
  python3 -B - "$1" "$dir/found" <<'PY'
import json, pathlib, sys
name, folder = sys.argv[1], pathlib.Path(sys.argv[2])
report = json.loads((folder / "summary.json").read_text())
small = [json.loads(p.read_text()) for p in sorted(folder.glob("*-small.json"))]
size = lambda c: sum(len(a["code"]) // 2 - 1 for a in c["case"]["pre"].values()) + len(c["case"]["tx"]["data"]) // 2 - 1
print(f"{name}: first at case {report['firstDifference'].split(':', 1)[1]}, differs in {', '.join(report['outcomes']['differs'].keys() - {'total'})},"
      f" smallest case has {min(map(size, small))} bytes of code and data")
PY
}

# The unchanged engine already differs in the `--known` ways, see evidence/engine-fuzz/report.md.
# Each is a plausible slip, most of them invisible in a single frame.
if [[ $fork == Osaka ]]; then
  fault refund-amount state_ops.blood 's/if value == zero { refund = 4800 }/if value == zero { refund = 15000 }/'
  fault warm-slot-survives-revert state.blood 's/let _ = s.warm_slots.remove(key)/let _ = key/'
  fault warm-account-survives-revert state.blood 's/let _ = s.warm_accounts.remove(address)/let _ = address/'
  fault call-keeps-no-64th call_gas.blood 's|} else { f.gas - f.gas / 64 }|} else { f.gas }|'
  fault create-keeps-no-64th create_ops.blood 's|} else { run.frame.gas - run.frame.gas / 64 }|} else { run.frame.gas }|'
  fault memory-price frame.blood 's|let rest = 3 \* words + words % 512 \* words / 512|let rest = 3 * words|'
  fault log-survives-revert state.blood 's/\.Log => s.logs.truncate(s.logs.len() - 1)/.Log => {}/'
  fault transient-survives-revert state.blood 's/s.transient.insert(key, previous)/let _ = previous/'
  fault static-not-inherited calls.blood 's/is_static: ctx.is_static || op == 0xfa/is_static: op == 0xfa/'
  fault selfdestruct-any-account selfdestruct.blood 's/if s.created.contains(ctx.address) {/if true {/'
  fault authority-gets-no-refund tx_delegation.blood 's/if found.is_some() { refund += TXD_EXISTING_REFUND }//'
  fault delegation-costs-nothing call_gas.blood 's/if delegate is .Some(to) \&\& fork >= .Prague {/if delegate is .Some(to) \&\& false {/'
else
  fault revert-burns-spilled-gas frame.blood 's/f.gas + f.state_gas.spilled/f.gas/'
  fault failure-keeps-the-charge frame.blood 's/StateGas.of(f.state_gas.base)/StateGas.of(f.state_gas.left)/'
  fault refill-skips-ordinary-gas state_gas.blood 's/let back = std.num.min(amount, state.spilled)/let back: u64 = 0/'
  fault caller-gets-no-repayment state_gas.blood 's/let back = std.num.min(state.left, state.spilled)/let back: u64 = 0/'
  fault failed-call-pays-for-account calls.blood 's/if undone { state_refund/if false { state_refund/'
  fault code-limit-of-osaka create.blood 's/if split { AMSTERDAM_CODE_SIZE } else/if false { AMSTERDAM_CODE_SIZE } else/'
  fault code-hash-costs-nothing create.blood 's|if split { HASH_WORD_GAS \* ((size + 31) / 32) }|if split { 0 }|'
  fault selfdestruct-burns-balance selfdestruct.blood 's/if fork != .Amsterdam \&\& to == ctx.address/if to == ctx.address/'
  fault transfer-to-itself-logs calls.blood 's/|| from == to || value/|| value/'
  fault authority-write-paid-each-time tx_delegation.blood 's/if written.insert(authority) {/if written.insert(authority) || true {/'
  fault early-failure-keeps-delegations tx_transition.blood '/Halt.OutOfGas => {/,/return .None/s/mark, false/mark, true/'
  fault exchange-one-too-deep deep_ops.blood 's/29 - q/30 - q/'
fi
exit "$bad"
