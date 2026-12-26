//! JSONL backend over the pinned REVM precompiles. Only MODEXP before Osaka is not from the Osaka table. See README.md for the protocol.
//! No EVM runs here: one request names an address, gas and input, one reply gives the precompile's result.
use revm_precompile::{
    PrecompileResult, PrecompileStatus, Precompiles,
    primitives::{Address, hex},
};
use serde::Deserialize;
use serde_json::{Value, json};
use std::{io::{self, BufRead, Read, Write}, panic, process::ExitCode};

const MAX_INPUT: usize = 4 << 20;
// The engine priced the call by an older fork and wants the result, without Osaka's limit on the lengths of MODEXP.
const UNPRICED: u64 = u64::MAX;
const MAX_LINE: usize = (8 << 20) + 4096; // without the newline

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Wire { id: String, address: String, gas: u64, input: String }

struct Request { id: String, address: Address, gas: u64, input: Vec<u8> }

fn bytes(text: &str) -> Result<Vec<u8>, String> {
    let digits = text.strip_prefix("0x").ok_or("hex without 0x")?;
    // The decoder would accept a second prefix.
    if !digits.bytes().all(|b| b.is_ascii_hexdigit()) { return Err("invalid hex digit".into()); }
    hex::decode(digits).map_err(|e| e.to_string())
}

fn parse(line: &[u8]) -> Result<Request, String> {
    // Serde would also read a struct from an array.
    if line.trim_ascii_start().first() != Some(&b'{') { return Err("not an object".into()); }
    let wire: Wire = serde_json::from_slice(line).map_err(|e| e.to_string())?;
    if wire.id.is_empty() { return Err("empty id".into()); }
    let address = Address::try_from(bytes(&wire.address)?.as_slice()).map_err(|_| "address is not 20 bytes")?;
    Ok(Request { id: wire.id, address, gas: wire.gas, input: bytes(&wire.input)? })
}

fn failed(status: &str, reason: impl Into<String>) -> Value {
    json!({"status": status, "reason": reason.into()})
}

/// Only a halt is an EVM failure. Anything the Osaka table should never return is a host error.
fn outcome(result: PrecompileResult, gas: u64) -> Value {
    match result {
        Err(e) => failed("error", format!("{e:?}")),
        Ok(out) => match out.status {
            PrecompileStatus::Halt(halt) => failed("halted", format!("{halt:?}")),
            PrecompileStatus::Revert => failed("error", "unexpected revert"),
            PrecompileStatus::Success if out.gas_used > gas => failed("error", "gas used exceeds gas"),
            PrecompileStatus::Success =>
                json!({"status": "done", "gasUsed": out.gas_used, "output": hex::encode_prefixed(&out.bytes)}),
        },
    }
}

fn guarded(run: impl FnOnce() -> PrecompileResult + panic::UnwindSafe, gas: u64) -> Value {
    match panic::catch_unwind(run) {
        Ok(result) => outcome(result, gas),
        Err(_) => failed("error", "panic"),
    }
}

fn answer(request: &Request) -> Value {
    let modexp = Address::with_last_byte(5);
    let table = if request.gas == UNPRICED && request.address == modexp { Precompiles::berlin() } else { Precompiles::osaka() };
    let Some(precompile) = table.get(&request.address) else {
        return failed("unsupported", "not an Osaka precompile");
    };
    if request.input.len() > MAX_INPUT { return failed("unsupported", "input over 4 MiB"); }
    guarded(|| precompile.execute(&request.input, request.gas, 0), request.gas)
}

fn serve(mut input: impl BufRead, mut output: impl Write) -> Result<(), String> {
    let mut line = Vec::new();
    for number in 1u64.. {
        line.clear();
        let read = input.by_ref().take(MAX_LINE as u64 + 1).read_until(b'\n', &mut line).map_err(|e| e.to_string())?;
        if read == 0 { break; }
        if line.last() == Some(&b'\n') { line.pop(); }
        if line.len() > MAX_LINE { return Err(format!("line {number}: over {MAX_LINE} bytes")); }
        let request = parse(&line).map_err(|e| format!("line {number}: {e}"))?;
        let mut reply = answer(&request);
        reply["id"] = request.id.into();
        writeln!(output, "{reply}").and_then(|()| output.flush()).map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn main() -> ExitCode {
    match serve(io::stdin().lock(), io::stdout().lock()) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => { eprintln!("native-precompile: {e}"); ExitCode::from(2) }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use revm_precompile::{PrecompileError, PrecompileOutput, primitives::Bytes};

    #[test]
    fn results_the_osaka_table_should_not_return_are_errors() {
        let revert = PrecompileOutput::revert(1, Bytes::new(), 0);
        let over = PrecompileOutput::new(61, Bytes::new(), 0);
        assert_eq!(outcome(Ok(revert), 60)["status"], "error");
        assert_eq!(outcome(Ok(over.clone()), 60)["status"], "error");
        assert_eq!(outcome(Ok(over), 61)["status"], "done");
        assert_eq!(outcome(Err(PrecompileError::Fatal("host".into())), 60)["status"], "error");
        assert_eq!(guarded(|| panic!("expected by this test"), 60), json!({"status": "error", "reason": "panic"}));
    }
}
