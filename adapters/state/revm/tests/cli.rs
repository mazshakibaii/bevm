//! The seam is the process: JSONL in, JSONL out. Expected values are literals from EIPs or
//! hand arithmetic, never recomputed with REVM.
use serde_json::{Value, json};
use std::{io::Write, process::{Command, Stdio}};

// EIP-155 worked example: nonce 9, 20 gwei, 21000 gas, 1 ether to 0x3535..35, chain 1.
const TX: &str = "0xf86c098504a817c800825208943535353535353535353535353535353535353535880de0b6b3a76400008025a028ef61340bd939bc2195fe537567866003e1a15d3c71ff63e1590620aa636276a067cbe9d8997f761aecb703304b3800ccf555c9f3dc64214b297fb1966a3b6d83";
const SENDER: &str = "0x9d8a62f656a8d1615c1294fd71e9cfb3e4855a4f";
const TO: &str = "0x3535353535353535353535353535353535353535";
const COINBASE: &str = "0xc0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0";
const IDLE: &str = "0x1111111111111111111111111111111111111111";

fn case() -> Value {
    json!({"id": "a", "fork": "Osaka", "txbytes": TX,
        "env": {"currentCoinbase": COINBASE, "currentGasLimit": "0x07270e00", "currentNumber": "0x01",
            "currentTimestamp": "0x03e8", "currentRandom": format!("0x{:064x}", 0x20000),
            "currentDifficulty": "0x00", "currentBaseFee": "0x07", "currentExcessBlobGas": "0x00"},
        "pre": {SENDER: {"nonce": "0x09", "balance": "0x1bc16d674ec80000", "code": "0x", "storage": {}},
            // An untouched empty account and untouched storage must both survive.
            IDLE: {"nonce": "0x00", "balance": "0x00", "code": "0x", "storage": {}},
            "0x2222222222222222222222222222222222222222":
                {"nonce": "0x01", "balance": "0x00", "code": "0x00", "storage": {"0x01": "0x02"}}}})
}

fn run_raw(input: &str) -> Vec<Value> {
    let mut child = Command::new(env!("CARGO_BIN_EXE_state-reference"))
        .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().unwrap();
    child.stdin.take().unwrap().write_all(input.as_bytes()).unwrap();
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success());
    String::from_utf8(out.stdout).unwrap().lines().map(|l| serde_json::from_str(l).unwrap()).collect()
}

fn run(case: &Value) -> Value { run_raw(&format!("{case}\n")).pop().expect("one result") }

fn rejects(status: &str, edit: impl Fn(&mut Value)) {
    let mut c = case();
    edit(&mut c);
    let r = run(&c);
    assert_eq!(r["status"], status, "{r}");
    assert_eq!(r["id"], "a");
    assert_eq!(r.as_object().unwrap().len(), 3, "{r}");
    assert!(!r["reason"].as_str().unwrap().is_empty());
}

#[test]
fn eip155_transfer() {
    // Sender: 2e18 - 1e18 - 21000 * 20e9 = 999580000000000000.
    // Coinbase: 21000 * (20e9 - 7) = 419999999853000. The base fee is burnt.
    assert_eq!(run(&case()), json!({"id": "a", "status": "accepted", "output": "0x", "gasUsed": 21000,
        "success": true, "logs": [], "post": {
            SENDER: {"nonce": "0x0a", "balance": "0x0ddf38b6c895c000", "code": "0x", "storage": {}},
            TO: {"nonce": "0x00", "balance": "0x0de0b6b3a7640000", "code": "0x", "storage": {}},
            COINBASE: {"nonce": "0x00", "balance": "0x017dfcdecc01c8", "code": "0x", "storage": {}},
            IDLE: {"nonce": "0x00", "balance": "0x00", "code": "0x", "storage": {}},
            "0x2222222222222222222222222222222222222222":
                {"nonce": "0x01", "balance": "0x00", "code": "0x00", "storage": {"0x01": "0x02"}}}}));
}

#[test]
fn evm_rejections_are_invalid() {
    rejects("invalid", |c| c["pre"][SENDER]["nonce"] = json!("0x08"));
    rejects("invalid", |c| c["pre"][SENDER]["balance"] = json!("0x01"));
    rejects("invalid", |c| c["pre"][SENDER]["code"] = json!("0x00"));
    rejects("invalid", |c| c["txbytes"] = json!(format!("{TX}00")));
    rejects("invalid", |c| c["txbytes"] = json!("0x"));
    // EIP-2: s = n - 0x67cb..6d83 with v flipped is the malleated, high-s twin.
    rejects("invalid", |c| c["txbytes"] = json!(TX.replace("8025a028", "8026a028").replace(
        "67cbe9d8997f761aecb703304b3800ccf555c9f3dc64214b297fb1966a3b6d83",
        "98341627668089e51348fccfb4c7ff31c558131ad2e47ef09652ad0665fad3be")));
}

#[test]
fn schema_faults_are_never_rejections() {
    rejects("unsupported", |c| c["fork"] = json!("Prague"));
    // The whole input is checked first, whatever the fork.
    rejects("error", |c| { c["fork"] = json!("Prague"); c["env"]["currentRandom"] = json!("0xzz"); });
    rejects("error", |c| { c["fork"] = json!("Prague"); c["env"]["slotNumber"] = json!("0xzz"); });
    rejects("error", |c| c["env"]["slotNumber"] = json!(null));
    rejects("error", |c| { c["fork"] = json!("Amsterdam"); c["env"]["slotNumber"] = json!(null); });
    rejects("unsupported", |c| c["env"]["currentDifficulty"] = json!("0x01"));
    rejects("unsupported", |c| c["pre"][IDLE]["code"] = json!("0xef0100"));
    rejects("unsupported", |c| c["pre"][IDLE]["nonce"] = json!("0x010000000000000000"));
    rejects("error", |c| { c.as_object_mut().unwrap().remove("txbytes"); });
    rejects("error", |c| { c["env"].as_object_mut().unwrap().remove("currentRandom"); });
    rejects("error", |c| c["env"]["extra"] = json!("0x00"));
    rejects("error", |c| c["hash"] = json!("0x00"));
    rejects("error", |c| c["txbytes"] = json!("0xzz"));
    rejects("error", |c| c["txbytes"] = json!(&TX[2..]));
    rejects("error", |c| c["pre"][IDLE]["balance"] = json!("0"));
    rejects("error", |c| c["pre"][IDLE]["balance"] = json!("0x"));
    rejects("error", |c| c["pre"][IDLE]["balance"] = json!(0));
    rejects("error", |c| c["pre"][IDLE]["storage"] = json!({"0x01": "0x01", "0x0001": "0x02"}));
    rejects("error", |c| c["pre"]["0x11"] = c["pre"][IDLE].clone());
}

#[test]
fn a_bad_line_does_not_disturb_its_neighbours() {
    let out = run_raw(&format!("{}\nnot json\n{}\n", case(), case()));
    assert_eq!(out.len(), 3);
    assert_eq!(out[1]["status"], "error");
    assert_eq!(out[1]["id"], Value::Null);
    assert_eq!(out[0], out[2]);
}

#[test]
fn a_halt_keeps_its_fee_and_reverts_state() {
    // The fixed transfer lands on code, with 21000 gas and thus no execution gas: out of gas.
    let mut c = case();
    c["pre"][TO] = json!({"nonce": "0x01", "balance": "0x05", "code": "0x600160005500", "storage": {"0x00": "0x07"}});
    let r = run(&c);
    assert_eq!((&r["status"], &r["success"], &r["gasUsed"]), (&json!("accepted"), &json!(false), &json!(21000)));
    assert_eq!(r["post"][TO], c["pre"][TO]);
}

/// A call to CONTRACT from the public synthetic EELS fixture sender: 400000 gas at 10 wei, 100000 wei, data 0x42.
fn call(code: &str) -> Value {
    let mut c = case();
    c["txbytes"] = json!("0xf863800a83061a80947714144a30151453475b40484c32d1116691c8c1830186a04225a0cd804192e2f55b05cd3eb2777917f636eafd28d9432a114c538e53172ae9064da04c41ec4aa9f111974d51f316da383a62e98040ce1fea27e856badcfd402234e3");
    c["pre"] = json!({CALLER: {"nonce": "0x00", "balance": "0x0de0b6b3a7640000", "code": "0x", "storage": {}},
        CONTRACT: {"nonce": "0x01", "balance": "0x00", "code": code, "storage": {"0x01": "0x00", "0x02": "0x09"}}});
    c
}
const CALLER: &str = "0xd66f224cbd2fabb21b17bb53c56118f32f62ebd6";
const CONTRACT: &str = "0x7714144a30151453475b40484c32d1116691c8c1";

#[test]
fn storage_and_logs() {
    // sstore(1, 5); log1(0, 0, 0xaa). 21000 + 16 calldata + 6 + 22100 cold new slot + 9 + 750 = 43881.
    let r = run(&call("0x600560015560aa60006000a100"));
    assert_eq!((&r["success"], &r["gasUsed"]), (&json!(true), &json!(43881)), "{r}");
    assert_eq!(r["logs"], json!([{"address": CONTRACT, "topics": [format!("0x{:064x}", 0xaa)], "data": "0x"}]));
    assert_eq!(r["post"][CONTRACT]["storage"], json!({"0x01": "0x05", "0x02": "0x09"}));
    assert_eq!(r["post"][CONTRACT]["balance"], "0x0186a0");
    assert_eq!(r["post"][COINBASE]["balance"], "0x02023b"); // 43881 * 3 = 131643
}

#[test]
fn amsterdam_has_its_own_costs_opcodes_and_transfer_log() {
    // sstore(1, slotnum). Before the code: 12000 + 3000 recipient + 6000 value + 16 calldata = 21016.
    // Then 2 + 3 + 2100 cold + 10000 write, and 64 bytes of new state at 1530: 131041 in all.
    let mut c = call("0x4b60015500");
    c["fork"] = json!("Amsterdam");
    assert_eq!(run(&c)["status"], "error"); // no slotNumber
    c["env"]["slotNumber"] = json!("0x1234");
    let r = run(&c);
    assert_eq!((&r["success"], &r["gasUsed"]), (&json!(true), &json!(131041)), "{r}");
    assert_eq!(r["post"][CONTRACT]["storage"], json!({"0x01": "0x1234", "0x02": "0x09"}));
    // EIP-7708: Transfer(address,address,uint256) from the system address.
    let topic = |a: &str| format!("0x{}{}", "0".repeat(24), &a[2..]);
    assert_eq!(r["logs"], json!([{"address": "0xfffffffffffffffffffffffffffffffffffffffe", "data": format!("0x{:064x}", 100000),
        "topics": ["0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef", topic(CALLER), topic(CONTRACT)]}]));
    // Osaka has neither the field nor the opcode.
    c["fork"] = json!("Osaka");
    assert_eq!(run(&c)["status"], "error");
    c["env"].as_object_mut().unwrap().remove("slotNumber");
    assert_eq!((&run(&c)["success"], &run(&c)["gasUsed"]), (&json!(false), &json!(400000)));
}

#[test]
fn each_fork_prices_blobs_with_its_own_fraction() {
    // sstore(1, blobbasefee). EIP-4844 fake_exponential(1, 100000000, fraction) in Python: 470442149 for Osaka's 5007716
    // and 5209 for Amsterdam's 11684671. The fork between them, BPO1, would give 159773.
    let mut c = call("0x4a60015500");
    c["env"]["currentExcessBlobGas"] = json!("0x05f5e100");
    assert_eq!(run(&c)["post"][CONTRACT]["storage"]["0x01"], "0x1c0a60a5");
    c["fork"] = json!("Amsterdam");
    c["env"]["slotNumber"] = json!("0x01");
    assert_eq!(run(&c)["post"][CONTRACT]["storage"]["0x01"], "0x1459");
}

#[test]
fn an_unavailable_block_hash_is_unsupported() {
    // blockhash(0) at block 1 needs history that the input lacks.
    let r = run(&call("0x60004000"));
    assert_eq!(r["status"], "unsupported", "{r}");
    assert!(r["reason"].as_str().unwrap().contains("block 0"));
}

#[test]
fn a_backend_width_limit_is_not_a_rejection() {
    // The EIP-155 example at gas price 2^128, which takes 18 encoded bytes rather than 6.
    let wide = TX.replace("0xf86c", "0xf878").replace("8504a817c800", &format!("9101{}", "0".repeat(32)));
    rejects("unsupported", |c| c["txbytes"] = json!(wide));
}
