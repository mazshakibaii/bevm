//! PROTOTYPE for S06. Replays unsigned synthetic calls through pinned in-memory REVM.
//! stdin: {funded: {address: wei}, setup: [step], scenarios: {name: [step]}}. stdout: observations.
use revm::{
    Context, ExecuteEvm, InspectCommitEvm, Inspector, MainBuilder, MainContext, DatabaseRef,
    context::{BlockEnv, CfgEnv, ContextTr, TxEnv, result::{ExecutionResult, HaltReason}},
    database::{CacheDB, EmptyDB},
    interpreter::{
        CallInputs, CallOutcome, CreateInputs, CreateOutcome, Interpreter,
        interpreter::EthInterpreter, interpreter_types::Jumps,
    },
    primitives::{Address, Bytes, Log, TxKind, U256, hardfork::SpecId},
    state::AccountInfo,
};
use serde_json::{Map, Value, json};
use std::{collections::HashMap, io::Read, io::Write};

type Db = CacheDB<EmptyDB>;
const CHAIN: u64 = 1337;
const BASE_FEE: u64 = 7;
const GAS_PRICE: u128 = 10;
const BENEFICIARY: Address = Address::repeat_byte(0xfe);

#[derive(Default)]
struct Trace { frames: Vec<Value>, open: Vec<usize>, ops: Option<Vec<u8>> }

impl Trace {
    fn enter(&mut self, kind: &str, from: Address, to: Option<Address>, input: String) {
        self.frames.push(json!({"depth": self.open.len(), "kind": kind, "from": from, "to": to,
                                "input": input, "logs": []}));
        self.open.push(self.frames.len() - 1);
    }
    fn leave(&mut self, result: String, output: Option<&Bytes>, gas: u64) {
        let frame = &mut self.frames[self.open.pop().unwrap()];
        frame["result"] = json!(result);
        frame["output"] = json!(output);
        frame["gas_spent"] = json!(gas);
    }
}

impl<CTX: ContextTr> Inspector<CTX, EthInterpreter> for Trace {
    fn step(&mut self, interp: &mut Interpreter<EthInterpreter>, _: &mut CTX) {
        let depth = self.open.len();
        if let Some(out) = &mut self.ops {
            writeln!(out, r#"{{"depth":{depth},"pc":{},"op":{},"gas":{}}}"#, interp.bytecode.pc(),
                     interp.bytecode.opcode(), interp.gas.remaining()).unwrap();
        }
    }
    // Includes logs in frames that later revert. The receipt logs are reported separately.
    fn log(&mut self, _: &mut CTX, log: Log) {
        let frame = *self.open.last().unwrap();
        self.frames[frame]["logs"].as_array_mut().unwrap().push(log_json(&log));
    }
    fn call(&mut self, ctx: &mut CTX, i: &mut CallInputs) -> Option<CallOutcome> {
        let input = i.input.bytes(ctx);
        self.enter(&format!("{:?}", i.scheme), i.caller, Some(i.target_address), input.to_string());
        None
    }
    fn call_end(&mut self, _: &mut CTX, _: &CallInputs, o: &mut CallOutcome) {
        self.leave(format!("{:?}", o.result.result), Some(&o.result.output), o.result.gas.total_gas_spent());
    }
    fn create(&mut self, _: &mut CTX, i: &mut CreateInputs) -> Option<CreateOutcome> {
        self.enter("Create", i.caller(), None, format!("{} bytes", i.init_code().len()));
        None
    }
    fn create_end(&mut self, _: &mut CTX, _: &CreateInputs, o: &mut CreateOutcome) {
        self.leave(format!("{:?}", o.result.result), None, o.result.gas.total_gas_spent());
    }
}

fn log_json(l: &Log) -> Value { json!({"address": l.address, "topics": l.data.topics(), "data": l.data.data}) }

fn account(db: &Db, a: Address) -> (u64, U256) {
    let info = db.basic_ref(a).unwrap().unwrap_or_default();
    (info.nonce, info.balance)
}

fn text<'a>(step: &'a Value, key: &str) -> &'a str { step[key].as_str().unwrap_or_else(|| panic!("{key} in {step}")) }

fn tx(db: &Db, step: &Value, from: Address) -> TxEnv {
    TxEnv {
        caller: from,
        kind: step["to"].as_str().map_or(TxKind::Create, |t| TxKind::Call(t.parse().unwrap())),
        data: text(step, "data").parse().unwrap(),
        gas_limit: step["gas"].as_u64().unwrap_or(4_000_000),
        gas_price: GAS_PRICE,
        nonce: step["nonce"].as_u64().unwrap_or(account(db, from).0),
        chain_id: Some(CHAIN),
        ..Default::default()
    }
}

macro_rules! evm { ($db:expr, $step:expr) => {
    Context::mainnet().with_db($db)
        .with_cfg(CfgEnv::new_with_spec(SpecId::OSAKA).with_chain_id(CHAIN))
        .with_block(BlockEnv {
            number: U256::from(1), timestamp: U256::from($step["tick"].as_u64().unwrap()),
            basefee: BASE_FEE, gas_limit: 30_000_000, beneficiary: BENEFICIARY, ..Default::default()
        })
}}

fn run(db: &mut Db, step: &Value, opcodes: Option<std::path::PathBuf>) -> Value {
    let from: Address = text(step, "from").parse().unwrap();
    let env = tx(db, step, from);
    let label = text(step, "label");
    if step["op"] == "view" {
        // Executed and discarded: no commit, so no nonce, fee or storage effect.
        let result = evm!(&mut *db, step).build_mainnet().transact(env).unwrap().result;
        let ExecutionResult::Success { output, .. } = result else { panic!("view {label}: {result:?}") };
        return json!({"label": label, "output": output.data()});
    }
    let limit = env.gas_limit;
    let (nonce0, wei0) = account(db, from);
    let coin0 = account(db, BENEFICIARY).1;
    let mut trace = Trace { ops: opcodes.is_some().then(Vec::new), ..Default::default() };
    let result = evm!(&mut *db, step).build_mainnet_with_inspector(&mut trace).inspect_tx_commit(env);
    let (nonce1, wei1) = account(db, from);
    let mut out = json!({"label": label, "from": from, "gas_limit": limit, "gas_price": GAS_PRICE as u64,
        "base_fee": BASE_FEE, "nonce": [nonce0, nonce1], "wei": [wei0.to_string(), wei1.to_string()],
        "beneficiary_wei": [coin0.to_string(), account(db, BENEFICIARY).1.to_string()]});
    match result {
        Err(e) => { out["status"] = json!("not-executed"); out["reason"] = json!(format!("{e:?}")); }
        Ok(r) => {
            out["gas_used"] = json!(r.tx_gas_used());
            out["logs"] = r.logs().iter().map(log_json).collect();
            match &r {
                ExecutionResult::Success { output, .. } => {
                    out["status"] = json!("success");
                    match output.address() {
                        Some(a) => out["created"] = json!(a),
                        None => out["output"] = json!(output.data()),
                    }
                }
                ExecutionResult::Revert { output, .. } => { out["status"] = json!("revert"); out["output"] = json!(output); }
                ExecutionResult::Halt { reason, .. } => {
                    let reason: &HaltReason = reason;
                    out["status"] = json!("halt"); out["reason"] = json!(format!("{reason:?}"));
                }
            }
        }
    }
    if let (Some(path), Some(ops)) = (opcodes, &trace.ops) { std::fs::write(path, ops).unwrap(); }
    out["frames"] = json!(trace.frames);
    out
}

fn main() {
    let mut input = String::new();
    std::io::stdin().read_to_string(&mut input).unwrap();
    let plan: Value = serde_json::from_str(&input).unwrap();
    let dir = std::env::var_os("DVP_OPCODES").map(std::path::PathBuf::from);
    let mut db = CacheDB::new(EmptyDB::default());
    for (a, wei) in plan["funded"].as_object().unwrap() {
        db.insert_account_info(a.parse().unwrap(), AccountInfo {
            balance: wei.as_str().unwrap().parse().unwrap(), ..Default::default() });
    }
    let all = |db: &mut Db, name: &str, steps: &Value| -> Value {
        let mut seen = HashMap::new();
        steps.as_array().unwrap().iter().map(|s| {
            let n = seen.entry(text(s, "label").to_owned()).and_modify(|n| *n += 1).or_insert(1);
            let path = dir.as_ref().filter(|_| s["op"] == "tx" && name != "setup")
                .map(|d| d.join(format!("{name}.{}.{n}.jsonl", text(s, "label"))));
            run(db, s, path)
        }).collect()
    };
    let setup = all(&mut db, "setup", &plan["setup"]);
    let scenarios: Map<String, Value> = plan["scenarios"].as_object().unwrap().iter()
        .map(|(name, steps)| (name.clone(), all(&mut db.clone(), name, steps))).collect();
    println!("{}", json!({"engine": "revm 43.0.3 OSAKA", "setup": setup, "scenarios": scenarios}));
}
