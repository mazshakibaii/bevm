//! Runs one frame on synthetic state and prints the final slot.
use host::Host;

struct Memory {
    slot: u64,
    time: u64,
}

impl Host for Memory {
    fn load(&self) -> u64 {
        self.slot
    }
    fn store(&mut self, value: u64) {
        self.slot = value;
    }
    fn block_time(&self) -> u64 {
        self.time
    }
}

fn main() {
    let mut memory = Memory {
        slot: 5,
        time: 1_700_000_000,
    };
    frame::execute(&mut memory);
    println!("slot={}", memory.slot);
}
