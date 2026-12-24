mod flow;
mod host;

use host::{Halt, World};

fn main() {
    let show = |name, halt| {
        let end = flow::execute(World { nonce: 7, balance: 100 }, halt);
        format!("{name}={},{}", end.nonce, end.balance)
    };
    println!("{} {} {}", show("stop", Halt::Stop), show("revert", Halt::Revert), show("oog", Halt::OutOfGas));
}
