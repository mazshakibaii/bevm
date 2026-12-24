#![no_std]
#![forbid(unsafe_code)]
use host::{Host, scope};

pub fn execute<H: Host>(host: &mut H) {
    let mut raw = host::Checkpoint::open(host); //@mutant
    raw.store(42); //@mutant
    scope(host, |mut parent| { //@valid
        parent.store(42); //@valid
        parent.commit() //@valid
    }); //@valid
}
