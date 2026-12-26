//! JSONL adapter over pinned REVM: one signed transaction on one allocation per line.
//! See README.md for the exact fields. A malformed input or a host limit is never `invalid`.
use alloy_consensus::{
    EthereumTxEnvelope, Transaction, TxEip4844, TxLegacy,
    transaction::{RlpEcdsaDecodableTx, SignerRecoverable},
};
use alloy_eips::eip2718::{Decodable2718, Eip2718Error, Encodable2718};
use revm::{
    Context, Database, DatabaseCommit, ExecuteEvm, MainBuilder, MainContext,
    context::{BlockEnv, CfgEnv, TxEnv, either::Either, result::EVMError},
    context_interface::block::BlobExcessGasAndPrice,
    database_interface::DBErrorMarker,
    primitives::{Address, AddressMap, B256, Bytes, U256, hardfork::SpecId, hex},
    state::{Account, AccountInfo, Bytecode},
};
use serde::{Deserialize, Deserializer, de::{MapAccess, Visitor}};
use serde_json::{Value, json};
use std::{collections::BTreeMap, fmt, io::{BufRead, Write}, marker::PhantomData, panic};

const CHAIN_ID: u64 = 1;

/// The forks that the pinned EELS release names. ConstantinopleFix is Petersburg.
const FORKS: [(&str, SpecId); 15] = [
    ("Frontier", SpecId::FRONTIER), ("Homestead", SpecId::HOMESTEAD), ("TangerineWhistle", SpecId::TANGERINE),
    ("SpuriousDragon", SpecId::SPURIOUS_DRAGON), ("Byzantium", SpecId::BYZANTIUM), ("ConstantinopleFix", SpecId::PETERSBURG),
    ("Istanbul", SpecId::ISTANBUL), ("Berlin", SpecId::BERLIN), ("London", SpecId::LONDON), ("Paris", SpecId::MERGE),
    ("Shanghai", SpecId::SHANGHAI), ("Cancun", SpecId::CANCUN), ("Prague", SpecId::PRAGUE), ("Osaka", SpecId::OSAKA),
    ("Amsterdam", SpecId::AMSTERDAM),
];

/// Most blobs in a transaction, blob update fraction and most excess blob gas, from Cancun on.
/// REVM computes the blob price in wrapping u128. Every intermediate fits up to that excess.
fn blob_rules(spec: SpecId) -> (u64, u64, u64) {
    match spec {
        SpecId::AMSTERDAM => (6, 11_684_671, 250_000_000), // EIP-8135, unchanged in Amsterdam
        SpecId::OSAKA => (6, 5_007_716, 250_000_000), // EIP-7594, and Prague's fraction
        SpecId::PRAGUE => (9, 5_007_716, 250_000_000), // EIP-7691, a limit for the block
        _ => (6, 3_338_477, 190_000_000), // EIP-4844, a limit for the block
    }
}

/// Why a case has no accepted result.
enum Stop { Invalid(String), Unsupported(String), Error(String) }
type Res<T> = Result<T, Stop>;
fn error<T>(s: impl Into<String>) -> Res<T> { Err(Stop::Error(s.into())) }
fn unsupported<T>(s: impl Into<String>) -> Res<T> { Err(Stop::Unsupported(s.into())) }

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
struct Identity { id: String }

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Case { #[serde(rename = "id")] _id: String, fork: String, env: Env, pre: Pairs<PreAccount>, txbytes: String }

#[derive(Deserialize)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct Env {
    current_coinbase: String, current_gas_limit: String, current_number: String, current_timestamp: String,
    current_difficulty: String,
    #[serde(default, deserialize_with = "present")]
    current_base_fee: Option<String>,
    #[serde(default, deserialize_with = "present")]
    current_random: Option<String>,
    #[serde(default, deserialize_with = "present")]
    current_excess_blob_gas: Option<String>,
    #[serde(default, deserialize_with = "present")]
    slot_number: Option<String>,
}

/// The field may be absent, but not null.
fn present<'de, D: Deserializer<'de>>(d: D) -> Result<Option<String>, D::Error> { String::deserialize(d).map(Some) }

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PreAccount { nonce: String, balance: String, code: String, storage: Pairs<String> }

fn digits<'a>(name: &str, s: &'a str) -> Res<&'a str> {
    match s.strip_prefix("0x") {
        Some(d) if d.bytes().all(|b| b.is_ascii_hexdigit()) => Ok(d),
        _ => error(format!("{name}: expected 0x-prefixed hex")),
    }
}
fn quantity(name: &str, s: &str) -> Res<U256> {
    match digits(name, s)? {
        "" => error(format!("{name}: empty quantity")),
        d => U256::from_str_radix(d, 16).or_else(|_| unsupported(format!("{name}: exceeds 256 bits"))),
    }
}
fn quantity64(name: &str, s: &str) -> Res<u64> {
    quantity(name, s)?.try_into().or_else(|_| unsupported(format!("{name}: exceeds 64 bits")))
}
fn bytes(name: &str, s: &str) -> Res<Bytes> {
    hex::decode(digits(name, s)?).map(Bytes::from).or_else(|_| error(format!("{name}: odd-length hex")))
}
fn address(name: &str, s: &str) -> Res<Address> {
    let b = bytes(name, s)?;
    if b.len() != 20 { return error(format!("{name}: expected 20 bytes")); }
    Ok(Address::from_slice(&b))
}

struct Stored { info: AccountInfo, storage: BTreeMap<U256, U256> }

/// The complete allocation. REVM's CacheDB cannot say which untouched accounts exist.
struct Alloc(BTreeMap<Address, Stored>);

#[derive(Debug)]
struct MissingBlockHash(u64);
impl fmt::Display for MissingBlockHash {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result { write!(f, "hash of block {} is not in the input", self.0) }
}
impl std::error::Error for MissingBlockHash {}
impl DBErrorMarker for MissingBlockHash {}

impl Database for Alloc {
    type Error = MissingBlockHash;
    fn basic(&mut self, a: Address) -> Result<Option<AccountInfo>, Self::Error> { Ok(self.0.get(&a).map(|s| s.info.clone())) }
    fn code_by_hash(&mut self, _: B256) -> Result<Bytecode, Self::Error> { unreachable!("basic always supplies code") }
    fn storage(&mut self, a: Address, k: U256) -> Result<U256, Self::Error> {
        Ok(self.0.get(&a).and_then(|s| s.storage.get(&k)).copied().unwrap_or_default())
    }
    fn block_hash(&mut self, n: u64) -> Result<B256, Self::Error> { Err(MissingBlockHash(n)) }
}

impl DatabaseCommit for Alloc {
    fn commit(&mut self, changes: AddressMap<Account>) {
        for (address, account) in changes {
            if !account.is_touched() { continue; }
            // EIP-161 removes touched empty accounts. Before it, REVM marks those that must stay as created or untouched.
            // EIP-6780 limits self-destruction to new accounts.
            if account.is_selfdestructed() || account.is_empty() && !account.is_created() { self.0.remove(&address); continue; }
            let old = self.0.remove(&address);
            let mut info = account.info.clone();
            if info.code.is_none() {
                info.code = Some(match &old {
                    _ if info.is_empty_code_hash() => Bytecode::default(),
                    Some(o) if o.info.code_hash == info.code_hash => o.info.code.clone().unwrap(),
                    _ => panic!("REVM committed a code hash without its code"),
                });
            }
            let mut storage = old.filter(|_| !account.is_created()).map(|o| o.storage).unwrap_or_default();
            for (key, slot) in &account.storage {
                if slot.present_value.is_zero() { storage.remove(key); } else { storage.insert(*key, slot.present_value); }
            }
            self.0.insert(address, Stored { info, storage });
        }
    }
}

impl Alloc {
    fn parse(pre: Pairs<PreAccount>) -> Res<Self> {
        let mut out = BTreeMap::new();
        for (key, p) in pre.0 {
            let a = address("pre address", &key)?;
            let code = Bytecode::new_raw_checked(bytes("code", &p.code)?)
                .or_else(|e| unsupported(format!("code of {a}: {e}")))?;
            let info = AccountInfo { nonce: quantity64("nonce", &p.nonce)?, balance: quantity("balance", &p.balance)?,
                ..AccountInfo::from_bytecode(code) };
            let mut storage = BTreeMap::new();
            for (k, v) in p.storage.0 {
                if storage.insert(quantity("storage key", &k)?, quantity("storage value", &v)?).is_some() {
                    return error(format!("duplicate storage key {k} in {a}"));
                }
            }
            storage.retain(|_, v| !v.is_zero()); // a zero slot is an absent slot
            if out.insert(a, Stored { info, storage }).is_some() { return error(format!("duplicate account {a}")); }
        }
        Ok(Self(out))
    }
    fn json(&self) -> Value {
        self.0.iter().map(|(a, s)| (hexed(a), json!({
            "nonce": number(U256::from(s.info.nonce)), "balance": number(s.info.balance),
            "code": hexed(s.info.code.as_ref().unwrap().original_byte_slice()),
            "storage": s.storage.iter().map(|(k, v)| (number(*k), json!(number(*v)))).collect::<serde_json::Map<_, _>>(),
        }))).collect::<serde_json::Map<_, _>>().into()
    }
}

/// Lowercase without checksum casing, unlike `Address`'s own Display.
fn hexed(b: impl AsRef<[u8]>) -> String { hex::encode_prefixed(b) }
/// Minimal whole bytes and at least one, as EELS writes quantities.
fn number(v: U256) -> String { hexed(&v.to_be_bytes::<32>()[(32 - v.byte_len()).min(31)..]) }

/// Check the form of every field, whatever the fork.
fn block(e: &Env) -> Res<BlockEnv> {
    let number = |name, field: &Option<String>| quantity64(name, field.as_deref().unwrap_or("0x0"));
    let random = e.current_random.as_ref().map(|r| bytes("currentRandom", r)).transpose()?;
    if random.as_ref().is_some_and(|r| r.len() != 32) { return error("currentRandom: expected 32 bytes"); }
    Ok(BlockEnv {
        number: quantity("currentNumber", &e.current_number)?,
        beneficiary: address("currentCoinbase", &e.current_coinbase)?,
        timestamp: quantity("currentTimestamp", &e.current_timestamp)?,
        gas_limit: quantity64("currentGasLimit", &e.current_gas_limit)?,
        basefee: number("currentBaseFee", &e.current_base_fee)?,
        difficulty: quantity("currentDifficulty", &e.current_difficulty)?,
        prevrandao: random.map(|r| B256::from_slice(&r)),
        blob_excess_gas_and_price: e.current_excess_blob_gas.is_some()
            .then(|| number("currentExcessBlobGas", &e.current_excess_blob_gas)).transpose()?
            .map(|excess_blob_gas| BlobExcessGasAndPrice { excess_blob_gas, blob_gasprice: 0 }), // priced by the fork
        slot_num: number("slotNumber", &e.slot_number)?,
        ..Default::default()
    })
}

/// Refuse a field that the fork lacks and the absence of one that it has, then price blobs.
fn check_fork(fork: &str, spec: SpecId, e: &Env, block: &mut BlockEnv) -> Res<()> {
    for (name, field, since) in [("currentBaseFee", &e.current_base_fee, SpecId::LONDON), ("currentRandom", &e.current_random, SpecId::MERGE),
        ("currentExcessBlobGas", &e.current_excess_blob_gas, SpecId::CANCUN), ("slotNumber", &e.slot_number, SpecId::AMSTERDAM)] {
        let has = spec.is_enabled_in(since);
        if field.is_some() != has { return error(format!("{name}: {fork} {}", if has { "needs it" } else { "has none" })); }
    }
    if spec.is_enabled_in(SpecId::MERGE) && !block.difficulty.is_zero() { return unsupported("non-zero difficulty after the merge"); }
    if let Some(blob) = block.blob_excess_gas_and_price {
        let (_, fraction, most) = blob_rules(spec);
        if blob.excess_blob_gas > most { return unsupported("currentExcessBlobGas: exceeds REVM's exact price range"); }
        block.set_blob_excess_gas_and_price(blob.excess_blob_gas, fraction);
    }
    Ok(())
}

fn transaction(raw: &[u8], spec: SpecId) -> Res<TxEnv> {
    // For legacy bytes the envelope masks every cause as an unexpected type, so decode those directly.
    let mut rest = raw;
    let decoded = if raw.first().is_some_and(|b| *b >= 0xc0) {
        TxLegacy::rlp_decode_signed(&mut rest).map(EthereumTxEnvelope::Legacy).map_err(Eip2718Error::from)
    } else {
        EthereumTxEnvelope::<TxEip4844>::decode_2718(&mut rest)
    };
    let tx = decoded.map_err(|e| match e {
        // The backend's integers are narrower than the protocol's, so this is not a verdict.
        Eip2718Error::RlpError(alloy_rlp::Error::Overflow) => Stop::Unsupported(format!("transaction decode: {e}")),
        _ => Stop::Invalid(format!("transaction decode: {e}")),
    })?;
    if !rest.is_empty() || tx.encoded_2718() != raw { return Err(Stop::Invalid("transaction decode: trailing or non-canonical bytes".into())); }
    // REVM takes a recovered sender, so the fork's signature rules belong here.
    if tx.is_legacy() && tx.chain_id().is_some() && !spec.is_enabled_in(SpecId::SPURIOUS_DRAGON) {
        return Err(Stop::Invalid("signature: chain ID before EIP-155".into()));
    }
    let sender = if spec.is_enabled_in(SpecId::HOMESTEAD) { tx.recover_signer() } else { tx.recover_signer_unchecked() }; // EIP-2
    Ok(TxEnv {
        tx_type: tx.tx_type() as u8,
        caller: sender.map_err(|e| Stop::Invalid(format!("signature: {e}")))?,
        gas_limit: tx.gas_limit(),
        gas_price: tx.max_fee_per_gas(),
        kind: tx.kind(),
        value: tx.value(),
        data: tx.input().clone(),
        nonce: tx.nonce(),
        chain_id: tx.chain_id(),
        access_list: tx.access_list().cloned().unwrap_or_default(),
        gas_priority_fee: tx.max_priority_fee_per_gas(),
        blob_hashes: tx.blob_versioned_hashes().unwrap_or_default().to_vec(),
        max_fee_per_blob_gas: tx.max_fee_per_blob_gas().unwrap_or_default(),
        authorization_list: tx.authorization_list().unwrap_or_default().iter().cloned().map(Either::Left).collect(),
    })
}

fn execute(line: &str) -> Res<Value> {
    let case: Case = serde_json::from_str(line).or_else(|e| error(format!("input: {e}")))?;
    // Check the whole input first, so that a fault cannot hide behind a rejection.
    let raw = bytes("txbytes", &case.txbytes)?;
    let mut state = Alloc::parse(case.pre)?;
    let mut block = block(&case.env)?;
    let Some((fork, spec)) = FORKS.into_iter().find(|f| f.0 == case.fork) else { return unsupported(format!("fork {}", case.fork)) };
    check_fork(fork, spec, &case.env, &mut block)?;
    let tx = transaction(&raw, spec)?;

    let mut cfg = CfgEnv::new_with_spec(spec).with_chain_id(CHAIN_ID);
    cfg.set_max_blobs_per_tx(blob_rules(spec).0);
    let done = Context::mainnet().with_db(&mut state).with_cfg(cfg).with_block(block).build_mainnet().transact(tx)
        .map_err(|e| match e {
            EVMError::Transaction(e) => Stop::Invalid(e.to_string()),
            EVMError::Database(e) => Stop::Unsupported(e.to_string()),
            e => Stop::Error(e.to_string()),
        })?;
    state.commit(done.state);
    let logs: Vec<Value> = done.result.logs().iter().map(|l| json!({"address": hexed(l.address),
        "topics": l.data.topics().iter().map(hexed).collect::<Vec<_>>(), "data": hexed(&l.data.data)})).collect();
    Ok(json!({"status": "accepted", "output": hexed(done.result.output().cloned().unwrap_or_default()),
        "gasUsed": done.result.tx_gas_used(), "success": done.result.is_success(), "logs": logs, "post": state.json()}))
}

fn main() -> std::io::Result<()> {
    let mut out = std::io::BufWriter::new(std::io::stdout().lock());
    for line in std::io::stdin().lock().lines() {
        let line = line?;
        let id = serde_json::from_str::<Identity>(&line).map_or(Value::Null, |i| json!(i.id));
        let result = panic::catch_unwind(|| execute(&line)).unwrap_or_else(|_| error("panic in the reference, see stderr"));
        let stop = |status, reason| json!({"status": status, "reason": reason});
        let mut record = match result {
            Ok(v) => v,
            Err(Stop::Invalid(r)) => stop("invalid", r),
            Err(Stop::Unsupported(r)) => stop("unsupported", r),
            Err(Stop::Error(r)) => stop("error", r),
        };
        record["id"] = id;
        writeln!(out, "{record}")?;
    }
    out.flush()
}
