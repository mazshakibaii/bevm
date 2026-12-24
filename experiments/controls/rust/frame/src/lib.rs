//! Stores the supplied block time through a dependency. Case files replace this program.
#![no_std]
#![forbid(unsafe_code, clippy::disallowed_methods, clippy::mem_forget)]
use host::Host;

pub fn execute<H: Host>(host: &mut H) {
    host.store(helper::stamp(host.block_time()));
}
