//! The only state and time a frame may use, and one checkpoint token.
#![no_std]
#![forbid(unsafe_code)]

use core::marker::PhantomData;

pub trait Host {
    fn load(&self) -> u64;
    fn store(&mut self, value: u64);
    fn block_time(&self) -> u64;
}

/// Not `Clone`. Borrows the host until it closes and rolls back if dropped.
#[must_use]
pub struct Checkpoint<'a, H: Host> {
    host: &'a mut H,
    saved: u64,
    committed: bool,
    brand: Brand<'a>,
}

/// Invariant, so a proof from one checkpoint cannot stand in for another.
type Brand<'a> = PhantomData<fn(&'a ()) -> &'a ()>;

/// Proof that the checkpoint with this lifetime was closed.
pub struct Closed<'a>(Brand<'a>);

impl<'a, H: Host> Checkpoint<'a, H> {
    fn open(host: &'a mut H) -> Self {
        let saved = host.load();
        Self {
            host,
            saved,
            committed: false,
            brand: PhantomData,
        }
    }

    /// The body must return the proof for its own child. The parent stays borrowed meanwhile.
    pub fn nest(&mut self, body: impl for<'c> FnOnce(Checkpoint<'c, H>) -> Closed<'c>) {
        scope(self.host, body);
    }

    pub fn load(&self) -> u64 {
        self.host.load()
    }

    pub fn store(&mut self, value: u64) {
        self.host.store(value);
    }

    /// Keep the writes.
    pub fn commit(mut self) -> Closed<'a> {
        self.committed = true;
        Closed(self.brand)
    }

    /// Restore the slot, through `Drop`.
    pub fn discard(self) -> Closed<'a> {
        Closed(self.brand)
    }
}

impl<H: Host> Drop for Checkpoint<'_, H> {
    fn drop(&mut self) {
        if !self.committed {
            self.host.store(self.saved);
        }
    }
}

/// Typestate form. The body cannot return without closing the checkpoint it was given.
pub fn scope<H: Host>(host: &mut H, body: impl for<'a> FnOnce(Checkpoint<'a, H>) -> Closed<'a>) {
    let _ = body(Checkpoint::open(host));
}
