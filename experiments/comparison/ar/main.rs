//! Synthetic EIP-1153 transient storage model: one valid command string in, reads out.

fn run(program: &str) -> String {
    let mut slots = [0u8; 4];
    // Storage as it was when each open scope began.
    let mut saved: Vec<[u8; 4]> = Vec::with_capacity(4);
    let mut reads = String::new();
    let mut bytes = program.bytes();
    let digit = |b: &mut std::str::Bytes| b.next().expect("missing operand") - b'0';

    while let Some(command) = bytes.next() {
        match command {
            b'W' => {
                let slot = digit(&mut bytes);
                slots[usize::from(slot)] = digit(&mut bytes);
            }
            b'R' => {
                let slot = digit(&mut bytes);
                reads.push(char::from(b'0' + slots[usize::from(slot)]));
            }
            b'T' => {
                let slot = digit(&mut bytes);
                let value = std::mem::take(&mut slots[usize::from(slot)]);
                reads.push(char::from(b'0' + value));
            }
            b'B' => saved.push(slots),
            b'C' => drop(saved.pop().expect("commit without scope")),
            b'D' => slots = saved.pop().expect("rollback without scope"),
            b'X' => slots = [0; 4],
            _ => panic!("unknown command"),
        }
    }
    if reads.is_empty() {
        reads.push('-');
    }
    reads
}

fn main() {
    let program = std::env::args().nth(1).expect("usage: ar COMMANDS");
    println!("{}", run(&program));
}
