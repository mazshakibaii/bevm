//! Fresh, empty, non-static frames on the pinned REVM interpreter. No I/O here, so S05 can call it directly.
use revm_interpreter::{
    GasTable, Host, InputsImpl, Instruction, InstructionContext, InstructionExecResult, InstructionResult,
    InstructionTable, Interpreter, InterpreterAction, SharedMemory,
    host::DummyHost,
    instruction_table,
    instructions::gas_table_spec,
    interpreter::{EthInterpreter, ExtBytecode},
    interpreter_types::{Jumps, LegacyBytecode, MemoryTr},
    primitives::{Bytes, U256, hardfork::SpecId},
    state::Bytecode,
};

/// Opcodes that read an address, caller, value, block, transaction, state, log or child frame.
/// The frame protocol supplies none of these. DummyHost would answer with invented zeros.
const NEEDS_HOST: &[u8] = &[
    0x30, 0x31, 0x32, 0x33, 0x34, 0x3a, 0x3b, 0x3c, 0x3f, 0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48,
    0x49, 0x4a, 0x54, 0x55, 0x5c, 0x5d, 0xa0, 0xa1, 0xa2, 0xa3, 0xa4, 0xf0, 0xf1, 0xf2, 0xf4, 0xf5, 0xfa, 0xff,
];

#[derive(Debug, PartialEq)]
pub enum Status {
    Success,
    Revert,
    Exception,
    /// An adapter limitation at this opcode, never an EVM outcome.
    Unsupported(u8),
}

#[derive(Debug)]
pub struct Outcome {
    pub status: Status,
    pub gas_left: u64,
    pub output: Bytes,
    pub halt: InstructionResult,
}

/// The machine immediately before one instruction.
pub struct Step {
    pub pc: usize,
    pub op: u8,
    pub gas: u64,
    pub depth: usize,
    pub top: Option<U256>,
    pub memory: usize,
}

/// Handlers and gas rules for one fork. Reusable. Every call starts a fresh frame.
pub struct Engine {
    spec: SpecId,
    host: DummyHost,
    table: InstructionTable<EthInterpreter, DummyHost>,
    gas: GasTable,
}

fn needs_host<H: Host>(_: InstructionContext<'_, H, EthInterpreter>) -> InstructionExecResult {
    Err(InstructionResult::FatalExternalError)
}

impl Engine {
    pub fn new(spec: SpecId) -> Self {
        let mut table = instruction_table();
        let mut gas = gas_table_spec(spec);
        for &op in NEEDS_HOST {
            table[op as usize] = Instruction::new(needs_host);
            gas[op as usize] = 0;
        }
        Self { spec, host: DummyHost::new(spec), table, gas }
    }

    pub fn execute(&mut self, code: &[u8], gas: u64) -> Outcome {
        let mut frame = self.fresh(code, gas);
        let action = frame.run_plain(&self.table, &self.gas, &mut self.host);
        outcome(action, &frame)
    }

    /// Same handlers through REVM's own `step`, reporting the state before each one.
    pub fn trace(&mut self, code: &[u8], gas: u64, mut see: impl FnMut(Step)) -> Outcome {
        let mut frame = self.fresh(code, gas);
        let halt = loop {
            see(Step {
                pc: frame.bytecode.pc(),
                op: frame.bytecode.opcode(),
                gas: frame.gas.remaining(),
                depth: frame.stack.len(),
                top: frame.stack.data().last().copied(),
                memory: frame.memory.size(),
            });
            if let Err(halt) = frame.step(&self.table, &self.gas, &mut self.host) {
                break halt;
            }
        };
        // As in run_plain. RETURN and REVERT have already set an action.
        if frame.bytecode.action.is_none() {
            frame.halt(halt);
        }
        let action = frame.take_next_action();
        outcome(action, &frame)
    }

    fn fresh(&self, code: &[u8], gas: u64) -> Interpreter {
        let code = ExtBytecode::new(Bytecode::new_legacy(Bytes::copy_from_slice(code)));
        Interpreter::new(SharedMemory::new(), code, InputsImpl::default(), false, self.spec, gas)
    }
}

fn outcome(action: InterpreterAction, frame: &Interpreter) -> Outcome {
    let result = action.into_result_return().expect("child frames are unsupported");
    let halt = result.result;
    let status = match halt {
        // `step` has already moved past the opcode.
        InstructionResult::FatalExternalError => Status::Unsupported(frame.bytecode.bytecode_slice()[frame.bytecode.pc() - 1]),
        _ if halt.is_ok() => Status::Success,
        _ if halt.is_revert() => Status::Revert,
        _ => Status::Exception,
    };
    // REVM's interpreter keeps the balance on some halts. The caller of a frame forfeits it on every exception.
    let gas_left = if matches!(status, Status::Success | Status::Revert) { result.gas.remaining() } else { 0 };
    Outcome { status, gas_left, output: result.output, halt }
}
