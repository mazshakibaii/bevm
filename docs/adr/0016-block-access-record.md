# ADR 0016 · A record inside `State` holds what a transaction read and changed

26 December 2026, for #94.

## Context

An Amsterdam block holds the hash of a list of every account and slot that it touched, with each value that changed ([EIP-7928](https://eips.ethereum.org/EIPS/eip-7928)). A host has to build that list to produce a block, and to compare it with the one in a block that it checks. Only the engine knows which accounts and slots were read. A frame that reverts takes its changes back, but not its reads.

Every change carries an index: 0 for the system calls before the transactions, 1 to n for the transactions, and n + 1 for the withdrawals and the system calls after them. A change counts only if the value at the end of its index differs from the one at the start.

## Decision

**The engine reports, for one index at a time, every account and slot that was read, and the new value of each that ends different.** `State.start_record` opens the record, and `State.end_record` returns an `AccessRecord`. Between them, the host runs one transaction, or all the system calls and withdrawals of one index.

**The record is a second state on top of the first.** `start_record` puts the accounts and storage aside and leaves both maps empty. Since [ADR 0013](0013-state-on-demand.md) the engine asks for a value only after the gas for it is paid, and only on a miss. Now the first access of each value is a miss, and is answered from what was put aside, or from the `StateSource` if that doesn't have it either. Loading isn't journaled, so a revert keeps it. At the end, the keys of the two maps are the accesses, and comparing them with the values put aside gives the changes.

| | A second state (chosen) | A set of accesses beside the state | A log of accesses for the host |
|---|---|---|---|
| **Without a record** | The path of a hit doesn't change | A test at every read of an account or slot | A test at every read |
| **Net changes** | Both values are there to compare | Also needs the values at the start | The host works them out |
| **Risk** | A read that goes past the source is reported as missing data, so it can't go unnoticed | An access that isn't marked is silently absent from the list | As for the set |
| **Cost** | Each value is copied once for each index that reads it, with its code | One entry for each access | One entry for each access, repeats too |

**`BlockAccessList` builds the list.** It takes the records in order and numbers them, leaves out the reads of slots that change at any index, sorts, counts the items for the size limit, and encodes. That is about 120 lines, and most of the ways to get a list wrong are in them. The host hashes the bytes. Comparing hashes is the whole check, so there is no decoder.

It is in `core/bevm`, with its own 25 lines of RLP. `core/eth_trie` has an encoder too, but `bevm` depends on no other package. When this was decided, `eth_trie` could also read standard input, and a project that adds `bevm` would have had to grant that.

## Two reads that came too late

Both showed only in the list, never in a result, and both changes are for Amsterdam only.

- **The beneficiary of a `SELFDESTRUCT` with nothing to send** was asked for at the end of the transaction, and not at all if its frame reverted. Now the opcode reads it. So the last point under "When it asks" in ADR 0013 holds for Osaka only.
- **The delegate of an account that is called** was read when the call started. A call that fails its balance or depth check never starts, but EIP-7928 lists the delegate. Now such a call reads it as well.

## What a host does

This is for a host that produces blocks. To check one, use `run_block` of [ADR 0017](0017-whole-blocks.md), which does all of it.

1. Load what it knows into the `State`, or give a `StateSource`. A state from `State.new(true)` works too. Load before the record opens, because a value loaded during one looks like a change.
2. **Index 0:** open a record, make the system calls for the beacon root and the parent hash, end the record and `add` it.
3. **Each transaction:** a record of its own. Use `tx_apply_on_demand`, with `StateSource.Absent` if there is no source. `tx_apply` finds nothing during a record and reports missing data. If the transaction is refused, end the record and drop it.
4. **The last index:** one record for all withdrawals and then the system calls. For a withdrawal, read the account with `known_account`, also if the amount is zero, and write it with `State.load_account`. An account that ends empty is written as `.None`.
5. Refuse the block if `items()` is more than its gas limit / `BLOCK_ACCESS_ITEM_GAS`, or if the KECCAK256 of `encode()` isn't the hash in its header.

**EIP-7997** needs one `State.load_account`. A chain without the factory adds the account at activation, with nonce 1 and the code from the EIP. The EIP forbids clients to check for it at the fork, so BEVM doesn't.

**EIP-8282** needs two more system calls at the end, after those of EIP-7002 and EIP-7251: the builder deposits and then the builder exits. The host puts the type 0x03 or 0x04 in front of the output, and leaves out a request without output. If one has no code or fails, the block is invalid. The contracts themselves turn the amount to little-endian and open the exits.

## Consequences

- `State` keeps what only a source or a record needs in a list of at most one entry. As a plain optional field it made every `State` larger, and a simple transfer took 68 more instructions on Osaka.
- During a record, `State.account`, `State.slot` and the public maps show only what the record has read.
- A block with many transactions copies the code of a contract once for each transaction that reads it.
- [The evidence](../../evidence/block-access/report.md) compares every valid Amsterdam block in the official tests.
