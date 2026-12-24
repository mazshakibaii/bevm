//! Synthetic host: one slot starting at 5. Prints the slot after `frame::execute`.
struct Slot(u64);
impl host::Host for Slot {
    fn load(&self) -> u64 { self.0 }
    fn store(&mut self, value: u64) { self.0 = value; }
    fn block_time(&self) -> u64 { 1_700_000_000 }
}
fn main() {
    let mut slot = Slot(5);
    frame::execute(&mut slot);
    println!("slot={}", slot.0);
}
