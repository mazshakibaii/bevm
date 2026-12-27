# ADR 0018 · A tree in memory gives the root after a block from what changed

27 December 2026, for #139.

## Context

`state_root` builds every trie again from all accounts and slots. Its cost follows the size of the state, and it needs all of the state in memory. An Ethereum client keeps the tree and changes only the nodes above what a block changed.

## Decision

**The caller holds a `StateTree`, a plain value in memory, and `run_block_on_tree` keeps it at the state.** The call takes what `run_block` takes and the tree. It runs the block, computes the root from the tree and the changes, and compares it with the header. A valid block changes the state and the tree. After any failure both are as before. The state can be complete or on demand.

| | |
|---|---|
| `StateTree.of(state)` | The tree of a complete state |
| `StateTree.from_nodes(root, nodes)` | A tree of which the caller has only some nodes, such as those that come with a block as its witness |
| `run_block_on_tree(…, mut tree, mut state)` | `run_block`, with the root from the tree |

`run_block`, `run_block_on_demand` and `state_root` stay as they are. `state_root` is the reference that the tests compare with.

**Nodes are kept by their hash**, in `eth_trie.Nodes`, as the RLP that the hash is of. So a node that is found is the right one, whatever happened before, and one that is lost can only be missing.

| | Nodes by hash (chosen) | Nodes by their place in the tree | Nodes that point to each other |
|---|---|---|---|
| **A wrong or lost node** | Is missing | Can be an old one, so each needs a check | Can't be told |
| **Nodes from outside** | Go in as they are | Need their place too | Must be decoded and linked |
| **Same node in two places** | Needs a count | No question | No question |
| **Cost of a step down** | Look up and decode | Look up and decode | Follow a number |

- **A missing node is `BlockUnsupported`**, never a root ([ADR 0004](0004-unsupported-is-not-a-result.md)). When a deletion leaves a branch with one child, that child joins with its parent. How depends on what the child is, so its node is read then, even if no change is below it. If it isn't there, the block is unsupported.
- **An edit is a value of its own.** Computing a root only reads the tree and gives a `NodeEdit`: the nodes to add and those to drop. The tree changes only when the root was right. So a refused block has nothing to undo in it.
- **Each node counts the places where it stands**, because equal storage gives equal nodes. An edit names each place that it fills or empties, so nothing has to be followed down, except the storage of a deleted account. Nodes from `from_nodes` have no count and are never dropped. One that a block adds later counts only the places that this tree has filled. An account that the caller didn't supply can have the same node, and it goes when the known places are empty. A later block that needs it is then unsupported, though a complete tree would have it. The caller then makes a new tree from more nodes.
- **All changes go down the tree together**, sorted, so a node above many of them is hashed once. `StateTree.of` is the same code with every account and slot as a change to an empty tree.
- **What changed comes from the block access list**, which `bevm_block` builds on every fork. It names the accounts and slots, and their values come from the state. Every slot that a transaction set to something else is there. Before Amsterdam one record covers the whole block, so an account that is deleted and made again just as it was has no change in it. So `rt_touched` also takes the accounts that this block deleted. The list has no public fields, so it is read from its RLP. That costs only the caller with a tree.
- **The tree must be that of the parent.** Its root is compared with the parent's header first, and another tree is `BlockUnsupported`.
- **The state must be the one that the tree describes**, and BEVM doesn't detect a difference in what the block leaves unchanged. `run_block` hashes the whole state, so it refuses such a state with `INVALID_STATE_ROOT`. Here it can pass. Comparing the old leaf of each changed account with the state would find some of these, but it needs another lookup for each, and it would still say nothing about all the others.

**A deleted account on demand.** Before Cancun a contract can delete itself while the state on demand has seen only some of its slots. Since EIP-6780 only a contract made in the same transaction can, and the tree has no storage for that. `State.is_newly_wiped` says which accounts this block deleted for the first time, also where the block made one again just as it was. If the old tree has storage for one, its trie is built again from the slots that the state lists. That looks through all listed slots, once for each such account. Later blocks change that trie like any other, even if the account is deleted once more: by then the state lists every slot that it has, so the list has every slot that the account loses. A complete state always lists them all. So storage can't change in any other way without a change in the list.

## Cost

Hashes for one synthetic block on states of three sizes. It changes 410 accounts, makes 40, and changes 500 slots in 50 contracts. Each state has 100 contracts with 1,000 slots each. The counts are for the whole call, so they include the roots of the block's lists.

| Accounts | Hashes, `run_block_on_tree` | Hashes, `run_block` |
|---:|---:|---:|
| 10,000 | 3,863 | 259,386 |
| 100,000 | 4,281 | 474,244 |
| 1,000,000 | 4,696 | 2,594,779 |

100 times as many accounts take 22% more hashes, because the tree gets deeper. In a valid timing it took 1.52 times as long, 14.98 ms against 9.91 ms. `run_block` took 20 times as long, 1,594 ms against 79.76 ms. The [report](../../evidence/state-tree/report.md) has both and says how to repeat them.

`StateTree.of` hashes the same nodes as a full rebuild, but one at a time and with a copy of each, so it should take longer than `state_root`. That wasn't timed.

## Checked

- Seeded changes give the root of a full rebuild after each step, and in single tries also the same nodes with the same counts. The pinned Python trie gave the expected roots.
- The [block program](../../standalone/block/cli.blood) runs each of the 83,611 official tests both ways, `run_block` on the whole state and `run_block_on_tree` on demand, and CI repeats it on each change to the engine. All verdicts and roots agree. See the [report](../../evidence/state-tree/report.md).
- **The official tests don't reach one case**: an account that is deleted and made again in one block, with old storage that nobody read. A fault planted there passed all of Paris and Shanghai. A test in `core/bevm_block/run_tests.blood` fails for it.

## Consequences

- The tree and a complete state hold the same data twice. A caller with a tree can use a state on demand, with its own `StateSource`.
- To go back behind a block that was accepted, the caller keeps a copy of the tree, as it does of the state.
- A service that supplies nodes when they are missing could come later. It would be asked in one place, `Nodes.load`, for a hash, and its answer could be checked against that hash.
- Nothing is stored on disk, and there is no way yet to take the new nodes out and store them.
