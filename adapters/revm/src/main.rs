//! JSONL frame adapter. See parity/README.md. `--trace` writes one line per step before each result.
use revm_frame::{Engine, Status};
use revm_interpreter::primitives::{Bytes, hardfork::SpecId, hex};
use serde_json::{Value, json};
use std::io::{Read, Write};

fn frame(line: &str) -> Option<(String, SpecId, Vec<u8>, u64)> {
    let row: Value = serde_json::from_str(line).ok()?;
    // Four fields exactly, so an expected value cannot reach the engine.
    if row.as_object()?.len() != 4 {
        return None;
    }
    let spec = match row["fork"].as_str()? {
        "Osaka" => SpecId::OSAKA,
        "Prague" => SpecId::PRAGUE,
        _ => return None,
    };
    let code = hex::decode(row["code"].as_str()?.strip_prefix("0x")?).ok()?;
    Some((row["id"].as_str()?.to_owned(), spec, code, row["gas"].as_u64()?))
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let trace = args == ["--trace"];
    let mut text = String::new();
    if !(trace || args.is_empty()) || std::io::stdin().read_to_string(&mut text).is_err() {
        eprintln!("usage: revm-frame [--trace] < frames.jsonl");
        std::process::exit(2);
    }
    let mut out = String::new();
    let mut unsupported = 0;
    for (n, line) in text.lines().enumerate() {
        let Some((id, spec, code, gas)) = frame(line) else {
            eprintln!("bad frame on line {}", n + 1);
            std::process::exit(2);
        };
        let mut engine = Engine::new(spec);
        let done = if trace {
            engine.trace(&code, gas, |s| {
                let row = json!({"id": id, "pc": s.pc, "op": format!("{:#04x}", s.op), "gas": s.gas, "depth": s.depth,
                                 "top": s.top.map(|w| Bytes::from(w.to_be_bytes::<32>()).to_string()), "memory": s.memory});
                out += &format!("{row}\n");
            })
        } else {
            engine.execute(&code, gas)
        };
        let status = match done.status {
            Status::Success => "success",
            Status::Revert => "revert",
            Status::Exception => "exception",
            Status::Unsupported(op) => {
                unsupported += 1;
                out += &format!("{}\n", json!({"id": id, "status": "unsupported", "opcode": format!("{op:#04x}")}));
                continue;
            }
        };
        let mut row = json!({"id": id, "status": status, "gasLeft": done.gas_left, "output": done.output.to_string()});
        if trace {
            row["halt"] = json!(format!("{:?}", done.halt));
        }
        out += &format!("{row}\n");
    }
    std::io::stdout().write_all(out.as_bytes()).expect("write results");
    if unsupported > 0 {
        eprintln!("{unsupported} frames reached an unsupported opcode. These are adapter limits, not EVM results.");
    }
}
