# Geth witness for the #51 workloads

An optional check that a third, independent client reaches the same result on the four synthetic fixtures. It takes no timings and no benchmark depends on it.

```sh
ORACLE_CACHE=/absolute/cache/dir \
  experiments/workloads/oracle/run.sh /absolute/new/dir /path/to/bevm-bench /path/to/revm-bench
```

It needs Linux, Go 1.21+, `uv`, Python 3.11+ and network access to the Go proxy and PyPI on the first run. That run compiles geth and took 72 s on an 8-CPU VM with `GOMAXPROCS=2`. With `ORACLE_CACHE` kept, a rerun took 13 s. The engines are optional. The last line is `oracle: all cases pass` and the exit status is 0 only if everything agrees.

## What runs

- **[main.go](main.go)** loads the prestate into geth v1.17.12 (`d3ba1c855165`, the handover pin, held by `go.sum`) and applies each transaction with `core.ApplyMessage` on one shared state. It prints a `bevm.tx_accepted` reply with cumulative gas and state root for each transaction, then the block's gas, receipts root and bloom. Each allocation is read back from a committed trie.
- **[agree.py](agree.py)** compares an engine's replies with geth's: gas, success, output, ordered logs and the whole allocation after every transaction. It then rebuilds every state root, the receipts root and the bloom from the engine's own replies with the pinned Python trie. From the inputs alone it checks that each transaction burns `7 × gas`, tips `2 × gas` and fits in the block gas left.

Geth's nonce, balance, base fee, sender code, transaction gas cap and block gas checks are all on. Input outside the shared spec is refused, including `BLOCKHASH`, other transaction types and a second prestate.

## Limits

- **No signatures.** The sender is given explicitly, so sender recovery is not tested. The R and S fields hold the sender and position only to keep transaction hashes distinct, because geth files logs by hash. Hashes appear in no output.
- **Transactions, not block import.** There are no system calls (EIP-2935, EIP-4788, EIP-7002, EIP-7251), withdrawals, requests, transactions root, header or consensus checks. The state root covers the fixture allocation only.
- Four synthetic cases, all successful calls. Agreement here is not Ethereum parity and clears no gate.
- `agree.py` shares `adapters/state/roots.py` with the existing state harness. Geth computes the same roots with its own trie.
