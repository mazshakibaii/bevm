#![no_std]
#![forbid(unsafe_code)]
use host::{Host, scope};

pub fn execute<H: Host>(host: &mut H) {
    scope(host, |mut parent| {
        parent.store(10);
        parent.nest(|mut child| {
            child.store(20);
            child.nest(|mut grandchild| {
                grandchild.store(42);
                grandchild.commit() //@valid
            });
            child.commit()
        });
        parent.commit()
    });
}
