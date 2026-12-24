use crate::host::{Halt, World, transact};

pub fn execute(world: World, halt: Halt) -> World {
    transact(world, |tx| {
        tx.debit(10); //@NA
        tx.bump_nonce(); //@-A1 -A2
        tx.debit(10); //@-NA
        tx.debit(30); //@A3
        tx.frame(|mut frame| {
            frame.bump_nonce(); //@A1
            tx.bump_nonce(); //@A2
            frame.debit(30); //@-A3
            if matches!(halt, Halt::OutOfGas) { return; } //@B4
            match halt {
                Halt::Stop => frame.retain(),
                Halt::Revert => frame.rollback(), //@-B2 -NB
                Halt::Revert => frame.retain(), //@B2
                Halt::OutOfGas => frame.rollback(), //@-B1 -B3 -NB
                Halt::Revert | Halt::OutOfGas => frame.rollback(), //@NB
                _ => frame.retain(), //@B3
            }
        });
    })
}
