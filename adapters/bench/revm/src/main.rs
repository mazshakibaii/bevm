//! Batch adapter for parity/docs/Benchmark.md. One JSON request in, one timed result out. `--control` times the check alone.
//! Keep `batch`, `check_cost` and `same` equivalent to adapters/bench/blood/bench.blood.
use revm_frame::{Engine, Outcome, Status};
use revm_interpreter::primitives::{Bytes, hardfork::SpecId, hex};
use serde_json::{Value, json};
use std::{hint::black_box, io::Read, time::Instant};

struct Batch {
    first: Outcome,
    consistent: bool,
    elapsed_ns: u64,
}

/// The halt decides the status, so comparing it covers every reported field.
/// Empty outputs skip memcmp, which costs 200 ns on Rust's empty pointer. See evidence/S05/empty-check.log.
fn same(a: &Outcome, b: &Outcome) -> bool {
    a.halt == b.halt
        && a.gas_left == b.gas_left
        && a.output.len() == b.output.len()
        && (a.output.is_empty() || a.output == b.output)
}

/// Warm up, take one untimed observation, then time exactly `iterations` frames and compare each with it.
fn batch(iterations: u64, warmup: u64, mut frame: impl FnMut() -> Outcome) -> Batch {
    for _ in 0..warmup {
        black_box(frame().gas_left);
    }
    let first = frame();
    let mut consistent = true;
    let start = Instant::now();
    for _ in 0..iterations {
        if !same(&frame(), &first) {
            consistent = false;
        }
    }
    let elapsed_ns = start.elapsed().as_nanos() as u64;
    Batch { first, consistent, elapsed_ns }
}

/// The same check without a frame. The hidden index stops the compiler from comparing only once.
fn check_cost(iterations: u64, first: &Outcome, copies: &[Outcome; 2]) -> (bool, u64) {
    let mut consistent = true;
    let start = Instant::now();
    for i in 0..iterations {
        if !same(&copies[black_box(i & 1) as usize], first) {
            consistent = false;
        }
    }
    (consistent, start.elapsed().as_nanos() as u64)
}

struct Input {
    id: String,
    spec: SpecId,
    code: Vec<u8>,
    gas: u64,
    iterations: u64,
    warmup: u64,
}

fn parse(text: &str) -> Option<Input> {
    let row: Value = serde_json::from_str(text).ok()?;
    // Six fields exactly, so an expected value cannot reach the engine.
    if row.as_object()?.len() != 6 {
        return None;
    }
    let spec = match row["fork"].as_str()? {
        "Osaka" => SpecId::OSAKA,
        "Prague" => SpecId::PRAGUE,
        _ => return None,
    };
    let code = hex::decode(row["code"].as_str()?.strip_prefix("0x")?).ok()?;
    let count = |key: &str| row[key].as_u64().filter(|&n| n > 0);
    Some(Input {
        id: row["id"].as_str()?.to_owned(),
        spec,
        code,
        gas: row["gas"].as_u64()?,
        iterations: count("iterations")?,
        warmup: count("warmup")?,
    })
}

fn stop(why: &str) -> ! {
    eprintln!("{why}");
    std::process::exit(2);
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let control = args == ["--control"];
    let mut text = String::new();
    if !(control || args.is_empty()) || std::io::stdin().read_to_string(&mut text).is_err() {
        stop("usage: revm-bench [--control] < request.json");
    }
    let Some(x) = parse(&text) else { stop("bad request") };
    let mut engine = Engine::new(x.spec);
    if control {
        let first = engine.execute(&x.code, x.gas);
        let copies = [engine.execute(&x.code, x.gas), engine.execute(&x.code, x.gas)];
        let (consistent, ns) = check_cost(x.iterations, &first, &copies);
        println!("{}", json!({"id": x.id, "control": "check-only", "consistent": consistent, "iterations": x.iterations,
                              "elapsedNs": ns}));
        return;
    }
    let done = batch(x.iterations, x.warmup, || engine.execute(&x.code, black_box(x.gas)));
    let status = match done.first.status {
        Status::Success => "success",
        Status::Revert => "revert",
        Status::Exception => "exception",
        Status::Unsupported(op) => stop(&format!("unsupported opcode {op:#04x}")),
    };
    println!("{}", json!({"id": x.id, "status": status, "gasLeft": done.first.gas_left,
                          "output": Bytes::to_string(&done.first.output), "consistent": done.consistent,
                          "iterations": x.iterations, "elapsedNs": done.elapsed_ns}));
}

#[cfg(test)]
mod tests {
    use super::*;

    const RETURN_42: [u8; 8] = [0x60, 0x2a, 0x5f, 0x52, 0x60, 0x20, 0x5f, 0xf3];

    /// Ten warm-up frames and the first observation come before the timed ones.
    fn run(fault_at: u64, fault: fn(&mut Outcome)) -> (bool, u64) {
        let mut engine = Engine::new(SpecId::OSAKA);
        let mut calls = 0;
        let done = batch(5, 10, || {
            calls += 1;
            let mut out = engine.execute(&RETURN_42, 16);
            if calls == fault_at {
                fault(&mut out);
            }
            out
        });
        (done.consistent, calls)
    }

    #[test]
    fn runs_the_exact_count() {
        assert_eq!(run(0, |_| ()), (true, 16));
    }

    #[test]
    fn notices_one_wrong_frame_in_each_field() {
        for at in [12, 16] {
            assert!(!run(at, |o| o.gas_left = 1).0);
            assert!(!run(at, |o| o.halt = revm_interpreter::InstructionResult::Revert).0);
            assert!(!run(at, |o| o.output = Bytes::from(vec![0; 32])).0);
        }
    }
}
