#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
for script in tools/{ci,blood,evm,release}/*.sh evidence/sprint/*.sh $(git ls-files "standalone/*.sh"); do bash -n "$script"; done
# The tests skip without native programs. A path that leads nowhere, such as BEVM_FRAME from a prepared env before
# `framebuild`, would only fail later and unclearly.
for name in BEVM_FRAME REVM_FRAME BEVM_TX TX_DECODE ETH_TRIE NATIVE_PRECOMPILE BEVM_HOSTED STATE_REFERENCE BEVM_BENCH REVM_BENCH DVP_RUNNER; do
  [[ -z ${!name:-} || -f ${!name} && -x ${!name} ]] || {
    echo "$name=${!name} is not a program. Build it (framebuild makes BEVM_FRAME), unset it, or run tools/release/verify.sh, which sets every path." >&2
    exit 2
  }
done
(cd parity && sha256sum --check --quiet SHA256SUMS)
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s parity/tests -v
python3 -B parity/tools/settlement_model.py
