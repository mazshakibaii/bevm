#!/usr/bin/env bash
# Rebuild artifacts.json with the compiler that experiments/dvp/build.sh pins. Needs curl and jq.
# Usage: build.sh CACHE_DIR [OUTPUT]. CACHE_DIR is outside the checkout and keeps the compiler.
set -euo pipefail
work=$(realpath -m "${1:?Usage: build.sh CACHE_DIR [OUTPUT]}")
out=$(realpath -m "${2:-$(dirname "$0")/artifacts.json}")
cd "$(dirname "$0")/contracts"
mkdir -p "$work"
solc=$work/solc-0.8.39
sum=b8b0642d46838575d3177628b685564b52f51f2aee546cb4dce781951d23c666
[ -f "$solc" ] || curl -fsSL -o "$solc" \
  'https://binaries.soliditylang.org/linux-amd64/solc-linux-amd64-v0.8.39%2Bcommit.ce47f2c8'
echo "$sum  $solc" | sha256sum --check --quiet
chmod +x "$solc"
flags='--evm-version osaka --optimize --optimize-runs 200 --metadata-hash none'
# shellcheck disable=SC2086
"$solc" $flags --combined-json bin-runtime,hashes Workload.sol |
  jq -S --arg flags "$flags" --arg source "$(sha256sum Workload.sol | cut -d' ' -f1)" --arg solc "$sum" \
    '{solc: .version, solcSha256: $solc, flags: $flags, sourceSha256: $source,
      contracts: (.contracts | with_entries(.key |= sub("^.*:"; "")))}' > "$out"
