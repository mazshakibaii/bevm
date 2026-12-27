# ADR 0017 · One call runs a whole block, and takes a refused one back

26 December 2026, for #122 and #124. Amended on 27 December 2026 for #129: `run_block` takes the access list beside a block.

## Context

BEVM ran transactions, and each host put blocks together itself: the system calls, the order of the checks, the gas that is left, the requests, and a dozen comparisons with the header. Each of those is a place to accept a wrong block. A host also needs its state back when a block turns out to be invalid, which is often known only at the end.

## Decision

**`bevm_block.run_block` takes the bytes of a block and the state after its parent, and does all of it.** It also takes the RLP of the parent's header, the recent block hashes, the chain, the fork and the blob parameters. The caller picks the last two by the time of the block, because the schedule belongs to the network. It gives the block, the receipts and the requests, or fails:

- `BlockInvalid` names the rule in the words of EELS. If a block breaks several rules, the first in the order of EELS gives the name. Only the state root is compared later than there, because it takes the longest.
- `BlockUnsupported` means that BEVM can't tell, as in [ADR 0004](0004-unsupported-is-not-a-result.md).

It knows Paris to Amsterdam. The forks differ in a few conditions, as they do in EELS, so there is one function for all of them.

**What isn't pure comes from the caller.** `bevm_block` has no capability and no native code. Precompiles come from the `NativeBackend` in scope and missing state from the `StateSource`, as for a transaction. For signers it has a service of its own, `TxReader`, with the signature of `bevm_native.read_tx`. [The block program](../../standalone/block/cli.blood) provides it in five lines. A plain function as an argument would need no service, but a function type in Blood can fail with only one type of error, and this one has three.

**The access list beside an Amsterdam block is optional, and only names a fault.** The header has the hash of the right list and BEVM builds that list itself, so another copy can't add anything to the verdict. If it could refuse a block, whoever passed on a wrong copy could make a valid block look invalid. The copy does tell what kind of mistake a wrong hash is, and the official tests have a name for each:

- The copy doesn't have the header's hash: `INVALID_BAL_HASH`.
- It has, and either isn't a list of items that each start with an address, or has the right accounts in another order or one of them twice: `INCORRECT_BLOCK_FORMAT`. The other fields of an account aren't checked for this name, so a fault in them gives the name below.
- Anything else, and also without a copy: `INVALID_BLOCK_ACCESS_LIST`.

EELS has no names here, only one comparison of hashes, so the tests are the source. They call a wrong order inside an account, and a wrong order together with an account too many, a wrong list.

**The state root is compared if the state is complete.** With a state on demand nobody but the caller can compute the root. Then `BlockRun.root_checked` is false, and the block is only valid if the caller finds the root in its header.

## Taking a block back

After any failure the state is as it was: accounts, slots with their original values, wiped accounts, and no open transaction or record.

| | Keep what records replace (chosen) | Copy the state first | Leave it to the caller |
|---|---|---|---|
| **Cost** | Follows what the block touches | Follows the size of the state, for every block | None here, but a copy there |
| **Changes the engine** | At the end of a record only | No | No |

`State.start_undo` starts to keep, `State.undo` puts everything back, and `State.end_undo` forgets it. [ADR 0016](0016-block-access-record.md) already keeps changes apart from the state while a record is open. So `end_record` now moves the old entry into the undo list where it used to drop it. On Amsterdam each index has a record anyway. On older forks one record holds the whole block, only for this.

- **What it costs:** a record copies each account that it reads once, with its code, and each slot once. On older forks that is once for a block. On Amsterdam it is once for each transaction, but only the oldest entry is kept for `undo`, which moves them back.
- **Transactions on their own cost the same.** The four workloads take the same number of instructions as before, within 1 for `eth`, `transfer` and `swap` and 20 of 13 million for `block`.
- **What a `StateSource` answered stays**, after an undo too. It is still true, and the next block would ask again.

## Consequences

- The malformed legacy transaction that EELS can't decode is refused before the header is checked. Other types are decoded at their turn, so a fault in one comes after those of the transactions before it. There are two exceptions, which `read_block` refuses, so their names come before that of any other fault: a blob transaction that still carries its blobs and, before Amsterdam, a legacy transaction inside a byte string.
- For Cancun and Prague the engine has the blob limits of the forks themselves. A network with higher ones is unsupported there. From Osaka on, any limit works.
- The caller keeps `Block.header_bytes` as the next parent, and the hashes of the last 256 blocks.
