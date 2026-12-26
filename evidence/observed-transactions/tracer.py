#!/usr/bin/env python3
"""Turn a copy of adapters/state/revm/src/main.rs into the REVM side: tracer.py MAIN.RS. rule.md says what it prints."""
import sys

EDITS = [
    ("    Context, Database, DatabaseCommit, ExecuteEvm, MainBuilder, MainContext,\n",
     "    Context, Database, DatabaseCommit, InspectEvm, Inspector, MainBuilder, MainContext,\n"
     "    context_interface::{ContextTr, JournalTr},\n"
     "    interpreter::{CallInputs, CallOutcome, CreateInputs, CreateOutcome, Interpreter, interpreter_types::Jumps},\n"),
    ("const CHAIN_ID: u64 = 1;\n", '''const CHAIN_ID: u64 = 1;

struct Counts { steps: u64, hash: u64, state: u64, starts: u64, ends: u64, logs: u64, destructs: u64, print: bool }
thread_local! { static COUNTS: std::cell::RefCell<Counts> = std::cell::RefCell::new(Counts::new()); }

impl Counts {
    fn new() -> Self {
        let seed = 0xcbf29ce484222325;
        Self { steps: 0, hash: seed, state: seed, starts: 0, ends: 0, logs: 0, destructs: 0, print: std::env::args().any(|a| a == "steps") }
    }
}
fn fold(hash: &mut u64, n: u64) { *hash = (*hash ^ n).wrapping_mul(0x100000001b3); }

impl<CTX: ContextTr> Inspector<CTX> for Counts {
    fn step(&mut self, i: &mut Interpreter, c: &mut CTX) {
        // The journal counts the first frame as 1.
        let (pc, op, gas, depth) = (i.bytecode.pc() as u64, i.bytecode.opcode(), i.gas.remaining(), c.journal_mut().depth() as u64 - 1);
        self.steps += 1;
        for n in [pc, op as u64, gas, depth] { fold(&mut self.hash, n); }
        fold(&mut self.state, i.gas.reservoir());
        if self.print { println!("step {depth} {pc} {op} {gas} {}", i.gas.reservoir()); }
    }
    fn log(&mut self, _: &mut CTX, l: revm::primitives::Log) {
        self.logs += 1;
        if self.print { println!("log {}", l.data.topics().len()); }
    }
    fn call(&mut self, c: &mut CTX, i: &mut CallInputs) -> Option<CallOutcome> {
        self.starts += 1;
        if self.print { println!("start {} {:?} {} {}", c.journal_mut().depth(), i.scheme, i.gas_limit, i.reservoir); }
        None
    }
    fn call_end(&mut self, c: &mut CTX, _: &CallInputs, o: &mut CallOutcome) {
        self.ends += 1;
        if self.print { println!("end {} {:?} {}", c.journal_mut().depth(), o.result.result, o.result.gas.remaining()); }
    }
    fn create(&mut self, c: &mut CTX, i: &mut CreateInputs) -> Option<CreateOutcome> {
        self.starts += 1;
        if self.print { println!("start {} create {}", c.journal_mut().depth(), i.gas_limit()); }
        None
    }
    fn create_end(&mut self, c: &mut CTX, _: &CreateInputs, o: &mut CreateOutcome) {
        self.ends += 1;
        if self.print { println!("end {} {:?} {}", c.journal_mut().depth(), o.result.result, o.result.gas.remaining()); }
    }
    fn selfdestruct(&mut self, _: Address, _: Address, _: U256) {
        self.destructs += 1;
        if self.print { println!("selfdestruct"); }
    }
}
'''),
    ("    let done = Context::mainnet().with_db(&mut state).with_cfg(cfg).with_block(block).build_mainnet().transact(tx)\n",
     "    let mut counts = Counts::new();\n"
     "    let ran = Context::mainnet().with_db(&mut state).with_cfg(cfg).with_block(block).build_mainnet_with_inspector(&mut counts).inspect_tx(tx);\n"
     "    COUNTS.set(counts);\n    let done = ran\n"),
    ("        let result = panic", "        COUNTS.set(Counts::new());\n        let result = panic"),
    ('''        writeln!(out, "{record}")?;''',
     '''        let c = COUNTS.replace(Counts::new());
        writeln!(out, "{} {} {} {} {} {} {} {}", record["id"].as_str().unwrap_or("?"), c.steps, c.hash, c.state, c.starts, c.ends, c.logs, c.destructs)?;
        out.flush()?;'''),
]
path = sys.argv[1]
text = open(path).read()
for old, new in EDITS:
    if text.count(old) != 1:
        sys.exit(f"main.rs has changed: {old.strip()}")
    text = text.replace(old, new)
open(path, "w").write(text)
