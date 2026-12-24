# Workload fixtures for #51

Synthetic Osaka inputs, not live chain data. The contracts are unaudited, unlicensed (`UNLICENSED`) and never deployed.

```sh
python3 -B experiments/workloads/fixtures/generate.py DIR                  # DIR/{eth,transfer,swap,block}.jsonl
python3 -B experiments/workloads/fixtures/check.py DIR CASE < REPLIES      # exit 0, or 1 at the first difference
```

Both need only Python 3.11+. `REPLIES` holds one `bevm.tx_accepted` reply per transaction. Drop the final timing line first.

| Case | Transactions | Gas |
|---|--:|--:|
| `eth` | 1 transfer of ether | 21,000 |
| `transfer` | 1 ERC-20 transfer | 34,295 |
| `swap` | 1 swap through the pool | 78,575 |
| `block` | 256: 64 ether, 128 ERC-20, 64 swaps, interleaved | 10,765,456 |

**State.** The block has 32 funded users, two tokens and one pool. The other cases have two users. All balances and allowances exist beforehand, so no recipient or token slot is new. The fee recipient `0x2a…2a` starts absent. The block gas limit is 30M and all block transaction limits together stay below it.

**Contracts.** [Workload.sol](contracts/Workload.sol) has an ERC-20 token with `approve` and finite `transferFrom` allowances, and a constant-product pool with a 0.3% fee, a reentrancy lock, `Sync` and `Swap` events. Liquidity is prestate, so there are no pool shares, protocol fee or price accumulator. A swap makes four calls to the tokens. No precompile is called and nothing is created.

**Compiler.** `build.sh CACHE_DIR` rebuilds [artifacts.json](artifacts.json) with solc 0.8.39, the same download and SHA-256 as `experiments/dvp/build.sh`. The file records the flags, the source hash and the runtime bytecode. The metadata hash is off, so comments and the licence line do not change the bytecode.

**Checker.** `check.py` runs no engine and does not import the generator. It decodes each transaction and works out the output, ordered logs, nonces, balances, fees, code and every storage slot after it. ETH balances must reflect `value + 9 × gas` for the sender and `2 × gas` for the fee recipient. Gas must equal [gas.json](gas.json) exactly. Both files take their Keccak from `experiments/dvp/harness.py`.

**Gas.** `VENV/bin/python -B pyevm.py DIR --gas > gas.json` regenerates the file with py-evm 0.12.1b1 alone (`experiments/dvp/requirements.txt`). No BEVM, REVM or Geth value goes into it. py-evm stops at Prague, and these inputs avoid the features Osaka changed.

**Corrected before integration.** The first `gas.json` gave 8,985,456 gas for `block`, 1,780,000 too low. `pyevm.py` called the state directly and skipped `state.lock_changes()`, which py-evm's `VM.apply_transaction` runs before each transaction. `persist()` does not clear the EIP-2929 warm set, so later transactions paid warm prices. BEVM's replies exposed it. The fix is that one call, with no value edited. A test now requires gas less call data cost to be the same at every position in the block, for each kind and swap direction. It failed on the old file. The three single cases did not change.

**Tests.** `PYEVM_PYTHON=VENV/bin/python python3 -B experiments/workloads/fixtures/test_fixtures.py`. Without `PYEVM_PYTHON`, only the four tests that need no replies run.
