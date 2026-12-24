//! Times pinned REVM on one ordered synthetic Osaka sequence. Usage: revm-bench ITERATIONS < CASE.jsonl
//! See README.md for the input, the output and what the timer covers. Any fault exits nonzero with no stdout.
use revm::{
    Context, DatabaseRef, ExecuteCommitEvm, MainBuilder, MainContext, MainnetEvm,
    context::{BlockEnv, CfgEnv, ContextTr, Journal, TxEnv, result::ExecutionResult},
    database::{AccountState, CacheDB},
    database_interface::DBErrorMarker,
    primitives::{Address, B256, Bytes, TxKind, U256, hardfork::SpecId, hex},
    state::{AccountInfo, Bytecode},
};
use serde::{Deserialize, Deserializer, Serialize, de::{MapAccess, Visitor}};
use std::{
    collections::{BTreeMap, HashSet}, error::Error, fmt, hint::black_box,
    io::{Read, Write}, marker::PhantomData, time::{Duration, Instant},
};

type Res<T> = Result<T, Box<dyn Error>>;
const CHAIN_ID: u64 = 1;
const OSAKA_BLOB_UPDATE_FRACTION: u64 = 5_007_716; // EIP-7691, unchanged in Osaka
// REVM computes the blob price in wrapping u128. Every intermediate fits below this bound.
const MAX_EXCESS_BLOB_GAS: u64 = 250_000_000;

/// JSON object as pairs, so that repeated keys stay visible.
struct Pairs<T>(Vec<(String, T)>);
impl<'de, T: Deserialize<'de>> Deserialize<'de> for Pairs<T> {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        struct V<T>(PhantomData<T>);
        impl<'de, T: Deserialize<'de>> Visitor<'de> for V<T> {
            type Value = Pairs<T>;
            fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result { f.write_str("an object") }
            fn visit_map<A: MapAccess<'de>>(self, mut m: A) -> Result<Pairs<T>, A::Error> {
                let mut out = Vec::new();
                while let Some(pair) = m.next_entry()? { out.push(pair); }
                Ok(Pairs(out))
            }
        }
        d.deserialize_map(V(PhantomData))
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Line { id: String, fork: String, env: Env, pre: Pairs<PreAccount>, tx: Tx }

#[derive(Deserialize, PartialEq)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct Env {
    current_coinbase: String, current_gas_limit: String, current_number: String, current_timestamp: String,
    current_random: String, current_difficulty: String, current_base_fee: String, current_excess_blob_gas: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PreAccount { nonce: String, balance: String, code: String, storage: Pairs<String> }

#[derive(Deserialize)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct Tx {
    r#type: u8, sender: String, nonce: String, gas_limit: String, to: String, value: String, data: String,
    max_fee_per_gas: String, max_priority_fee_per_gas: String, access_list: Vec<serde_json::Value>,
}

fn bytes(name: &str, s: &str) -> Res<Bytes> {
    let digits = s.strip_prefix("0x").ok_or_else(|| format!("{name}: expected 0x"))?;
    Ok(hex::decode(digits).map_err(|e| format!("{name}: {e}"))?.into())
}
fn fixed<const N: usize>(name: &str, s: &str) -> Res<[u8; N]> {
    bytes(name, s)?[..].try_into().map_err(|_| format!("{name}: expected {N} bytes").into())
}
/// `0x` and 1 to 64 digits, as the prestate and environment write integers.
fn quantity(name: &str, s: &str) -> Res<U256> {
    match s.strip_prefix("0x") {
        Some(d) if (1..=64).contains(&d.len()) && d.bytes().all(|b| b.is_ascii_hexdigit()) => Ok(U256::from_str_radix(d, 16)?),
        _ => Err(format!("{name}: expected a hex quantity").into()),
    }
}
/// A transaction integer: big-endian bytes, where `0x` is zero.
fn integer(name: &str, s: &str) -> Res<U256> {
    U256::try_from_be_slice(&bytes(name, s)?).ok_or_else(|| format!("{name}: exceeds 256 bits").into())
}
fn narrow<T: TryFrom<U256>>(name: &str, v: U256) -> Res<T> { T::try_from(v).map_err(|_| format!("{name}: too large").into()) }

/// The empty database under the cache. The input has no block history, so BLOCKHASH is an error.
#[derive(Clone, Debug)]
struct NoHistory;
#[derive(Debug)]
struct MissingBlockHash(u64);
impl fmt::Display for MissingBlockHash {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result { write!(f, "hash of block {} is not in the input", self.0) }
}
impl Error for MissingBlockHash {}
impl DBErrorMarker for MissingBlockHash {}
impl DatabaseRef for NoHistory {
    type Error = MissingBlockHash;
    fn basic_ref(&self, _: Address) -> Result<Option<AccountInfo>, Self::Error> { Ok(None) }
    fn code_by_hash_ref(&self, _: B256) -> Result<Bytecode, Self::Error> { Ok(Bytecode::default()) }
    fn storage_ref(&self, _: Address, _: U256) -> Result<U256, Self::Error> { Ok(U256::ZERO) }
    fn block_hash_ref(&self, n: u64) -> Result<B256, Self::Error> { Err(MissingBlockHash(n)) }
}

type Db = CacheDB<NoHistory>;
type Evm = MainnetEvm<Context<BlockEnv, TxEnv, CfgEnv, Db, Journal<Db>, ()>>;

/// Everything the timed passes need, already parsed. Bytecode is analysed here, once.
struct Sequence { ids: Vec<String>, block: BlockEnv, pristine: Db, txs: Vec<TxEnv> }

impl Sequence {
    fn parse(input: &str) -> Res<Self> {
        let lines = input.lines().map(serde_json::from_str).collect::<Result<Vec<Line>, _>>()?;
        let first = lines.first().ok_or("no transactions")?;
        let (block, pristine) = (block(&first.env)?, database(&first.pre)?);
        let mut seen = HashSet::new();
        for (i, line) in lines.iter().enumerate() {
            if !seen.insert(&line.id) { return Err(format!("duplicate id {}", line.id).into()); }
            if line.fork != "Osaka" { return Err(format!("fork {} is not Osaka", line.fork).into()); }
            if line.env != first.env { return Err(format!("{}: env differs from the first line", line.id).into()); }
            if i > 0 && !line.pre.0.is_empty() { return Err(format!("{}: pre must be empty after the first line", line.id).into()); }
        }
        let txs = lines.iter().map(|l| transaction(&l.tx)).collect::<Res<_>>()?;
        Ok(Self { ids: lines.into_iter().map(|l| l.id).collect(), block, pristine, txs })
    }
    /// A fresh EVM on a copy of the prestate.
    fn evm(&self) -> Evm {
        Context::mainnet().with_db(self.pristine.clone())
            .with_cfg(CfgEnv::new_with_spec(SpecId::OSAKA).with_chain_id(CHAIN_ID))
            .with_block(self.block.clone()).build_mainnet()
    }
}

fn block(e: &Env) -> Res<BlockEnv> {
    if !quantity("currentDifficulty", &e.current_difficulty)?.is_zero() { return Err("currentDifficulty is not zero".into()); }
    let mut block = BlockEnv {
        number: quantity("currentNumber", &e.current_number)?,
        beneficiary: fixed("currentCoinbase", &e.current_coinbase)?.into(),
        timestamp: quantity("currentTimestamp", &e.current_timestamp)?,
        gas_limit: narrow("currentGasLimit", quantity("currentGasLimit", &e.current_gas_limit)?)?,
        basefee: narrow("currentBaseFee", quantity("currentBaseFee", &e.current_base_fee)?)?,
        difficulty: U256::ZERO,
        prevrandao: Some(quantity("currentRandom", &e.current_random)?.into()),
        ..Default::default()
    };
    let excess = narrow("currentExcessBlobGas", quantity("currentExcessBlobGas", &e.current_excess_blob_gas)?)?;
    if excess > MAX_EXCESS_BLOB_GAS { return Err("currentExcessBlobGas: exceeds REVM's exact price range".into()); }
    block.set_blob_excess_gas_and_price(excess, OSAKA_BLOB_UPDATE_FRACTION);
    Ok(block)
}

fn database(pre: &Pairs<PreAccount>) -> Res<Db> {
    let mut db = CacheDB::new(NoHistory);
    for (key, p) in &pre.0 {
        let a = Address::from(fixed("pre address", key)?);
        if db.cache.accounts.contains_key(&a) { return Err(format!("duplicate account {a}").into()); }
        let code = Bytecode::new_raw_checked(bytes("code", &p.code)?)?;
        db.insert_account_info(a, AccountInfo {
            nonce: narrow("nonce", quantity("nonce", &p.nonce)?)?, balance: quantity("balance", &p.balance)?,
            ..AccountInfo::from_bytecode(code)
        });
        let slots = &mut db.load_account(a)?.storage;
        for (k, v) in &p.storage.0 {
            if slots.insert(quantity("storage key", k)?, quantity("storage value", v)?).is_some() {
                return Err(format!("duplicate storage key {k} in {a}").into());
            }
        }
    }
    Ok(db)
}

fn transaction(t: &Tx) -> Res<TxEnv> {
    if t.r#type != 0 { return Err(format!("type {} is not legacy", t.r#type).into()); }
    if !t.access_list.is_empty() { return Err("accessList must be empty".into()); }
    let price = integer("maxFeePerGas", &t.max_fee_per_gas)?;
    if price != integer("maxPriorityFeePerGas", &t.max_priority_fee_per_gas)? { return Err("a legacy transaction needs equal fees".into()); }
    Ok(TxEnv {
        tx_type: 0,
        caller: fixed("sender", &t.sender)?.into(),
        gas_limit: narrow("gasLimit", integer("gasLimit", &t.gas_limit)?)?,
        gas_price: narrow("maxFeePerGas", price)?,
        kind: TxKind::Call(fixed("to", &t.to)?.into()),
        value: integer("value", &t.value)?,
        data: bytes("data", &t.data)?,
        nonce: narrow("nonce", integer("nonce", &t.nonce)?)?,
        chain_id: Some(CHAIN_ID),
        ..Default::default()
    })
}

/// The reply of `bevm.tx_accepted`, field for field.
#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct Reply<'a> { id: &'a str, status: &'a str, output: String, gas_used: u64, success: bool, logs: Vec<LogReply>, post: Post }
#[derive(Serialize)]
struct LogReply { address: String, topics: Vec<String>, data: String }
type Post = BTreeMap<String, PostAccount>;
#[derive(Serialize, PartialEq)]
struct PostAccount { nonce: String, balance: String, code: String, storage: BTreeMap<String, String> }

fn hexed(b: impl AsRef<[u8]>) -> String { hex::encode_prefixed(b) }
/// Minimal whole bytes. Zero is `0x00`.
fn number(v: U256) -> String { hexed(&v.to_be_bytes::<32>()[(32 - v.byte_len()).min(31)..]) }

/// Every present account with its non-zero slots.
fn post(db: &Db) -> Post {
    db.cache.accounts.iter()
        // CacheDB keeps touched empty accounts, which EIP-161 removes. An untouched one stays present.
        .filter(|(_, a)| match a.account_state {
            AccountState::NotExisting => false,
            AccountState::None => true,
            _ => !a.info.is_empty(),
        })
        .map(|(address, a)| (hexed(address), PostAccount {
            nonce: number(U256::from(a.info.nonce)),
            balance: number(a.info.balance),
            code: hexed(db.cache.contracts[&a.info.code_hash].original_byte_slice()),
            storage: a.storage.iter().filter(|(_, v)| !v.is_zero())
                .map(|(k, v)| (hexed(k.to_be_bytes::<32>()), number(*v))).collect(),
        })).collect()
}

fn reply<'a>(id: &'a str, r: &ExecutionResult, post: Post) -> Reply<'a> {
    Reply {
        id, status: "accepted", output: hexed(r.output().cloned().unwrap_or_default()), gas_used: r.tx_gas_used(), success: true,
        logs: r.logs().iter().map(|l| LogReply { address: hexed(l.address),
            topics: l.data.topics().iter().map(hexed).collect(), data: hexed(&l.data.data) }).collect(),
        post,
    }
}

/// The untimed pass: every reply and result, and the last state.
fn reference(s: &Sequence, out: &mut Vec<u8>) -> Res<(Vec<ExecutionResult>, Post)> {
    let mut evm = s.evm();
    let (mut results, mut used) = (Vec::new(), 0u64);
    for (id, tx) in s.ids.iter().zip(&s.txs) {
        // REVM checks one transaction against the block limit. The sum is the block executor's job.
        if tx.gas_limit > s.block.gas_limit - used { return Err(format!("{id}: exceeds the remaining block gas").into()); }
        let r = evm.transact_commit(tx.clone()).map_err(|e| format!("{id}: {e}"))?;
        if !r.is_success() { return Err(format!("{id}: not successful: {r:?}").into()); }
        used += r.tx_gas_used();
        serde_json::to_writer(&mut *out, &reply(id, &r, post(evm.ctx.db())))?;
        out.push(b'\n');
        results.push(r);
    }
    Ok((results, post(evm.ctx.db())))
}

/// One timed pass on a fresh EVM. Setup, comparison and drops are outside the timer.
fn timed(s: &Sequence, want: &[ExecutionResult]) -> Res<(Duration, Evm)> {
    let mut evm = s.evm();
    let txs = s.txs.clone();
    let mut results = Vec::with_capacity(txs.len());
    let start = Instant::now();
    for tx in black_box(txs) { results.push(evm.transact_commit(tx)); }
    black_box((&results, &evm));
    let elapsed = start.elapsed();
    for ((id, got), want) in s.ids.iter().zip(results).zip(want) {
        if got.map_err(|e| format!("{id}: {e}"))? != *want { return Err(format!("{id}: a timed result differs from the reference").into()); }
    }
    Ok((elapsed, evm))
}

fn main() -> Res<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let [iterations] = &args[..] else { return Err("usage: revm-bench ITERATIONS < CASE.jsonl".into()) };
    let iterations: u64 = iterations.parse()?;
    if iterations == 0 { return Err("ITERATIONS must be positive".into()); }
    let mut input = String::new();
    std::io::stdin().read_to_string(&mut input)?;
    let sequence = Sequence::parse(&input)?;

    let mut out = Vec::new();
    let (want, last) = reference(&sequence, &mut out)?;
    let mut elapsed = Duration::ZERO;
    for i in 0..iterations {
        let (time, evm) = timed(&sequence, &want)?;
        elapsed += time;
        if i + 1 == iterations && post(evm.ctx.db()) != last { return Err("the last timed state differs from the reference".into()); }
    }
    let gas: u64 = want.iter().map(ExecutionResult::tx_gas_used).sum();
    writeln!(out, "{{\"elapsedNs\":{},\"iterations\":{iterations},\"gasUsed\":{gas}}}", elapsed.as_nanos())?;
    std::io::stdout().write_all(&out)?;
    Ok(())
}
