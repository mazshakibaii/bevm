#!/usr/bin/env bash
# Rebuild artifacts.json with the pinned compiler, then the pinned REVM runner. Needs curl, jq and cargo.
# Everything downloaded or built stays in $DVP_WORK, outside Git.
set -euo pipefail
cd "$(dirname "$0")"
work=${DVP_WORK:?set DVP_WORK to a directory outside the checkout}
mkdir -p "$work"
solc=$work/solc-0.8.39
sum=b8b0642d46838575d3177628b685564b52f51f2aee546cb4dce781951d23c666
[ -f "$solc" ] || curl -fsSL -o "$solc" \
  'https://binaries.soliditylang.org/linux-amd64/solc-linux-amd64-v0.8.39%2Bcommit.ce47f2c8'
echo "$sum  $solc" | sha256sum --check --quiet
chmod +x "$solc"
(cd contracts && "$solc" --evm-version osaka --optimize --optimize-runs 200 --metadata-hash none \
  --combined-json bin,hashes Dvp.sol) \
  | jq -S '{solc:.version, flags:"--evm-version osaka --optimize --optimize-runs 200 --metadata-hash none",
            contracts:(.contracts|with_entries(.key|=sub("^.*:";"")))}' > "${DVP_ARTIFACTS:-artifacts.json}"
[ "${1:-}" = --contracts ] || CARGO_TARGET_DIR=$work/target cargo build --release --locked --manifest-path runner/Cargo.toml
