# Rule for #140, written before anything was counted

**Question.** Is it worth it that BEVM asks a `StateSource` for code apart from the account, by its hash?

**Counted.** Every account, slot and code that a source gives while a valid block runs on a state that starts empty. The blocks of one test run in order on one `State`. The bytes are 72 for an account without its code (nonce 8, balance 32, code hash 32), 32 for a slot, and the length of the code.

**Needed.** Code is needed if it is run, copied by `EXTCODECOPY`, measured by `EXTCODESIZE`, or looked at for a delegation (EIP-7702) by a call, a sender or an authorization. It is not needed for `BALANCE`, for `EXTCODEHASH`, to see whether an account is empty, or for the state root, because the hash answers all of those.

**What the change would avoid.** Two parts, reported apart:

- *Unneeded:* the code of an account that nothing needs.
- *Repeated:* needed code that is equal to code that the source has already given.

**Groups.** `mixed`, `spread`, all valid blocks of the Osaka tests, all valid blocks of the Amsterdam tests. The four transaction workloads are reported and decide nothing, because `mixed` has the same transactions in a whole block.

**Worth a design** if one group passes 1 and also 2 or 3:

1. **Share.** Unneeded and repeated code together are at least 10% of all bytes from the source.
2. **Reads.** Unneeded codes are at least 5% of the reads of a database that keeps code apart by its hash: one for each account, slot and code that isn't empty. Repeated code doesn't count here, because a source can already keep the last codes by hash.
3. **Work.** Copying the unneeded and the repeated code takes at least 1% of the instructions of the whole block on demand, counted with callgrind. Only `mixed` and `spread` have this figure. An upper bound is enough if it is below 1%.

A test corpus has to pass twice: over all blocks together, and as the mean over test functions with equal weight. Otherwise one function with thousands of cases could decide.

**If nothing passes,** the report recommends closing #140, whatever single tests show.

**Check of the count.** Each block runs a second time, with other bytes in place of every code that the count calls unneeded and that `EXTCODEHASH` didn't read. The block still has to agree with its header, which has the gas, the receipts, the requests and on Amsterdam the access list. One that doesn't means that the count is wrong.

**Expected, from reading the code.** `mixed` and `spread` have no unneeded code: they have only transfers of ether to accounts without code, and calls. A call or a transfer to a contract runs it, so it needs the code. What is left is `BALANCE`, `EXTCODEHASH`, a creation at a contract's address, and ether that arrives without a call: withdrawals, fees and `SELFDESTRUCT`. `spread` has many equal contracts, so it should pass 1. The two corpora are open.

**Bias.** None of this is mainnet. The tests look for edge cases, so they use `BALANCE`, `EXTCODEHASH` and `SELFDESTRUCT` on contracts far more often than users do, which favours the change. Their contracts are tiny, which works against it in 1 and not in 2. The synthetic blocks have no such opcode, which works against the change.
