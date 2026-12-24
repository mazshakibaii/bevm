//! Transaction state with one open call frame at a time. Scoped as in the corrected #17 host.
#![forbid(unsafe_code)]

use std::marker::PhantomData;

#[derive(Clone, Copy)]
pub enum Halt {
    Stop,
    Revert,
    OutOfGas,
}

#[derive(Clone, Copy)]
pub struct World {
    pub nonce: u64,
    pub balance: u64,
}

/// The transaction. Its writes outlive a failed frame.
pub struct Tx {
    world: World,
}

/// Invariant, so a proof from one frame cannot stand in for another.
type Brand<'a> = PhantomData<fn(&'a ()) -> &'a ()>;

/// Borrows the transaction until it closes. Rolls back if dropped.
#[must_use]
pub struct Frame<'a> {
    tx: &'a mut Tx,
    saved: World,
    retained: bool,
    brand: Brand<'a>,
}

/// Proof that the frame with this lifetime was closed.
pub struct Closed<'a>(Brand<'a>);

pub fn transact(world: World, body: impl FnOnce(&mut Tx)) -> World {
    let mut tx = Tx { world };
    body(&mut tx);
    tx.world
}

impl Tx {
    pub fn bump_nonce(&mut self) {
        self.world.nonce += 1;
    }

    pub fn debit(&mut self, amount: u64) {
        self.world.balance -= amount;
    }

    /// The body must return the proof for its own frame.
    pub fn frame(&mut self, body: impl for<'a> FnOnce(Frame<'a>) -> Closed<'a>) {
        let saved = self.world;
        let _ = body(Frame { tx: self, saved, retained: false, brand: PhantomData });
    }
}

impl<'a> Frame<'a> {
    pub fn debit(&mut self, amount: u64) {
        self.tx.debit(amount);
    }

    pub fn retain(mut self) -> Closed<'a> {
        self.retained = true;
        Closed(self.brand)
    }

    /// Restores the state through `Drop`.
    pub fn rollback(self) -> Closed<'a> {
        Closed(self.brand)
    }
}

impl Drop for Frame<'_> {
    fn drop(&mut self) {
        if !self.retained {
            self.tx.world = self.saved;
        }
    }
}
