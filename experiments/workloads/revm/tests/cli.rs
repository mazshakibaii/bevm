//! The seam is the process: a sequence on stdin, replies and one timing line on stdout.
//! Expected values are hand arithmetic from the gas schedule, never recomputed with REVM.
use serde_json::{Value, json};
use std::{io::Write, process::{Command, Output, Stdio}};

const SENDER: &str = "0x3333333333333333333333333333333333333333";
const TARGET: &str = "0x4444444444444444444444444444444444444444";
const IDLE: &str = "0x1111111111111111111111111111111111111111";
const COINBASE: &str = "0xc0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0";

fn account(nonce: &str, balance: &str, code: &str, storage: Value) -> Value {
    json!({"nonce": nonce, "balance": balance, "code": code, "storage": storage})
}
/// Two calls to TARGET from one sender with 160,000,000 wei. The second line starts from the state the first left.
fn pair(value: &str, target: Option<Value>) -> [Value; 2] {
    let mut pre = json!({SENDER: account("0x00", "0x09896800", "0x", json!({})), IDLE: account("0x00", "0x00", "0x", json!({}))});
    if let Some(t) = target { pre[TARGET] = t; }
    let line = |id, nonce, pre| json!({"id": id, "fork": "Osaka", "pre": pre,
        "env": {"currentCoinbase": COINBASE, "currentGasLimit": "0x07270e00", "currentNumber": "0x01",
            "currentTimestamp": "0x03e8", "currentRandom": format!("0x{:064x}", 0), "currentDifficulty": "0x00",
            "currentBaseFee": "0x07", "currentExcessBlobGas": "0x00"},
        "tx": {"type": 0, "sender": SENDER, "nonce": nonce, "gasLimit": "0x0186a0", "to": TARGET, "value": value,
            "data": "0x", "maxFeePerGas": "0x09", "maxPriorityFeePerGas": "0x09", "accessList": []}});
    [line("a", "0x", pre), line("b", "0x01", json!({}))]
}
fn run_raw(iterations: &str, input: &str) -> Output {
    let mut child = Command::new(env!("CARGO_BIN_EXE_state-reference")).arg(iterations)
        .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().unwrap();
    // A refused iteration count can close the pipe before the write.
    let _ = child.stdin.take().unwrap().write_all(input.as_bytes());
    child.wait_with_output().unwrap()
}
fn text(lines: &[Value]) -> String { lines.iter().map(|l| format!("{l}\n")).collect() }
/// The replies, after checking the timing line.
fn run(iterations: u64, gas: u64, lines: &[Value]) -> Vec<Value> {
    let done = run_raw(&iterations.to_string(), &text(lines));
    assert!(done.status.success(), "{}", String::from_utf8_lossy(&done.stderr));
    let mut out: Vec<Value> = String::from_utf8(done.stdout).unwrap().lines().map(|l| serde_json::from_str(l).unwrap()).collect();
    let mut last = out.pop().unwrap();
    assert!(last.as_object_mut().unwrap().remove("elapsedNs").unwrap().as_u64().unwrap() > 0);
    assert_eq!(last, json!({"iterations": iterations, "gasUsed": gas}));
    out
}
fn refuses(why: &str, edit: impl Fn(&mut [Value; 2])) {
    let mut lines = pair("0x05", None);
    edit(&mut lines);
    let done = run_raw("1", &text(&lines));
    let stderr = String::from_utf8_lossy(&done.stderr);
    assert!(!done.status.success() && done.stdout.is_empty() && stderr.contains(why), "wanted {why:?}, got {stderr}");
}

#[test]
fn transfers_share_state() {
    // Each costs 21000 * 9 + 5 = 189005 and pays the coinbase 21000 * (9 - 7) = 42000.
    let post = |nonce, sender, target, coinbase| json!({
        SENDER: account(nonce, sender, "0x", json!({})), IDLE: account("0x00", "0x00", "0x", json!({})),
        TARGET: account("0x00", target, "0x", json!({})), COINBASE: account("0x00", coinbase, "0x", json!({}))});
    let reply = |id, post| json!({"id": id, "status": "accepted", "output": "0x", "gasUsed": 21000, "success": true,
        "logs": [], "post": post});
    assert_eq!(run(3, 42000, &pair("0x05", None)), [
        reply("a", post("0x01", "0x098685b3", "0x05", "0xa410")), // 159810995
        reply("b", post("0x02", "0x0983a366", "0x0a", "0x014820")), // 159621990
    ]);
}

#[test]
fn storage_and_logs_share_state() {
    // sstore(1, 5); log1(0, 0, 0xaa). First 21000 + 6 + 22100 + 9 + 750 = 43865.
    // Then the slot holds 5, so the store costs 2100 + 100 instead of 22100: 23965.
    let code = "0x600560015560aa60006000a100";
    let out = run(2, 67830, &pair("0x", Some(account("0x01", "0x00", code, json!({"0x02": "0x09", "0x03": "0x00"})))));
    for (reply, gas) in out.iter().zip([43865, 23965]) {
        assert_eq!(reply["gasUsed"], gas);
        assert_eq!(reply["logs"], json!([{"address": TARGET, "topics": [format!("0x{:064x}", 0xaa)], "data": "0x"}]));
        assert_eq!(reply["post"][TARGET], account("0x01", "0x00", code,
            json!({format!("0x{:064x}", 1): "0x05", format!("0x{:064x}", 2): "0x09"})));
    }
}

#[test]
fn a_cleared_slot_disappears_and_output_returns() {
    // sstore(0, 0); return the 32-byte word 0x2a. Everything but the store costs 4 + 11 + 5 = 20.
    // First 21000 + 20 + 5000 - 4800 refund = 21220. Then a cold no-op store: 21000 + 20 + 2200 = 23220.
    let code = "0x5f5f55602a5f5260205ff3";
    let out = run(1, 21220 + 23220, &pair("0x", Some(account("0x01", "0x00", code, json!({"0x00": "0x07"})))));
    assert_eq!(out[0]["output"], format!("0x{:064x}", 42));
    assert_eq!(out[0]["post"][TARGET]["storage"], json!({}));
}

#[test]
fn bad_sequences_fail_without_output() {
    refuses("nonce", |l| l[1]["tx"]["nonce"] = json!("0x"));
    refuses("lack of funds", |l| l[0]["pre"][SENDER]["balance"] = json!("0x01"));
    refuses("not successful", |l| l[0]["pre"][TARGET] = account("0x01", "0x00", "0xfe", json!({})));
    refuses("block 0", |l| l[0]["pre"][TARGET] = account("0x01", "0x00", "0x5f4000", json!({})));
    refuses("block gas", |l| for x in l { x["env"]["currentGasLimit"] = json!("0x0186a1") });
    refuses("price range", |l| for x in l { x["env"]["currentExcessBlobGas"] = json!("0x0ee6b281") });
    refuses("env", |l| l[1]["env"]["currentNumber"] = json!("0x02"));
    refuses("pre", |l| l[1]["pre"] = l[0]["pre"].clone());
    refuses("duplicate id", |l| l[1]["id"] = json!("a"));
    refuses("fork", |l| l[0]["fork"] = json!("Prague"));
    refuses("type", |l| l[0]["tx"]["type"] = json!(2));
    refuses("equal", |l| l[0]["tx"]["maxPriorityFeePerGas"] = json!("0x01"));
    refuses("accessList", |l| l[0]["tx"]["accessList"] = json!([{"address": TARGET, "storageKeys": []}]));
    refuses("to", |l| l[0]["tx"]["to"] = json!("0x"));
    refuses("unknown field", |l| l[0]["expected"] = json!(1));
    refuses("unknown field", |l| l[0]["tx"]["gas"] = json!("0x01"));
    refuses("duplicate storage", |l| l[0]["pre"][IDLE]["storage"] = json!({"0x01": "0x01", "0x0001": "0x02"}));
    let good = text(&pair("0x05", None));
    for (iterations, input) in [("0", &good), ("-1", &good), ("x", &good), ("1", &String::new()), ("1", &format!("{good}\n"))] {
        let done = run_raw(iterations, input);
        assert!(!done.status.success() && done.stdout.is_empty(), "{iterations} {input}");
    }
}
