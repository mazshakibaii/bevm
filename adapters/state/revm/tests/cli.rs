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
    rejects("unsupported", |c| c["fork"] = json!("BPO1"));
    // The whole input is checked first, whatever the fork.
    rejects("error", |c| { c["fork"] = json!("BPO1"); c["env"]["currentRandom"] = json!("0xzz"); });
    rejects("error", |c| { c["fork"] = json!("BPO1"); c["env"]["slotNumber"] = json!("0xzz"); });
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

const FORKS: [&str; 15] = ["Frontier", "Homestead", "TangerineWhistle", "SpuriousDragon", "Byzantium", "ConstantinopleFix", "Istanbul",
    "Berlin", "London", "Paris", "Shanghai", "Cancun", "Prague", "Osaka", "Amsterdam"];
/// Each field of the block and the first fork that has it.
const FIELDS: [(&str, &str); 4] =
    [("currentBaseFee", "London"), ("currentRandom", "Paris"), ("currentExcessBlobGas", "Cancun"), ("slotNumber", "Amsterdam")];
fn age(fork: &str) -> usize { FORKS.iter().position(|f| *f == fork).unwrap() }

/// `call` on another fork, with the fields that EELS writes for it. The signature has no chain id, so every fork takes it.
/// Signed in Python with the public EELS fixture key, whose sender is OLD_CALLER.
fn call_at(fork: &str, code: &str) -> Value {
    let mut c = call(code);
    c["fork"] = json!(fork);
    c["txbytes"] = json!(format!("{UNPROTECTED}421ca0{R}a06b43b34be10b1a4e3bdea0b9de79953f916604a30b4861f5d6f8c608cdc09690"));
    c["pre"][OLD_CALLER] = c["pre"][CALLER].clone();
    c["env"]["currentRandom"] = json!(format!("0x{:064x}", 0x1234));
    c["env"]["slotNumber"] = json!("0x01");
    for (field, since) in FIELDS {
        if age(fork) < age(since) { c["env"].as_object_mut().unwrap().remove(field); }
    }
    if age(fork) < age("Paris") { c["env"]["currentDifficulty"] = json!("0x020000"); }
    c
}
const OLD_CALLER: &str = "0xa94f5374fce5edbc8e2a8697c15331677e6ebf0b";
const UNPROTECTED: &str = "0xf863800a83061a80947714144a30151453475b40484c32d1116691c8c1830186a0";
const R: &str = "e416dcfbebc94fc3000b805c773e5c10ed514f4f8ea476e66c3cc4af23e91975";

#[test]
fn neighbouring_forks_differ() {
    // Gas from the EIPs. The call costs 21000 and its one byte 68, or 16 from Istanbul (EIP-2028). None is an unknown opcode,
    // which takes all 400000 gas.
    let steps: [(&str, Option<u64>, Option<u64>); 13] = [
        ("0x600060006000600060116000f400", None, Some(21068 + 6 * 3 + 40)), // Homestead: DELEGATECALL, EIP-7
        ("0x60025400", Some(21068 + 3 + 50), Some(21068 + 3 + 200)), // Tangerine Whistle: SLOAD, EIP-150
        ("0x600160020a00", Some(21068 + 6 + 10 + 10), Some(21068 + 6 + 10 + 50)), // Spurious Dragon: EXP, EIP-160
        ("0x3d00", None, Some(21068 + 2)), // Byzantium: RETURNDATASIZE, EIP-211
        ("0x600160011b00", None, Some(21068 + 9)), // Constantinople: SHL, EIP-145
        ("0x60025400", Some(21068 + 3 + 200), Some(21016 + 3 + 800)), // Istanbul: SLOAD, EIP-1884
        ("0x60025400", Some(21016 + 3 + 800), Some(21016 + 3 + 2100)), // Berlin: cold SLOAD, EIP-2929
        ("0x4800", None, Some(21016 + 2)), // London: BASEFEE, EIP-3198
        // Paris: 0x44 is the 3-byte difficulty, then the 2-byte random value, here as an exponent (EIP-4399).
        ("0x4460020a00", Some(21016 + 5 + 10 + 3 * 50), Some(21016 + 5 + 10 + 2 * 50)),
        ("0x5f00", None, Some(21016 + 2)), // Shanghai: PUSH0, EIP-3855
        ("0x4a00", None, Some(21016 + 2)), // Cancun: BLOBBASEFEE, EIP-7516
        ("0x00", Some(21016), Some(21000 + 40)), // Prague: calldata floor, EIP-7623
        ("0x60011e00", None, Some(21000 + 40)), // Osaka: CLZ costs 8 in all, below that floor, EIP-7939
    ];
    for (n, (code, before, after)) in steps.into_iter().enumerate() {
        for (fork, gas) in [(FORKS[n], before), (FORKS[n + 1], after)] {
            let r = run(&call_at(fork, code));
            assert_eq!((&r["success"], &r["gasUsed"]), (&json!(gas.is_some()), &json!(gas.unwrap_or(400000))), "{fork} {code} {r}");
        }
    }
}

#[test]
fn every_fork_has_its_own_block_fields() {
    for fork in FORKS {
        for (field, since) in FIELDS {
            let mut c = call_at(fork, "0x00");
            assert_eq!(run(&c)["status"], "accepted", "{fork}");
            if age(fork) < age(since) { c["env"][field] = json!(format!("0x{:064x}", 0)); }
            else { c["env"].as_object_mut().unwrap().remove(field); }
            let r = run(&c);
            assert_eq!(r["status"], "error", "{fork} {field}");
            assert!(r["reason"].as_str().unwrap().starts_with(field), "{r}");
        }
        let mut c = call_at(fork, "0x00");
        c["env"]["currentDifficulty"] = json!("0x01");
        assert_eq!(run(&c)["status"], if age(fork) < age("Paris") { "accepted" } else { "unsupported" }, "{fork}");
    }
}

#[test]
fn empty_accounts_stay_until_spurious_dragon() {
    // Two calls without value or gas, to an empty account and to one that doesn't exist. Seven pushes and 700 gas each (EIP-150),
    // and 25000 for the new account before EIP-161. That EIP also removes both.
    let new = "0x3333333333333333333333333333333333333333";
    let calls: String = [IDLE, new].iter().map(|a| format!("6000600060006000600073{}6000f1", &a[2..])).collect();
    for (fork, gas, kept) in [("TangerineWhistle", 21068 + 2 * 721 + 25000, true), ("SpuriousDragon", 21068 + 2 * 721, false)] {
        let mut c = call_at(fork, &format!("0x{calls}00"));
        c["pre"][IDLE] = json!({"nonce": "0x00", "balance": "0x00", "code": "0x", "storage": {}});
        let r = run(&c);
        assert_eq!(r["gasUsed"], json!(gas), "{fork} {r}");
        for a in [IDLE, new] { assert_eq!(r["post"].get(a).is_some(), kept, "{fork} {a}"); }
    }
}

#[test]
fn signature_rules_follow_the_fork() {
    // The same call with n - s and the other v. EIP-2 refuses it from Homestead.
    let high = json!(format!("{UNPROTECTED}421ba0{R}a094bc4cb41ef4e5b1c4215f4621866abf2948d843a4003e45e8d998840275aab1"));
    for (fork, status) in [("Frontier", "accepted"), ("Homestead", "invalid"), ("Osaka", "invalid")] {
        let mut c = call_at(fork, "0x00");
        c["txbytes"] = high.clone();
        assert_eq!(run(&c)["status"], status, "{fork}");
    }
    // A signature with a chain id, which EIP-155 brings with Spurious Dragon.
    for (fork, status) in [("Frontier", "invalid"), ("TangerineWhistle", "invalid"), ("SpuriousDragon", "accepted")] {
        let mut c = call_at(fork, "0x00");
        c["txbytes"] = call("0x00")["txbytes"].clone();
        assert_eq!(run(&c)["status"], status, "{fork}");
    }
}

#[test]
fn blob_limits_and_prices_follow_the_fork() {
    // Seven blobs. The limit is 6 in Cancun (EIP-4844), 9 in Prague (EIP-7691) and 6 per transaction in Osaka (EIP-7594).
    let blobs = format!("a001{}", "0".repeat(62)).repeat(7);
    let tx = format!("0x03f901500180800a83061a80947714144a30151453475b40484c32d1116691c8c1830186a042c001f8e7{blobs}01\
        a0e4de104a388a52efd6c13d2e573bc033ca17a946e5bc25c240770360bdcdf6b0a003f55001eb23028b3f1ee0316dcb7214831d84dc324cef9b416252981be92345");
    for (fork, status) in [("Shanghai", "invalid"), ("Cancun", "invalid"), ("Prague", "accepted"), ("Osaka", "invalid")] {
        let mut c = call_at(fork, "0x00");
        c["txbytes"] = json!(tx);
        assert_eq!(run(&c)["status"], status, "{fork}");
    }
    // sstore(1, blobbasefee), as in the test of Osaka and Amsterdam. In Python 10203769476395 for Cancun's fraction, 3338477.
    for (fork, price) in [("Cancun", "0x0947c00e152b"), ("Prague", "0x1c0a60a5")] {
        let mut c = call_at(fork, "0x4a60015500");
        c["env"]["currentExcessBlobGas"] = json!("0x05f5e100");
        assert_eq!(run(&c)["post"][CONTRACT]["storage"]["0x01"], price, "{fork}");
        // The first values where REVM's u128 arithmetic wraps, found in Python: 192204553 and 284284039.
        c["env"]["currentExcessBlobGas"] = json!(if fork == "Cancun" { "0x0b74cf09" } else { "0x10f1d487" });
        assert_eq!(run(&c)["status"], "unsupported", "{fork}");
    }
}
