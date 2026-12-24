#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
for script in tools/*.sh tools/{ci,blood,evm}/*.sh evidence/sprint/*.sh; do bash -n "$script"; done
(cd parity && sha256sum --check --quiet SHA256SUMS)
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s parity/tests -v
python3 -B parity/tools/settlement_model.py
