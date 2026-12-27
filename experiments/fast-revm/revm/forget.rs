//! REVM's process-wide table of recent hashes, and what keeps a pass from finding those of the pass before. See ../RULE.md.
use super::{Res, Sequence};
use alloy_primitives::{keccak256, utils::init_keccak_cache};
use rapidhash::v3::{RapidSecrets, rapidhash_v3_micro_inline};
use revm::{
    InspectCommitEvm, Inspector, MainBuilder,
    interpreter::{Interpreter, interpreter_types::{Jumps, MemoryTr}},
};
use std::{collections::HashSet, hint::black_box};

#[global_allocator]
static ALLOCATOR: tikv_jemallocator::Jemalloc = tikv_jemallocator::Jemalloc;

/// The default of alloy-primitives, which Reth keeps.
const ROWS: usize = 1 << 17;
/// Longer inputs never enter the table.
const LONGEST: usize = 87;
const KECCAK256: u8 = 0x20;

/// Set the size of the table before anything is hashed.
pub fn start() -> Res<()> {
    if init_keccak_cache(ROWS) { Ok(()) } else { Err("the table of hashes was in use".into()) }
}

/// The one row that an input can be in, as alloy-primitives 1.8.1 and fixed-cache 0.1.11 choose it.
fn row(input: &[u8]) -> usize {
    const SEED: RapidSecrets = RapidSecrets::seed(0);
    rapidhash_v3_micro_inline::<false, false>(input, &SEED) as usize & (ROWS - 1)
}

/// The rows of the inputs that KECCAK256 gets.
#[derive(Default)]
struct Used(HashSet<usize>);
impl<CTX> Inspector<CTX> for Used {
    fn step(&mut self, frame: &mut Interpreter, _: &mut CTX) {
        if frame.bytecode.opcode() != KECCAK256 { return; }
        let [.., size, at] = frame.stack.data()[..] else { return };
        let (Ok(size), Ok(at)) = (usize::try_from(size), usize::try_from(at)) else { return };
        if !(1..=LONGEST).contains(&size) { return; }
        // The instruction has not run yet, so its input can end beyond the memory. Those bytes are zero.
        let end = frame.memory.size();
        let mut input = vec![0; size];
        let there = end.saturating_sub(at).min(size);
        input[..there].copy_from_slice(&frame.memory.slice_len(at, there));
        self.0.insert(row(&input));
    }
}

pub type Others = Vec<[u8; 64]>;

/// One input for each row that the sequence uses. None of them is an input of the sequence, where 64 bytes start with a zero.
pub fn others(s: &Sequence) -> Res<Others> {
    let mut evm = s.evm().ctx.build_mainnet_with_inspector(Used::default());
    for tx in &s.txs { evm.inspect_tx_commit(tx.clone())?; }
    let mut left = evm.inspector.0;
    let inputs = (0u64..).map(|n| {
        let mut input = [0xff; 64];
        input[56..].copy_from_slice(&n.to_be_bytes());
        input
    });
    let mut found = Vec::with_capacity(left.len());
    for input in inputs {
        if left.is_empty() { break; }
        if left.remove(&row(&input)) { found.push(input); }
    }
    Ok(found)
}

/// Replace what a pass left in the table. Outside the timer.
pub fn forget(others: &Others) {
    for input in others { black_box(keccak256(input)); }
}

/// Counts what the table answers. It needs `--features stats`, a process of its own and a sequence that hashes, in SEQUENCE.
#[cfg(all(test, feature = "stats"))]
#[test]
fn a_pass_finds_no_hash_of_the_pass_before() {
    use alloy_primitives::utils::KECCAK_CACHE_STATS;
    start().unwrap();
    let s = Sequence::parse(&std::fs::read_to_string(std::env::var("SEQUENCE").unwrap()).unwrap()).unwrap();
    let pass = || {
        let (hits, misses) = (KECCAK_CACHE_STATS.hits(), KECCAK_CACHE_STATS.misses());
        let mut evm = s.evm();
        for tx in &s.txs { revm::ExecuteCommitEvm::transact_commit(&mut evm, tx.clone()).unwrap(); }
        (KECCAK_CACHE_STATS.hits() - hits, KECCAK_CACHE_STATS.misses() - misses)
    };
    let empty = pass();
    let others = others(&s).unwrap();
    let kept = pass();
    for _ in 0..3 {
        forget(&others);
        assert_eq!(pass(), empty);
    }
    println!("rows {}, (found, computed) on an empty table {empty:?}, on a kept one {kept:?}", others.len());
    assert!(kept.1 * 10 < empty.1, "the table does nothing");
}
