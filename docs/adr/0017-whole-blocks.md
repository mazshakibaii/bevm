# ADR 0017 · One call runs a whole block, and takes a refused one back

26 December 2026, for #122 and #124. Amended on 27 December 2026 for #129, `run_block` takes the access list beside a block, and for #135, a block on demand waits for its root. Amended the same day for #138, signers on several CPUs.

## Context

BEVM ran transactions, and each host put blocks together itself: the system calls, the order of the checks, the gas that is left, the requests, and a dozen comparisons with the header. Each of those is a place to accept a wrong block. A host also needs its state back when a block turns out to be invalid, which is often known only at the end.

## Decision

**`bevm_block.run_block` takes the bytes of a block and the state after its parent, and does all of it.** It also takes the RLP of the parent's header, the recent block hashes, the chain, the fork and the blob parameters. The caller picks the last two by the time of the block, because the schedule belongs to the network. It gives the block, the receipts and the requests, or fails:

- `BlockInvalid` names the rule in the words of EELS. If a block breaks several rules, the first in the order of EELS gives the name. Only the state root is compared later than there, because it takes the longest.
- `BlockUnsupported` means that BEVM can't tell, as in [ADR 0004](0004-unsupported-is-not-a-result.md).

It knows Paris to Amsterdam. The forks differ in a few conditions, as they do in EELS, so there is one function for all of them.

**What isn't pure comes from the caller.** `bevm_block` has no capability and no native code. Precompiles come from the `NativeBackend` in scope and missing state from the `StateSource`, as for a transaction. For signers it has a service of its own, `TxReader`, with the signature of `bevm_native.read_tx`. [The block program](../../standalone/block/cli.blood) provides it in five lines. A plain function as an argument would need no service, but a function type in Blood can fail with only one type of error, and this one has three.

**A caller can have the signers recovered before the block runs.** `bevm_block` splits the work and puts it together, and the caller has the threads: `ahead_work` lists the transactions, `AheadWork.read` calls the `TxReader` in scope for one of them, and the caller puts what was read in `ChainContext.ahead`. `run_block` then takes transaction `i` from read `i`. The field is empty by default, so no other call changes. So `bevm_block` has no capability, and a program that only links it needs none. A caller who doesn't use it gets the same results from the same work as before.

- **The order of faults stays,** because nothing is decided ahead. What the reader said about a transaction, also that it is invalid or that the library failed, is kept until its turn. A bad signature in transaction 9 can't hide a wrong nonce in transaction 2, whichever thread is done first.
- **Reads can't make a result wrong.** Each read carries the bytes of its transaction, the chain and the fork that it was made with, which only `AheadWork.read` can set, and `run_block` compares all three with read `i`. Otherwise it asks the `TxReader` in scope. Reads in another order, too few, too many or kept from another block only save less.
- **What an invalid block costs.** Without it a refusal stops the signatures after it. With it they have all been checked. So `ahead_work` first does what `run_block` does before its first transaction, and gives no work if that refuses the block. It doesn't see the state, so if the state tree isn't that of the parent, or another block is pending, the signatures were wasted too. It also gives no more transactions than the gas of a valid block has room for. One type 4 transaction can still hold as many authorities as fit in the block, but those were always recovered before its gas was checked.
- **It serves `run_block`, `run_block_on_demand` and `run_block_on_tree` alike,** because all three take a `ChainContext`. A run copies what it uses, so the [block program](../../standalone/block/cli.blood), which runs each block twice, reads once.
- **What it gave,** [timed](../../evidence/parallel-signers/report.md) with libsecp256k1 0.2.0: a block of 258 transactions took 43% of its time on one CPU when it had four, and refusing it for its first transaction took 3.1 ms instead of 0.15 ms.
- **Why not a layer.** A layer for `TxReader` that holds the reads was built first. Blood's interpreter runs a layer that holds a list only on fibers, and the native engine refuses a test with fibers, so its tests could not run on both.
- **`TxReader` is a `shareable service`,** which Blood wants for a service that several threads call. A layer for it can hold only state that threads can share.
- **A trap ends the program,** on a thread as anywhere in Blood. A trap in a late transaction now does so also in a block that an earlier one would have refused. If no thread can start, everything runs on the calling one.

| | Read ahead, then run (chosen) | A new operation in `TxReader` for all transactions | Run while others still recover |
|---|---|---|---|
| **Callers who change nothing** | Same work | Each layer needs the new operation | Same work |
| **Where the threads are** | In the program | In each layer | In a scope around the run |
| **Reads the block twice** | Yes, about 0.3% of the instructions | No | Yes |
| **What stays on one thread** | All but the signatures | All but the signatures | Execution, but it starts before the last signature is done |

Recovery while the block runs would gain more on many CPUs. It needs waiting between threads, and it can come later behind the same layer.

**The access list beside an Amsterdam block is optional, and only names a fault.** The header has the hash of the right list and BEVM builds that list itself, so another copy can't add anything to the verdict. If it could refuse a block, whoever passed on a wrong copy could make a valid block look invalid. The copy does tell what kind of mistake a wrong hash is, and the official tests have a name for each:

- The copy doesn't have the header's hash: `INVALID_BAL_HASH`. A header without that hash gets this name too, with or without a copy.
- It has, and either isn't a list of items that each start with an address, or has the right accounts in another order or one of them twice: `INCORRECT_BLOCK_FORMAT`. The other fields of an account aren't checked for this name, so a fault in them gives the name below.
- Anything else, and also without a copy: `INVALID_BLOCK_ACCESS_LIST`.

EELS has no names here, only one comparison of hashes, so the tests are the source. They call a wrong order inside an account, and a wrong order together with an account too many, a wrong list.

**A block whose root nobody has compared is not a result.** With state on demand only the caller can compute the root. At first `run_block` returned such a block with `root_checked: false`. A caller who missed that field took a wrong block for a valid one, and couldn't go back either. Now there are two functions:

| | State | Gives |
|---|---|---|
| `run_block` | Complete. It refuses any other as `BlockUnsupported` | A valid block, a `BlockRun`. It compares the root itself |
| `run_block_on_demand` | Any | A `PendingBlock`, which hides the receipts and the requests |

`PendingBlock.accept` takes the caller's root. If it is the one in the header, the caller gets the `BlockRun`. If not, the block is `BlockInvalid` with `INVALID_STATE_ROOT`, and the state goes back. `PendingBlock.discard` takes the block back without a root.

`PendingBlock` is a `linear struct`, whose values Blood wants used exactly once. We tried what the compiler makes of that beside a `mut State`:

- It refuses a program that ignores the pending block, also with `let _ =`, after an early `return`, and where a `?` in between can fail. Outside `bevm_block` nobody can take it apart or read what it hides.
- It allows the caller to read the state while the block is pending, which computing the root needs.
- **It can't tie the block to its state.** A field can't be `mut`. It can be a view, but then no call can take the pending block and `mut` its state together. So `accept` and `discard` take the state again, as with a `Checkpoint`. `accept` refuses a state on which no block is pending. It doesn't detect one with another pending block, and `discard` detects neither. A second block on a state with a pending one is refused when it runs, because it would lose what the first needs to go back.

## Taking a block back

After any failure the state is as it was: accounts, slots with their original values, wiped accounts, and no open transaction or record.

| | Keep what records replace (chosen) | Copy the state first | Leave it to the caller |
|---|---|---|---|
| **Cost** | Follows what the block touches | Follows the size of the state, for every block | None here, but a copy there |
| **Changes the engine** | At the end of a record only | No | No |

`State.start_undo` starts to keep, `State.undo` puts everything back, and `State.end_undo` forgets it. A pending block leaves it open until its root is there. [ADR 0016](0016-block-access-record.md) already keeps changes apart from the state while a record is open. So `end_record` now moves the old entry into the undo list where it used to drop it. On Amsterdam each index has a record anyway. On older forks one record holds the whole block, only for this.

- **What it costs:** a record copies each account that it reads once, with its code, and each slot once. On older forks that is once for a block. On Amsterdam it is once for each transaction, but only the oldest entry is kept for `undo`, which moves them back.
- **Transactions on their own cost the same.** The four workloads take the same number of instructions as before, within 1 for `eth`, `transfer` and `swap` and 20 of 13 million for `block`.
- **What a `StateSource` answered stays**, after an undo too. It is still true, and the next block would ask again.

## Consequences

- The malformed legacy transaction that EELS can't decode is refused before the header is checked. Other types are decoded at their turn, so a fault in one comes after those of the transactions before it. There are two exceptions, which `read_block` refuses, so their names come before that of any other fault: a blob transaction that still carries its blobs and, before Amsterdam, a legacy transaction inside a byte string.
- For Cancun and Prague the engine has the blob limits of the forks themselves. A network with higher ones is unsupported there. From Osaka on, any limit works.
- The caller keeps `Block.header_bytes` as the next parent, and the hashes of the last 256 blocks.
