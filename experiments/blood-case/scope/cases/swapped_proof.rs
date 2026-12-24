#![no_std]
#![forbid(unsafe_code)]
use host::{Host, scope};

pub fn execute<H: Host>(host: &mut H) {
    scope(host, |mut parent| {
        parent.store(10);
        let mut other = Other(0);
        scope(&mut other, |unrelated| {
            parent.nest(|mut child| {
                child.store(42);
                unrelated.commit() //@mutant
                child.commit() //@valid
            });
            unrelated.commit() //@valid
            loop {} //@mutant
        });
        parent.commit()
    });
}

struct Other(u64);
impl Host for Other {
    fn load(&self) -> u64 { self.0 }
    fn store(&mut self, value: u64) { self.0 = value; }
    fn block_time(&self) -> u64 { 0 }
}
