"""Synthetic frames for the Blood-only comparison, with results from a small interpreter that shares no code with BEVM.

`python3 -B workloads.py` lists every case with its size, gas and result.
"""
import random

M = 2**256 - 1
GAS = {0x00: 0, 0x02: 5, 0x04: 5, 0x05: 5, 0x06: 5, 0x07: 5, 0x08: 8, 0x09: 8, 0x0b: 5, 0x15: 3, 0x36: 2, 0x38: 2, 0x3d: 2,
       0x50: 2, 0x56: 8, 0x57: 10, 0x58: 2, 0x59: 2, 0x5a: 2, 0x5b: 1, 0x5f: 2, 0xf3: 0, 0xfd: 0}


def signed(x):
    return x - 2**256 if x >> 255 else x


def cut(a, b):
    """Division toward zero, as SDIV and SMOD use."""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


TWO = {
    0x01: lambda a, b: a + b, 0x02: lambda a, b: a * b, 0x03: lambda a, b: a - b,
    0x04: lambda a, b: a // b if b else 0, 0x06: lambda a, b: a % b if b else 0,
    0x05: lambda a, b: cut(signed(a), signed(b)) if b else 0,
    0x07: lambda a, b: signed(a) - signed(b) * cut(signed(a), signed(b)) if b else 0,
    0x0b: lambda a, b: b if a > 30 else ((b & (2 << 8 * a + 7) - 1) ^ 1 << 8 * a + 7) - (1 << 8 * a + 7),
    0x10: lambda a, b: a < b, 0x11: lambda a, b: a > b, 0x12: lambda a, b: signed(a) < signed(b),
    0x13: lambda a, b: signed(a) > signed(b), 0x14: lambda a, b: a == b, 0x16: lambda a, b: a & b,
    0x17: lambda a, b: a | b, 0x18: lambda a, b: a ^ b, 0x1a: lambda a, b: b >> 8 * (31 - a) & 255 if a < 32 else 0,
    0x1b: lambda a, b: b << a if a < 256 else 0, 0x1c: lambda a, b: b >> a if a < 256 else 0,
    0x1d: lambda a, b: signed(b) >> min(a, 256)}


def words(n):
    return (n + 31) // 32


def run(code, gas):
    """Status, gas left and output of a frame without call data. Raises on any opcode that no workload uses."""
    pc, stack, mem = 0, [], bytearray()
    targets, i = set(), 0
    while i < len(code):
        if code[i] == 0x5b:
            targets.add(i)
        i += 1 + (code[i] - 0x5f if 0x5f < code[i] < 0x80 else 0)

    def reach(end):
        old, new = len(mem) // 32, words(end)
        if new <= old:
            return 0
        price = 3 * new + new * new // 512 - 3 * old - old * old // 512
        if price > gas:  # before allocating: a random offset can ask for terabytes
            raise ArithmeticError
        mem.extend(bytes(32 * (new - old)))
        return price

    try:
        while True:
            op = code[pc] if pc < len(code) else 0
            pc += 1
            gas -= GAS.get(op, 3)
            if op in TWO:
                a, b = stack.pop(), stack.pop()
                stack.append(int(TWO[op](a, b)) & M)
            elif op in (0x08, 0x09):
                a, b, n = stack.pop(), stack.pop(), stack.pop()
                stack.append((a + b if op == 8 else a * b) % n if n else 0)
            elif op in (0x15, 0x19):
                a = stack.pop()
                stack.append(int(a == 0) if op == 0x15 else a ^ M)
            elif op == 0x50:
                stack.pop()
            elif op in (0x51, 0x52, 0x53):
                at = stack.pop()
                gas -= reach(at + (1 if op == 0x53 else 32))
                if op == 0x51:
                    stack.append(int.from_bytes(mem[at:at + 32], "big"))
                elif op == 0x52:
                    mem[at:at + 32] = stack.pop().to_bytes(32, "big")
                else:
                    mem[at] = stack.pop() & 255
            elif op == 0x5e:
                to, at, size = stack.pop(), stack.pop(), stack.pop()
                gas -= 3 * words(size) + (reach(max(to, at) + size) if size else 0)
                mem[to:to + size] = bytes(mem[at:at + size])
            elif op in (0x56, 0x57):
                to = stack.pop()
                if op == 0x56 or stack.pop():
                    if to not in targets:
                        raise ArithmeticError
                    pc = to
            elif op in (0x36, 0x3d, 0x58, 0x59, 0x5a, 0x38):
                stack.append({0x58: pc - 1, 0x59: len(mem), 0x5a: gas, 0x38: len(code)}.get(op, 0))
            elif 0x5f <= op < 0x80:
                n = op - 0x5f
                stack.append(int.from_bytes(code[pc:pc + n].ljust(n, b"\0"), "big"))
                pc += n
            elif 0x80 <= op < 0x90:
                stack.append(stack[0x7f - op])
            elif 0x90 <= op < 0xa0:
                stack[-1], stack[0x8e - op] = stack[0x8e - op], stack[-1]
            elif op in (0xf3, 0xfd):
                at, size = stack.pop(), stack.pop()
                gas -= reach(at + size) if size else 0
                if gas < 0:
                    raise ArithmeticError
                return ("success" if op == 0xf3 else "revert"), gas, bytes(mem[at:at + size])
            elif op == 0:
                return "success", gas, b""
            elif op != 0x5b:
                raise NotImplementedError(hex(op))
            if gas < 0 or len(stack) > 1024:
                raise ArithmeticError
    except (ArithmeticError, IndexError):
        return "exception", 0, b""


def push(x, size=0):
    size = max(size, (x.bit_length() + 7) // 8)
    return bytes([0x5f + size]) + x.to_bytes(size, "big")


RETURN_TOP = bytes.fromhex("5f5260205ff3")
A = 0x9e3779b97f4a7c15f39cc0605cedc8341082276bf3a27251f86c6a11d0c18e95
C = 0xb7e151628aed2a6abf7158809cf4f3c762e7160f38b4da56a784d9045190cfef
P = 2**255 - 19


def loop(count, body, *start):
    """`body` finds the counter on top and leaves it there. The word under it is returned."""
    head = b"".join(map(push, start)) + push(count, 2)
    tail = bytes.fromhex("6001900380") + push(len(head), 2) + b"\x57\x50"
    return head + b"\x5b" + body + tail + RETURN_TOP


def wide():
    """x = x * A + C, x ^= x >> 97, x -= rotated x, with every limb in use."""
    return loop(400, b"\x90" + push(A) + b"\x02" + push(C) + b"\x01\x80" + push(97) + b"\x1c\x18\x80" + push(64)
                + b"\x1b\x81" + push(192) + b"\x1c\x17\x90\x03\x90", C)


def division():
    """MULMOD, ADDMOD, DIV, MOD and SDIV with divisors of four, three, two and one limbs."""
    return loop(150, b"\x90" + push(P) + push(A) + b"\x82\x09" + push(C >> 60) + b"\x81\x04\x18" + push(A >> 125) + b"\x81\x06\x01"
                + push(10**18) + b"\x81\x05\x18" + push(P) + push(C) + b"\x83\x08\x18\x90\x50\x90", C)


def memory():
    """Store, load and copy words over 2 KiB, with a byte store and a byte read."""
    return loop(250, b"\x80" + push(63) + b"\x16" + push(5) + b"\x1b" + b"\x82\x81\x52\x80\x51\x83\x01"
                + b"\x80\x82" + push(31) + b"\x01\x53" + push(64) + b"\x82" + push(2048) + b"\x5e"
                + push(2048) + b"\x51\x01\x92\x50\x50", 7)


def branches():
    """A selector table, then an internal call whose path depends on the counter."""
    rng = random.Random(47)
    names = [rng.getrandbits(32) | 1 << 31 for _ in range(12)]
    code = bytearray(push(5) + push(300, 2))
    head = len(code)
    code += b"\x5b\x80" + push(11) + b"\x90\x06"
    # counter % 11 picks a name out of a PUSH32 pair by shifting. Comparing goes through the whole table.
    spots = []
    for i, name in enumerate(names[:11]):
        code += b"\x80" + push(i) + b"\x14" + b"\x61\0\0\x57"
        spots.append(len(code) - 3)
        code += push(name) + b"\x50"
    code += b"\xfe"
    ends = []
    for i, spot in enumerate(spots):
        code[spot:spot + 2] = len(code).to_bytes(2, "big")
        code += b"\x5b\x50\x90" + push(names[i]) + (b"\x01" if i % 3 else b"\x18") + b"\x80" + push(names[11]) + b"\x10\x15\x01\x90" + b"\x61\0\0\x56"
        ends.append(len(code) - 3)
    for spot in ends:
        code[spot:spot + 2] = len(code).to_bytes(2, "big")
    return bytes(code + b"\x5b" + bytes.fromhex("6001900380") + push(head, 2) + b"\x57\x50" + RETURN_TOP)


def straight(count=5000):
    """No jumps: `count` random instructions that never fault, on a stack of 17 to 60 words."""
    rng, code, depth = random.Random(4747), bytearray(), 0
    for _ in range(count):
        kind = rng.random()
        if depth < 17 or kind < 0.3 and depth < 60:
            size = rng.choice((1, 1, 1, 2, 4, 20, 32))
            code += push(rng.getrandbits(8 * size), size)
            depth += 1
        elif kind < 0.5 and depth < 60:
            code.append(0x80 + rng.randrange(16))
            depth += 1
        elif kind < 0.65:
            code.append(0x90 + rng.randrange(16))
        elif kind < 0.7:
            code += push(32 * rng.randrange(32), 2) + b"\x52"
            depth -= 1
        elif kind < 0.75:
            code += push(32 * rng.randrange(32), 2) + b"\x51"
            depth += 1
        elif kind < 0.78:
            code.append(rng.choice((0x15, 0x19)))
        else:
            code.append(rng.choice((1, 1, 1, 2, 2, 3, 3, 4, 6, 0x10, 0x11, 0x12, 0x14, 0x16, 0x16, 0x17, 0x18, 0x1b, 0x1c, 0x50)))
            depth -= 1
    code += b"\x18" * (depth - 1)
    return bytes(code) + RETURN_TOP


def case(name, code):
    status, left, out = run(code, 10**7)
    assert status == "success", name
    gas = 10**7 - left + 77
    assert run(code, gas) == (status, 77, out)
    return {"id": name, "fork": "Osaka", "code": "0x" + code.hex(), "gas": gas,
            "expected": {"status": status, "gasLeft": 77, "output": "0x" + out.hex()}}


def assemble(text):
    """Opcode names or hex bytes, `:name` for a JUMPDEST and `@name` for a PUSH2 of its position. #n pushes n."""
    names = dict(ISZERO=0x15, SHR=0x1c, KECCAK=0x20, CALLER=0x33, CALLDATALOAD=0x35, POP=0x50, MLOAD=0x51, MSTORE=0x52,
                 SLOAD=0x54, SSTORE=0x55, JUMPI=0x57, LT=0x10, EQ=0x14, ADD=1, SUB=3, LOG3=0xa3, CALL=0xf1, RETURN=0xf3,
                 REVERT=0xfd, **{f"DUP{i}": 0x7f + i for i in range(1, 17)}, **{f"SWAP{i}": 0x8f + i for i in range(1, 17)})
    out, marks, uses = bytearray(), {}, []
    for t in text.split():
        if t[0] == ":":
            marks[t[1:]] = len(out)
            out.append(0x5b)
        elif t[0] == "@":
            uses.append((len(out) + 1, t[1:]))
            out += b"\x61\0\0"
        elif t[0] == "#":
            out += push(int(t[1:], 0))
        else:
            out.append(names[t])
    for at, name in uses:
        out[at:at + 2] = marks[name].to_bytes(2, "big")
    return bytes(out)


# transfer(to, amount) in the shape of a compiled token: selector table, two mapping slots, a check and an event.
TOKEN = assemble("""#0 CALLDATALOAD #224 SHR DUP1 #0x095ea7b3 EQ @no JUMPI DUP1 #0x23b872dd EQ @no JUMPI DUP1 #0x70a08231 EQ @no JUMPI
    DUP1 #0xa9059cbb EQ @transfer JUMPI :no #0 #0 REVERT
    :transfer POP #4 CALLDATALOAD #36 CALLDATALOAD CALLER #0 MSTORE #0 #32 MSTORE #64 #0 KECCAK DUP1 SLOAD
    DUP3 DUP2 LT @no JUMPI DUP3 SWAP1 SUB SWAP1 SSTORE DUP2 #0 MSTORE #64 #0 KECCAK DUP1 SLOAD DUP3 ADD
    DUP1 SWAP2 SSTORE DUP2 #0 MSTORE DUP3 CALLER #0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef
    #32 #0 LOG3 #0 MSTORE #32 #0 RETURN""")
# Twenty transfers of 1, then return what the last one returned: the balance of the receiver.
ROOT = assemble(f"""#{0xa9059cbb << 224:#x} #0 MSTORE #0xdd #4 MSTORE #1 #36 MSTORE #20
    :next #32 #128 #68 #0 #0 #0xbb #100000 CALL ISZERO @bad JUMPI #1 SWAP1 SUB DUP1 @next JUMPI #32 #128 RETURN
    :bad #0 #0 REVERT""")


def hosted():
    """The output follows from the token. The gas left is what the engine at 6c9ff69 reports."""
    return {"id": "token-calls", "fork": "Osaka", "code": "0x" + ROOT.hex(), "token": "0x" + TOKEN.hex(), "gas": 200_000,
            "expected": {"status": "success", "gasLeft": HOSTED_GAS_LEFT, "output": "0x" + f"{20:064x}"}}


HOSTED_GAS_LEFT = 118_010


def cases():
    return [case(f.__name__, f()) for f in (wide, division, memory, branches, straight)]


if __name__ == "__main__":
    for c in cases():
        print(f"{c['id']:10} {len(c['code']) // 2 - 1:6} bytes {c['gas'] - 77:8} gas  {c['expected']['status']} {c['expected']['output']}")
