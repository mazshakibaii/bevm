"""mark.py CORE: change a copy of the engine so that `State` notes what a source was asked for and what each code was read for."""
import pathlib, sys


def sub(name, old, new):
    path = pathlib.Path(sys.argv[1], "bevm", name + ".blood")
    text = path.read_text()
    assert text.count(old) == 1, (name, old)
    path.write_text(text.replace(old, new))


sub('state','    /// Never reused, not even after `end_transaction`.\n','''    /// For the count of #140: what the source was asked for, and what the code of each account was read for.
    pub asked: Vec<Word>
    pub asked_slots: u64
    pub uses: Map<Word, u64>
    /// Never reused, not even after `end_transaction`.
''')
sub('state','        next_id: 0\n    }\n}\n','''        next_id: 0
        asked: []
        asked_slots: 0
        uses: Map.new()
    }
}

pub const RAN: u64 = 1
pub const COPIED: u64 = 2
pub const MEASURED: u64 = 4
pub const CHECKED: u64 = 8
pub const HASHED: u64 = 16
pub const BALANCE: u64 = 32

priv fn note(mut s: State, address: Word, use: u64) {
    let old = s.uses.lookup(address) ?? 0
    s.uses.insert(address, old | use)
}
''')
sub('block_access','    let answer = StateSource.account(address)?\n','    let answer = StateSource.account(address)?\n    s.asked.push(address)\n')
sub('block_access','    let value = StateSource.slot(key.address, key.slot)?\n','    let value = StateSource.slot(key.address, key.slot)?\n    s.asked_slots += 1\n')
sub('state_ops','priv fn account_word(mut s: State, op: u8, address: Word) -> Word needs { StateSource } fails { Halt } {\n','''priv fn account_word(mut s: State, op: u8, address: Word) -> Word needs { StateSource } fails { Halt } {
    note(mut s, address, if op == 0x3b { MEASURED } else if op == 0x3f { HASHED } else { BALANCE })
''')
sub('state_ops','    let c = CopyArgs { target: at, source, size: size.d }\n','    let c = CopyArgs { target: at, source, size: size.d }\n    if size.d != 0 { note(mut s, address, COPIED) }\n')
sub('call_gas','    let found = s.account(target) catch {\n','    note(mut s, target, CHECKED)\n    let found = s.account(target) catch {\n')
sub('calls','    let input = run.frame.memory.slice(request.input_at','    note(mut s, request.code_address, RAN)\n    let input = run.frame.memory.slice(request.input_at')
sub('tx_transition','        if tx.to.is_some() && delegation_target(txt','        if tx.to.is_some() { note(mut s, to, CHECKED) }\n        if tx.to.is_some() && delegation_target(txt')
sub('tx_transition','    let code = txt_code(mut s, to)?\n','    let code = txt_code(mut s, to)?\n    note(mut s, to, CHECKED)\n')
sub('tx_transition','        code = txt_code(mut s, delegate)?\n    }\n','        code = txt_code(mut s, delegate)?\n        note(mut s, delegate, RAN)\n    } else { note(mut s, to, RAN) }\n')
sub('tx_transition','    let origin = env.origin\n','    note(mut s, tx.sender, CHECKED)\n    let origin = env.origin\n')
sub('tx_delegation','    let account = txt_read(mut s, authority)?\n','    note(mut s, authority, CHECKED)\n    let account = txt_read(mut s, authority)?\n')
sub('system','    if delegate is .Some(to) { code = txt_code(mut s, to)? }\n','    note(mut s, target, if delegate.is_some() { CHECKED } else { CHECKED | RAN })\n    if delegate is .Some(to) {\n        code = txt_code(mut s, to)?\n        note(mut s, to, RAN)\n    }\n')
