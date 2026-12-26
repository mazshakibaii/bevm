//! Runs a whole Osaka block with REVM. RULE.md says what is timed, and README.md how the two sides differ.
//!
//! `revm-blocks check < CASE.json` prints the result of every block, each on the starting state.
//! `revm-blocks whole N < CASE.json` times the first block N times. `rootless` leaves out the state root.
use alloy_consensus::{
    Block, EMPTY_OMMER_ROOT_HASH, Header, ReceiptEnvelope, Transaction, TrieAccount, TxEnvelope, TxReceipt,
    proofs::{calculate_receipt_root, calculate_transaction_root, calculate_withdrawals_root},
    transaction::SignerRecoverable,
};
use alloy_eips::{
    eip1559::BaseFeeParams, eip2718::Encodable2718, eip6110::MAINNET_DEPOSIT_CONTRACT_ADDRESS, eip7685::Requests, eip7840::BlobParams,
};
use alloy_evm::{
    EvmEnv, EvmFactory,
    block::BlockExecutor,
    eth::{EthBlockExecutionCtx, EthBlockExecutor, EthEvmFactory, receipt_builder::AlloyReceiptBuilder, spec::EthExecutorSpec},
};
use alloy_hardforks::{EthereumHardfork, EthereumHardforks, ForkCondition};
use alloy_primitives::{Address, B256, Bloom, Bytes, U256, hex, keccak256, utils::init_keccak_cache};
use alloy_trie::root::{state_root_unhashed, storage_root_unhashed};
use revm::{
    database::{AccountState, InMemoryDB},
    state::{AccountInfo, Bytecode},
};
use serde::{Deserialize, Serialize};
use std::{
    borrow::Cow, collections::BTreeMap, error::Error, hint::black_box, io::{Read, Write},
    time::{Duration, Instant},
};

#[global_allocator]
static ALLOCATOR: tikv_jemallocator::Jemalloc = tikv_jemallocator::Jemalloc;

type Res<T> = Result<T, Box<dyn Error>>;
const CHAIN_ID: u64 = 1;
/// EIP-7934.
const MAX_BLOCK_SIZE: usize = 8_388_608;
const GAS_PER_BLOB: u64 = 131_072;
/// Entries in the table of recent hashes, which is the default. Each is 128 bytes.
const KNOWN_HASHES: usize = 1 << 17;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Case { id: String, parent: Bytes, pre: BTreeMap<Address, Account>, blocks: Vec<Bytes> }

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Account { nonce: U256, balance: U256, code: Bytes, storage: BTreeMap<B256, U256> }

/// A chain with the rules of Osaka from its first block on.
#[derive(Clone)]
struct Osaka;
impl EthereumHardforks for Osaka {
    fn ethereum_fork_activation(&self, fork: EthereumHardfork) -> ForkCondition {
        match fork {
            EthereumHardfork::Dao => ForkCondition::Never,
            EthereumHardfork::Paris => ForkCondition::TTD { activation_block_number: 0, fork_block: Some(0), total_difficulty: U256::ZERO },
            f if f < EthereumHardfork::Paris => ForkCondition::Block(0),
            f if f <= EthereumHardfork::Osaka => ForkCondition::Timestamp(0),
            _ => ForkCondition::Never,
        }
    }
}
impl EthExecutorSpec for Osaka {
    fn deposit_contract_address(&self) -> Option<Address> { Some(MAINNET_DEPOSIT_CONTRACT_ADDRESS) }
}

/// What a valid block gave. Every value in its header has been compared.
struct Outcome { block: Block<TxEnvelope>, hash: B256, receipts: Vec<ReceiptEnvelope>, requests: Requests }

fn equal<T: PartialEq>(got: T, want: T, name: &str) -> Res<()> { if got == want { Ok(()) } else { Err(name.into()) } }

/// The rules for a header that follows `parent`. Reth has them in a crate that it does not publish.
fn check_header(h: &Header, parent: &Header, parent_hash: B256, blobs: BlobParams) -> Res<()> {
    let fields = h.withdrawals_root.is_some() && h.blob_gas_used.is_some() && h.excess_blob_gas.is_some()
        && h.parent_beacon_block_root.is_some() && h.requests_hash.is_some() && h.block_access_list_hash.is_none() && h.slot_number.is_none();
    equal(fields, true, "INCORRECT_BLOCK_FORMAT")?;
    equal(h.excess_blob_gas, parent.next_block_excess_blob_gas(blobs), "INCORRECT_EXCESS_BLOB_GAS")?;
    equal(h.gas_used <= h.gas_limit, true, "INVALID_GAS_USED_ABOVE_LIMIT")?;
    equal(h.gas_limit.abs_diff(parent.gas_limit) < parent.gas_limit / 1024 && h.gas_limit >= 5000, true, "INVALID_GASLIMIT")?;
    equal(h.base_fee_per_gas, parent.next_block_base_fee(BaseFeeParams::ethereum()), "INVALID_BASEFEE_PER_GAS")?;
    equal(h.timestamp > parent.timestamp, true, "INVALID_BLOCK_TIMESTAMP_OLDER_THAN_PARENT")?;
    equal(Some(h.number), parent.number.checked_add(1), "INVALID_BLOCK_NUMBER")?;
    equal(h.extra_data.len() <= 32, true, "EXTRA_DATA_TOO_BIG")?;
    equal(h.difficulty, U256::ZERO, "IMPORT_IMPOSSIBLE_DIFFICULTY_OVER_PARIS")?;
    equal(h.nonce.is_zero(), true, "IMPORT_IMPOSSIBLE_PARIS_WRONG_POW")?;
    equal(h.ommers_hash, EMPTY_OMMER_ROOT_HASH, "IMPORT_IMPOSSIBLE_UNCLES_OVER_PARIS")?;
    equal(h.parent_hash, parent_hash, "UNKNOWN_PARENT")
}

/// Everything from the bytes of a block to the comparison with its header. `db` holds the state after the parent and then the one
/// after the block. After an error it is of no use.
fn run(raw: &[u8], parent: &[u8], spec: &Osaka, db: &mut InMemoryDB, with_root: bool) -> Res<Outcome> {
    equal(raw.len() <= MAX_BLOCK_SIZE, true, "RLP_BLOCK_LIMIT_EXCEEDED")?;
    let block: Block<TxEnvelope> = alloy_rlp::decode_exact(raw).map_err(|e| format!("RLP_STRUCTURES_ENCODING: {e}"))?;
    let (hash, parent_hash) = (block.header.hash_slow(), keccak256(parent));
    let parent: Header = alloy_rlp::decode_exact(parent)?;
    let (h, body) = (&block.header, &block.body);
    let blobs = BlobParams::osaka();
    check_header(h, &parent, parent_hash, blobs)?;
    equal(body.ommers.is_empty(), true, "IMPORT_IMPOSSIBLE_UNCLES_OVER_PARIS")?;
    let withdrawals = body.withdrawals.as_ref().ok_or("INCORRECT_BLOCK_FORMAT")?;
    let blob_gas: u64 = body.transactions.iter().filter_map(|tx| tx.blob_gas_used()).sum();
    equal(blob_gas <= blobs.max_blob_count * GAS_PER_BLOB, true, "TYPE_3_TX_MAX_BLOB_GAS_ALLOWANCE_EXCEEDED")?;
    equal(body.transactions.iter().any(|tx| matches!(tx, TxEnvelope::Eip4844(t) if t.tx().sidecar().is_some())), false, "RLP_STRUCTURES_ENCODING")?;

    let env = EvmEnv::for_eth_block(h, spec, CHAIN_ID, Some(blobs));
    let context = EthBlockExecutionCtx {
        parent_hash,
        parent_beacon_block_root: h.parent_beacon_block_root,
        ommers: &[],
        withdrawals: Some(Cow::Borrowed(withdrawals.as_slice())),
        extra_data: h.extra_data.clone(),
        tx_count_hint: Some(body.transactions.len()),
        slot_number: None,
    };
    let evm = EthEvmFactory::default().create_evm(&mut *db, env);
    let mut executor = EthBlockExecutor::new(evm, context, spec, AlloyReceiptBuilder::default());
    executor.apply_pre_execution_changes()?;
    for tx in &body.transactions {
        let signed = tx.try_to_recovered_ref().map_err(|e| format!("INVALID_SIGNATURE_VRS: {e}"))?;
        executor.execute_transaction(signed)?;
    }
    let (_, done) = executor.finish()?;

    equal(done.gas_used, h.gas_used, "INVALID_GAS_USED")?;
    equal(calculate_transaction_root(&body.transactions), h.transactions_root, "INVALID_TRANSACTIONS_ROOT")?;
    equal(calculate_receipt_root(&done.receipts), h.receipts_root, "INVALID_RECEIPTS_ROOT")?;
    let bloom = done.receipts.iter().fold(Bloom::ZERO, |all, r| all | r.bloom());
    equal(bloom, h.logs_bloom, "INVALID_LOG_BLOOM")?;
    equal(Some(calculate_withdrawals_root(withdrawals)), h.withdrawals_root, "INVALID_WITHDRAWALS_ROOT")?;
    equal(Some(done.blob_gas_used), h.blob_gas_used, "INCORRECT_BLOB_GAS_USED")?;
    equal(Some(done.requests.requests_hash()), h.requests_hash, "INVALID_REQUESTS")?;
    if with_root { equal(state_root(db), h.state_root, "INVALID_STATE_ROOT")?; }
    Ok(Outcome { hash, receipts: done.receipts, requests: done.requests, block })
}

/// The accounts that exist. `CacheDB` keeps touched ones that are empty, which EIP-161 removes.
fn present(db: &InMemoryDB) -> impl Iterator<Item = (&Address, &revm::database::DbAccount)> {
    db.cache.accounts.iter().filter(|(_, a)| a.account_state != AccountState::NotExisting && !a.info.is_empty())
}

/// The root of all accounts and their storage, built again from every one of them, as BEVM does.
fn state_root(db: &InMemoryDB) -> B256 {
    state_root_unhashed(present(db).map(|(at, a)| {
        let slots = a.storage.iter().filter(|(_, v)| !v.is_zero()).map(|(k, v)| (B256::from(*k), *v));
        (*at, TrieAccount { nonce: a.info.nonce, balance: a.info.balance, storage_root: storage_root_unhashed(slots), code_hash: a.info.code_hash })
    }))
}

/// Bytecode is analysed here, once for each process.
fn database(pre: &BTreeMap<Address, Account>) -> Res<InMemoryDB> {
    let mut db = InMemoryDB::default();
    for (at, a) in pre {
        let code = Bytecode::new_raw_checked(a.code.clone())?;
        db.insert_account_info(*at, AccountInfo { nonce: a.nonce.try_into()?, balance: a.balance, ..AccountInfo::from_bytecode(code) });
        let slots = &mut db.load_account(*at)?.storage;
        slots.extend(a.storage.iter().map(|(k, v)| (U256::from_be_bytes(k.0), *v)));
    }
    Ok(db)
}

/// Between two blocks a node does other work, and it never runs the same block twice. So this replaces what the process-wide table of
/// recent hashes knows, all but about 1 in 50 entries. Without it, every block after the first would find all of its hashes there.
/// It also writes 16 MiB, and the BEVM program hashes and writes as much, so both start a block with cold processor caches.
fn forget(round: u64) {
    for n in 0..4 * KNOWN_HASHES as u64 { black_box(keccak256([round.to_be_bytes(), n.to_be_bytes()].concat())); }
}

fn post(db: &InMemoryDB) -> BTreeMap<Address, Account> {
    present(db).map(|(at, a)| (*at, Account {
        nonce: U256::from(a.info.nonce),
        balance: a.info.balance,
        code: db.cache.contracts[&a.info.code_hash].original_bytes(),
        storage: a.storage.iter().filter(|(_, v)| !v.is_zero()).map(|(k, v)| (B256::from(*k), *v)).collect(),
    })).collect()
}

fn check(case: &Case, spec: &Osaka, start: &InMemoryDB) -> Vec<serde_json::Value> {
    case.blocks.iter().map(|raw| {
        let mut db = start.clone();
        match run(raw, &case.parent, spec, &mut db, true) {
            Ok(done) => serde_json::json!({
                "status": "accepted",
                "hash": done.hash,
                "gasUsed": done.block.header.gas_used,
                "stateRoot": state_root(&db),
                "receiptsRoot": calculate_receipt_root(&done.receipts),
                "receipts": done.receipts.iter().map(|r| hex::encode_prefixed(r.encoded_2718())).collect::<Vec<_>>(),
                "requests": done.requests.iter().collect::<Vec<_>>(),
                "post": post(&db),
            }),
            Err(why) => serde_json::json!({ "status": "refused", "why": why.to_string() }),
        }
    }).collect()
}

/// The time of `rounds` blocks after one that is not timed. `run` compares each result with the header. `forget`, copying the state,
/// checking the last root of `rootless` and freeing are outside the timer.
fn time(case: &Case, spec: &Osaka, start: &InMemoryDB, rounds: u64, with_root: bool) -> Res<serde_json::Value> {
    let raw = &case.blocks[0];
    let want = run(raw, &case.parent, spec, &mut start.clone(), true)?;
    let mut elapsed = Duration::ZERO;
    for round in 0..rounds {
        forget(round);
        let mut db = start.clone();
        let clock = Instant::now();
        let got = black_box(run(black_box(raw), &case.parent, spec, &mut db, with_root));
        elapsed += clock.elapsed();
        got?;
        if round + 1 == rounds { equal(state_root(&db), want.block.header.state_root, "the last state differs")?; }
    }
    Ok(serde_json::json!({ "elapsedNs": elapsed.as_nanos() as u64, "iterations": rounds, "gasUsed": want.block.header.gas_used, "hash": want.hash }))
}

fn main() -> Res<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    let mut input = String::new();
    std::io::stdin().read_to_string(&mut input)?;
    let case: Case = serde_json::from_str(&input)?;
    if case.blocks.is_empty() { return Err(format!("{} has no block", case.id).into()); }
    equal(init_keccak_cache(KNOWN_HASHES), true, "the table of hashes was in use")?;
    let (spec, start) = (Osaka, database(&case.pre)?);
    let reply = match args[..] {
        ["check"] => serde_json::json!({ "id": case.id, "blocks": check(&case, &spec, &start) }),
        ["whole", n] => time(&case, &spec, &start, n.parse::<std::num::NonZeroU64>()?.get(), true)?,
        ["rootless", n] => time(&case, &spec, &start, n.parse::<std::num::NonZeroU64>()?.get(), false)?,
        _ => return Err("usage: revm-blocks check | whole N | rootless N < CASE.json".into()),
    };
    writeln!(std::io::stdout(), "{reply}")?;
    Ok(())
}

#[cfg(all(test, feature = "stats"))]
#[test]
fn a_new_round_knows_no_hash_of_the_last_one() {
    use alloy_primitives::utils::KECCAK_CACHE_STATS;
    assert!(init_keccak_cache(KNOWN_HASHES));
    let block = || (0..1000u64).for_each(|n| { black_box(keccak256(n.to_be_bytes())); });
    block();
    let before = KECCAK_CACHE_STATS.hits();
    block();
    assert!(KECCAK_CACHE_STATS.hits() - before > 950, "the table does nothing");
    forget(0);
    let before = KECCAK_CACHE_STATS.hits();
    block();
    assert!(KECCAK_CACHE_STATS.hits() - before < 40);
}
