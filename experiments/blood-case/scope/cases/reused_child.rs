#![no_std]
#![forbid(unsafe_code)]
use host::{Host, scope};

pub fn execute<H: Host>(host: &mut H) {
    scope(host, |mut parent| {
        parent.store(10);
        parent.nest(|mut child| {
            child.store(42);
            child.commit(); //@mutant
            child.commit()
        });
        parent.commit()
    });
}
