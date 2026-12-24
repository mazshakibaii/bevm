//! Synthetic EIP-2929 account-access warmth model. Input is assumed valid.

const INITIAL: u8 = 1;
const COLD: u32 = 2600;
const WARM: u32 = 100;

fn total_gas(commands: &[u8]) -> u32 {
    let mut warm = INITIAL;
    let mut saved = Vec::with_capacity(4);
    let mut gas = 0;
    let mut bytes = commands.iter();
    while let Some(command) = bytes.next() {
        match command {
            b'A' | b'Q' => {
                let id = bytes.next().expect("account id") - b'0';
                let bit = 1u8 << id;
                gas += if warm & bit == 0 { COLD } else { WARM };
                if *command == b'A' {
                    warm |= bit;
                }
            }
            b'B' => saved.push(warm),
            b'C' => {
                saved.pop().expect("open scope");
            }
            b'D' => warm = saved.pop().expect("open scope"),
            b'X' => warm = INITIAL,
            _ => panic!("unknown command"),
        }
    }
    gas
}

fn main() {
    let commands = std::env::args().nth(1).expect("one argument");
    println!("{}", total_gas(commands.as_bytes()));
}
