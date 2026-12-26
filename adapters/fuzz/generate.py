"""Make one whole transaction case from a seed, and sign it.

A case is {id, fork, env, pre, tx}. `row` turns it into the input that both engines read. `tx` keeps plain integers and
toy key numbers, so that a case can be changed and signed again. Contracts come from a small compiler that tracks the
stack height, because random bytes halt at once. Some are damaged afterwards. Needs the libraries of adapters/tx.
"""
from functools import lru_cache, partial
from pathlib import Path
import random
import re
import sys

ADAPTERS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ADAPTERS / "tx"), str(ADAPTERS / "state")]
from oracle import KEYS, LAYOUT, N, keccak, rlp

NAMES = """00 STOP 01 ADD 02 MUL 03 SUB 04 DIV 05 SDIV 06 MOD 07 SMOD 08 ADDMOD 09 MULMOD 0a EXP 0b SIGNEXTEND 10 LT 11 GT 12 SLT
13 SGT 14 EQ 15 ISZERO 16 AND 17 OR 18 XOR 19 NOT 1a BYTE 1b SHL 1c SHR 1d SAR 1e CLZ 20 KECCAK256 30 ADDRESS 31 BALANCE 32 ORIGIN
33 CALLER 34 CALLVALUE 35 CALLDATALOAD 36 CALLDATASIZE 37 CALLDATACOPY 38 CODESIZE 39 CODECOPY 3a GASPRICE 3b EXTCODESIZE
3c EXTCODECOPY 3d RETURNDATASIZE 3e RETURNDATACOPY 3f EXTCODEHASH 40 BLOCKHASH 41 COINBASE 42 TIMESTAMP 43 NUMBER 44 PREVRANDAO
45 GASLIMIT 46 CHAINID 47 SELFBALANCE 48 BASEFEE 49 BLOBHASH 4a BLOBBASEFEE 50 POP 51 MLOAD 52 MSTORE 53 MSTORE8 54 SLOAD 55 SSTORE
56 JUMP 57 JUMPI 58 PC 59 MSIZE 5a GAS 5b JUMPDEST 5c TLOAD 5d TSTORE 5e MCOPY 5f PUSH0 f0 CREATE f1 CALL f2 CALLCODE f3 RETURN
f4 DELEGATECALL f5 CREATE2 fa STATICCALL fd REVERT fe INVALID ff SELFDESTRUCT""".split()
OP = {name: int(code, 16) for code, name in zip(NAMES[::2], NAMES[1::2])}
OP |= {f"PUSH{n}": 0x5f + n for n in range(1, 33)} | {f"DUP{n}": 0x7f + n for n in range(1, 17)}
OP |= {f"SWAP{n}": 0x8f + n for n in range(1, 17)} | {f"LOG{n}": 0xa0 + n for n in range(5)}

# What to write on a fork that lacks an opcode. Both take and give the same number of words.
INSTEAD = {"TLOAD": "SLOAD", "TSTORE": "SSTORE", "MCOPY": "CALLDATACOPY", "CLZ": "NOT", "BLOBHASH": "NOT", "SLOTNUM": "GAS", "BLOBBASEFEE": "GAS",
           "BASEFEE": "GAS", "CHAINID": "GAS", "SELFBALANCE": "GAS", "RETURNDATASIZE": "CALLDATASIZE", "RETURNDATACOPY": "CALLDATACOPY",
           "EXTCODEHASH": "EXTCODESIZE", "SHL": "BYTE", "SHR": "BYTE", "SAR": "BYTE", "REVERT": "RETURN", "PUSH0": "PC"}

NULLARY = ("ADDRESS ORIGIN CALLER CALLVALUE CALLDATASIZE CODESIZE GASPRICE RETURNDATASIZE COINBASE TIMESTAMP NUMBER PREVRANDAO "
           "GASLIMIT CHAINID SELFBALANCE BASEFEE BLOBBASEFEE PC MSIZE GAS PUSH0 SLOTNUM").split()
BINARY = "ADD MUL SUB DIV SDIV MOD SMOD EXP SIGNEXTEND LT GT SLT SGT EQ AND OR XOR BYTE SHL SHR SAR".split()
BLOB_GAS = 131072
U64, U256 = (1 << 64) - 1, (1 << 256) - 1
MINER, EOA, ABSENT = (bytes([b]) * 20 for b in (0x2a, 0xe1, 0xab))
CONTRACTS = [bytes([0xc1 + n]) * 20 for n in range(4)]
SLOTS = (0, 1, 2, 3, 1 << 255)


@lru_cache(None)
def key(number):
    return KEYS.PrivateKey(number.to_bytes(32, "big"))


@lru_cache(None)
def address(number):
    """The account of a toy key. Key 1 sends, 2 to 5 sign authorizations."""
    return key(number).public_key.to_canonical_address()


@lru_cache(None)
def vectors():
    """Address, gas and input of each published precompile vector that the backend's own tests use."""
    text = (ADAPTERS / "precompile/tests/cli.rs").read_text()
    rows = re.findall(r'\("[^"]+", (0x[0-9a-f]+), (\d+), "([0-9a-f]*)"', text)
    assert {int(a, 16) for a, _, _ in rows} == {*range(1, 18), 0x100}
    return [(int(a, 16), int(gas), bytes.fromhex(data)) for a, gas, data in rows if len(data) < 2000]


def small(value):
    return value.to_bytes((value.bit_length() + 7) // 8, "big")


def hexed(data):
    return "0x" + data.hex()


def quantity(value):
    return hexed(small(value) or b"\0")


def created(sender, nonce):
    return keccak(rlp.encode([sender, small(nonce)]))[12:]


def deepest(name, byte):
    """How deep an EIP-8024 operand reaches below the top, or 0 if it is not allowed."""
    if name != "EXCHANGE":
        return 0 if 90 < byte < 128 else (byte + 145) % 256
    q, r = divmod(byte ^ 143, 16)
    return 0 if 81 < byte < 128 else r + 1 if q < r else 29 - q


class Code:
    """A program under construction. `height` is the number of stack words that belong to it at this point."""

    def __init__(self, rng, world, level, size):
        self.rng, self.world, self.level, self.left, self.rules = rng, world, level, size, world["rules"]
        self.bytes, self.height, self.loops, self.labels, self.uses, self.blobs = bytearray(), 0, 0, {}, [], []

    def op(self, name, takes=0, gives=0):
        assert self.height >= takes, name
        while name not in self.rules["opcodes"]:
            name = INSTEAD[name]
        self.bytes.append(self.rules["opcodes"][name])
        self.height += gives - takes

    def push(self, value):
        data = small(value)
        if self.rng.random() < 0.05:
            data = data.rjust(self.rng.randint(max(len(data), 1), 32), b"\0")
        elif not data and "PUSH0" not in self.rules["opcodes"]:
            data = b"\0"
        self.op(f"PUSH{len(data)}", 0, 1)
        self.bytes += data

    def refer(self, label):
        """PUSH2 of a position that is known at the end."""
        self.op("PUSH2", 0, 1)
        self.uses.append((len(self.bytes), label))
        self.bytes += b"\0\0"

    def mark(self, label):
        self.labels[label] = len(self.bytes)
        self.op("JUMPDEST")

    def blob(self, data):
        """Copy `data` from behind the code to memory, and return where it is."""
        at = self.rng.choice((0, 0, 32, 64, 7))
        label = object()
        self.blobs.append((label, data))
        self.push(len(data))
        self.refer(label)
        self.push(at)
        self.op("CODECOPY", 3)
        return at

    def finish(self):
        # A path may fall off the code, so STOP keeps it out of the data most of the time.
        if self.rng.random() < 0.9:
            self.bytes += b"\0"
        for label, data in self.blobs:
            self.labels[label] = len(self.bytes)
            self.bytes += data
        for at, label in self.uses:
            self.bytes[at:at + 2] = self.labels[label].to_bytes(2, "big")
        return bytes(self.bytes)

    def number(self):
        pick = self.rng
        return pick.choice((pick.randrange(4), pick.randrange(4), pick.randrange(300), pick.randrange(300), 1 << pick.randrange(256),
                            U256 - pick.randrange(40), pick.getrandbits(256)))

    def offset(self):
        pick = self.rng.random()
        self.push(self.rng.choice((0, 32, 64, 96, self.rng.randrange(200))) if pick < 0.97 else
                  self.rng.randrange(60000) if pick < 0.997 else self.number())

    def length(self):
        pick = self.rng.random()
        self.push(self.rng.choice((0, 1, 4, 32, 64, self.rng.randrange(100))) if pick < 0.97 else
                  self.rng.randrange(40000) if pick < 0.997 else self.number())

    def slot(self):
        self.push(self.rng.choice((0, 0, *SLOTS))) if self.rng.random() < 0.95 else self.word(1)

    def account(self):
        """Push an address, sometimes with junk above it."""
        pick = self.rng.random()
        if pick < 0.12:
            return self.op(self.rng.choice(("ADDRESS", "CALLER", "ORIGIN", "COINBASE")), 0, 1)
        if pick < 0.2:
            to = self.rng.choice(self.world["precompiles"]).to_bytes(20, "big")
        elif pick < 0.45:
            to = CONTRACTS[self.rng.randrange(len(CONTRACTS))]
        else:
            to = self.rng.choice(self.world["known"])
        self.push(int.from_bytes(to, "big") | (self.rng.getrandbits(96) << 160 if self.rng.random() < 0.05 else 0))

    def word(self, depth=0):
        """Push one word."""
        pick = self.rng.random()
        if depth > 2 or pick < 0.25:
            self.push(self.number())
        elif pick < 0.4:
            self.op(self.rng.choice([name for name in NULLARY if name in self.rules["opcodes"]]), 0, 1)
        elif pick < 0.45 and self.height:
            n = self.rng.randint(1, min(16, self.height))
            self.op(f"DUP{n}", n, n + 1)
        elif pick < 0.62:
            self.word(depth + 1)
            self.word(depth + 1)
            self.op(self.rng.choice(BINARY), 2, 1)
        elif pick < 0.66:
            self.word(depth + 1)
            self.op(self.rng.choice(("ISZERO", "NOT", "CLZ")), 1, 1)
        elif pick < 0.69:
            for _ in range(3):
                self.word(depth + 1)
            self.op(self.rng.choice(("ADDMOD", "MULMOD")), 3, 1)
        elif pick < 0.77:
            self.slot()
            self.op(self.rng.choice(("SLOAD", "TLOAD")), 1, 1)
        elif pick < 0.83:
            self.offset()
            self.op(self.rng.choice(("MLOAD", "CALLDATALOAD")), 1, 1)
        elif pick < 0.86:
            self.length()
            self.offset()
            self.op("KECCAK256", 2, 1)
        elif pick < 0.95:
            self.account()
            self.op(self.rng.choice(("BALANCE", "EXTCODESIZE", "EXTCODEHASH")), 1, 1)
        elif pick < 0.98:
            self.push(self.rng.choice((0, 1, 5, 6, self.number())))
            self.op("BLOBHASH", 1, 1)
        else:
            # No block hash is in the input. Only an ancestor in range needs one, and both engines then stop as unsupported.
            if self.rng.random() < 0.05:
                self.push(1)
                self.op("NUMBER", 0, 1)
                self.op("SUB", 2, 1)
            else:
                self.push(self.rng.choice((U256, 1 << 64, self.world["number"], self.world["number"] + 1)))
            self.op("BLOCKHASH", 1, 1)

    def keep(self):
        """Use up the word on top, usually where the result can see it."""
        pick = self.rng.random()
        if pick < 0.4 and not self.world["quiet"]:
            self.slot()
            self.op("SSTORE", 2)
        elif pick < 0.85:
            self.offset()
            self.op("MSTORE", 2)
        else:
            self.op("POP", 1)

    def value(self):
        self.push(self.rng.choice((0, 0, 0, 1, 1, 7, self.rng.randrange(2000), 1 << 90)))

    def gas(self):
        if self.rules["exactGas"] and self.rng.random() < 0.75:
            # More than there is ends the frame.
            return self.push(self.rng.choice((0, 700, 2300, 5000, 30000, 100000, self.rng.randrange(60000))))
        pick = self.rng.random()
        if pick < 0.6:
            self.op("GAS", 0, 1)
        elif pick < 0.7:
            self.push(U256)
        else:
            self.push(self.rng.choice((0, 700, 2300, 2301, 5000, 30000, 100000, self.rng.randrange(60000))))

    def call(self, name=None, target=None, data=None, gas=None):
        """Push the success of a call."""
        name = name or self.rng.choice(("CALL", "CALL", "CALLCODE", "DELEGATECALL", "STATICCALL"))
        name = name if name in self.rules["opcodes"] else "CALLCODE"
        self.length()
        self.offset()
        if data:
            self.push(data[1])
            self.push(data[0])
        else:
            self.length()
            self.offset()
        if name in ("CALL", "CALLCODE"):
            self.push(0) if self.world["quiet"] else self.value()
        if target is None:
            later = CONTRACTS[self.level + 1:]
            if self.world["recursive"] and self.rng.random() < 0.5:
                self.op("ADDRESS", 0, 1)
            elif later and self.rng.random() < 0.7:
                self.push(int.from_bytes(self.rng.choice(later), "big"))
            else:
                self.account()
        else:
            self.push(target)
        self.gas() if gas is None else self.push(gas)
        self.op(name, 7 if name in ("CALL", "CALLCODE") else 6, 1)

    def precompile(self):
        """Push the success of a call with a meaningful input, sometimes damaged."""
        to, gas, data = self.rng.choice(vectors())
        if to == 5 and self.rng.random() < 0.7:
            sizes = [self.rng.choice((0, 1, 2, 31, 32, 33, 40)) for _ in range(3)]
            data = b"".join(n.to_bytes(32, "big") for n in sizes) + self.rng.randbytes(sum(sizes))
            gas = 10000
        if data and self.rng.random() < 0.25:
            at = self.rng.randrange(len(data))
            data = self.rng.choice((data[:at], data + b"\0", data[:at] + self.rng.randbytes(1) + data[at + 1:]))
        gas = self.rng.choice((None, gas, gas, gas - 1, gas + self.rng.randrange(1000)))
        self.call(self.rng.choice(("CALL", "STATICCALL", "DELEGATECALL", "CALLCODE")), to, (self.blob(data), len(data)), gas)

    def create(self):
        """Push the address of a new contract, or 0."""
        init = initcode(self.rng, self.world, self.level + 1)
        at = self.blob(init)
        two = self.rng.random() < 0.5 and "CREATE2" in self.rules["opcodes"]
        if two:
            self.push(self.rng.choice((0, 0, 1, self.number())))
        self.push(len(init) if self.rng.random() < 0.98 else self.rng.choice(self.rules["initCode"]))
        self.push(at)
        self.value()
        self.op("CREATE2" if two else "CREATE", 4 if two else 3, 1)

    def statement(self, depth=0):
        """Something that leaves the stack as it was."""
        self.left -= 1
        if self.rules["stateGas"] and self.rng.random() < 0.12:
            return self.deep() if self.rng.random() < 0.4 or self.world["quiet"] else self.borrow()
        pick = self.rng.random()
        if pick < 0.14 and not self.world["quiet"]:
            self.push(self.rng.choice((0, 0, 1, 2, self.number()))) if self.rng.random() < 0.7 else self.word()
            self.slot()
            self.op("SSTORE", 2)
        elif pick < 0.2 and not self.world["quiet"]:
            self.word()
            self.slot()
            self.op("TSTORE", 2)
        elif pick < 0.26 and not self.world["quiet"]:
            # Read a slot, show it and change it, as a lock or a counter does.
            kind, slot = self.rng.choice("ST"), self.rng.choice((0, 0, *SLOTS))
            self.push(slot)
            self.op(kind + "LOAD", 1, 1)
            self.op("DUP1", 1, 2)
            self.offset()
            self.op("MSTORE", 2)
            self.push(1)
            self.op(self.rng.choice(("ADD", "XOR")), 2, 1)
            self.push(slot)
            self.op(kind + "STORE", 2)
        elif pick < 0.34:
            self.word()
            self.keep()
        elif pick < 0.37:
            self.word()
            self.offset()
            self.op("MSTORE8", 2)
        elif pick < 0.43:
            name = self.rng.choice(("MCOPY", "CALLDATACOPY", "CODECOPY", "EXTCODECOPY"))
            self.length()
            self.offset()
            self.offset()
            if name == "EXTCODECOPY":
                self.account()
            self.op(name, 4 if name == "EXTCODECOPY" else 3)
        elif pick < 0.46:
            # In range, unless the size is one too many.
            self.op("RETURNDATASIZE", 0, 1)
            if self.rng.random() < 0.05:
                self.push(1)
                self.op("ADD", 2, 1)
            self.push(0)
            self.offset()
            self.op("RETURNDATACOPY", 3)
        elif pick < 0.53 and not self.world["quiet"]:
            topics = self.rng.randrange(5)
            for _ in range(topics):
                self.word(2)
            self.length()
            self.offset()
            self.op(f"LOG{topics}", 2 + topics)
        elif pick < 0.7 and self.world["calls"] > 0 and not self.loops:
            self.world["calls"] -= 1
            # The second call to one contract sees what the first left, or must not see if it failed. So does a read after it.
            later = CONTRACTS[self.level + 1:]
            twice = later and self.rng.random() < 0.3
            target = int.from_bytes(self.rng.choice(later), "big") if twice else None
            for _ in range(1 + bool(twice)):
                self.call(target=target)
                self.keep()
            if self.rng.random() < 0.3:
                self.slot()
                self.op(self.rng.choice(("SLOAD", "TLOAD")), 1, 1)
                self.keep()
        elif pick < 0.75 and self.world["natives"] > 0 and not self.loops:
            self.world["natives"] -= 1
            self.precompile()
            self.keep()
        elif pick < 0.82 and self.world["creates"] > 0 and not self.loops and not self.world["quiet"] and self.level < 6:
            self.world["creates"] -= 1
            self.create()
            if self.rng.random() < 0.6:
                # Call the new contract twice at most, then keep its address.
                for _ in range(self.rng.randint(1, 2)):
                    n = self.rng.choice((0, 32))
                    self.push(n)
                    self.push(0)
                    self.push(n)
                    self.push(0)
                    self.value()
                    self.op("DUP6", 6, 7)
                    self.gas()
                    self.op("CALL", 7, 1)
                    self.op("POP", 1)
            self.keep()
        elif pick < 0.9 and depth < 2:
            other, end = object(), object()
            self.word()
            self.refer(other)
            self.op("JUMPI", 2)
            self.block(depth + 1)
            if self.rng.random() < 0.15:
                self.stop()
            self.refer(end)
            self.op("JUMP", 1)
            self.mark(other)
            self.block(depth + 1)
            self.mark(end)
        elif pick < 0.95 and depth < 2:
            again = object()
            self.push(self.rng.choice((1, 2, 3, 10, 40)))
            self.mark(again)
            self.loops += 1
            self.block(depth + 1)
            self.loops -= 1
            self.push(1)
            self.op("SWAP1", 2, 2)
            self.op("SUB", 2, 1)
            self.op("DUP1", 1, 2)
            self.refer(again)
            self.op("JUMPI", 2)
            self.op("POP", 1)
        else:
            count = self.rng.randint(1, 17)
            for _ in range(count):
                self.push(self.number())
            for _ in range(3):
                n = self.rng.randint(1, min(16, self.height - 1)) if self.height > 1 else 0
                if n:
                    self.op(f"SWAP{n}", n + 1, n + 1)
                n = self.rng.randint(1, min(16, self.height))
                self.op(f"DUP{n}", n, n + 1)
                self.op("XOR", 2, 1) if self.height > 1 else None
            while count:
                self.op("POP", 1)
                count -= 1

    def deep(self):
        """The EIP-8024 opcodes on more words than SWAP16 reaches, mostly with an operand that is allowed and in reach."""
        count = self.rng.choice((17, 18, 20, 31, 40, self.rng.randint(18, 236)))
        for n in range(count):
            self.push(n + 1)
        for _ in range(self.rng.randint(1, 4)):
            name, pick = self.rng.choice(("DUPN", "SWAPN", "EXCHANGE")), self.rng.random()
            self.op(name)
            self.height += name == "DUPN"
            allowed = [byte for byte in range(256) if 0 < deepest(name, byte) < count]
            self.bytes.append(self.rng.choice(allowed) if allowed and pick < 0.97 else self.rng.randrange(256))
            count += name == "DUPN"
        # The order of the words shows in the result.
        for _ in range(count - 1):
            self.op("SUB", 2, 1)
        self.keep()

    def borrow(self):
        """Pay for a slot, let another contract that shares the storage run, and empty the slot, so that a refill crosses frames."""
        slot, later = self.rng.choice(SLOTS), CONTRACTS[self.level + 1:]
        self.push(1)
        self.push(slot)
        self.op("SSTORE", 2)
        if later and self.world["calls"] > 0:
            self.world["calls"] -= 1
            self.call("DELEGATECALL", int.from_bytes(self.rng.choice(later), "big"))
            self.keep()
        if self.rng.random() < 0.6:
            self.push(0)
            self.push(slot)
            self.op("SSTORE", 2)

    def block(self, depth):
        for _ in range(self.rng.randint(0, 3)):
            if self.left > 0:
                self.statement(depth)

    def stop(self):
        """End the frame. The bytes after it are only reached by a jump, so the height stays."""
        height, pick = self.height, self.rng.random()
        if not self.level and pick > 0.5 and self.rng.random() < 0.6:
            # A failure of the first frame hides everything before it.
            pick = 0.3
        if pick < 0.12:
            self.op("STOP")
        elif pick < 0.5:
            # The whole memory, unless something large was touched.
            self.op("MSIZE", 0, 1) if self.rng.random() < 0.5 else self.length()
            self.push(0)
            self.op("RETURN", 2)
        elif pick < 0.72:
            self.length()
            self.offset()
            self.op("REVERT", 2)
        elif pick < 0.85:
            self.account()
            self.op("SELFDESTRUCT", 1)
        elif pick < 0.89:
            self.op("INVALID")
        elif pick < 0.92:
            self.push(self.number())
            self.op("JUMP", 1)
        elif pick < 0.94:
            # Until the gas or the stack ends.
            again = object()
            self.mark(again)
            if self.rng.random() < 0.5:
                self.op("PC", 0, 1)
            self.refer(again)
            self.op("JUMP", 1)
        elif pick < 0.96:
            self.bytes += bytes([OP["POP"]]) * (self.height + 1)
        else:
            self.bytes.append(self.rng.choice((0x0c, 0x21, 0x4b, 0xa5, 0xb0, 0xe6, 0xef, 0xf6)))
        self.height = height


def program(rng, world, level, size):
    code = Code(rng, world, level, size)
    while code.left > 0:
        code.statement()
    if rng.random() < 0.85:
        code.stop()
    return code.finish()


def initcode(rng, world, level):
    """Init code that mostly returns a small contract."""
    pick = rng.random()
    if pick < 0.1:
        return program(rng, world, level, rng.randint(1, 5))
    code = Code(rng, world, level, rng.randint(0, 3))
    while code.left > 0:
        code.statement()
    if pick < 0.12:
        # The largest runtime code, or one byte more.
        code.push(rng.choice(world["rules"]["code"]))
        code.push(0)
    else:
        runtime = rng.choice((b"", b"\xef", b"\0", None, None, None, None, None))
        if world["rules"]["stateGas"] and rng.random() < 0.3:
            # A contract that ends in the transaction that made it.
            gone = Code(rng, world, level + 1, 0)
            gone.account()
            gone.op("SELFDESTRUCT", 1)
            runtime = gone.finish()
        if runtime is None:
            runtime = program(rng, world, level + 1, rng.randint(1, 5))
        at = code.blob(runtime)
        code.push(len(runtime))
        code.push(at)
    code.op("RETURN", 2)
    return code.finish()


def damage(rng, code, opcodes):
    """Replace, insert, remove or repeat a few bytes."""
    code = bytearray(code)
    for _ in range(rng.randint(1, 3)):
        at, pick = rng.randrange(len(code) + 1), rng.randrange(4)
        code[at:at + (pick != 1)] = b"" if pick == 2 else code[at:at + 1] * 2 if pick == 3 else bytes([rng.choice(list(opcodes.values()))])
    return bytes(code)


def account(nonce=0, balance=0, code=b"", storage=()):
    return {"nonce": quantity(nonce), "balance": quantity(balance), "code": hexed(code),
            "storage": {quantity(k): quantity(v) for k, v in dict(storage).items()}}


def storage(rng):
    return {slot: rng.choice((1, 2, 5, rng.getrandbits(256) | 1)) for slot in SLOTS if rng.random() < 0.35}


def intrinsic(tx, fork="Osaka"):
    """The gas before the first instruction, and the least that a transaction pays."""
    return FORKS[fork]["intrinsic"](tx)


def prague_gas(tx):
    """From Prague on, with the EIP-7623 floor."""
    data = bytes.fromhex(tx["data"][2:])
    zeros = data.count(0)
    tokens = zeros + 4 * (len(data) - zeros)
    gas = 21000 + 4 * tokens + 25000 * len(tx.get("authorizationList", ()))
    gas += sum(2400 + 1900 * len(slots) for _, slots in tx.get("accessList", ()))
    if tx["to"] == "0x":
        gas += 32000 + 2 * ((len(data) + 31) // 32)
    return gas, 21000 + 10 * tokens


def older_gas(since, tx):
    """Before Prague, without a floor. EIP-2, 2028 and 3860 change it, and access lists come with Berlin."""
    data = bytes.fromhex(tx["data"][2:])
    zeros = data.count(0)
    gas = 21000 + 4 * zeros + (16 if since("Istanbul") else 68) * (len(data) - zeros)
    gas += sum(2400 + 1900 * len(slots) for _, slots in tx.get("accessList", ()))
    if tx["to"] == "0x":
        gas += 32000 * since("Homestead") + 2 * ((len(data) + 31) // 32) * since("Shanghai")
    return gas, gas


def amsterdam_gas(tx):
    """EIP-2780, 7976, 7981 and 8037. State gas comes later, and depends on the state."""
    data = bytes.fromhex(tx["data"][2:])
    zeros, lists = data.count(0), [len(slots) for _, slots in tx.get("accessList", ())]
    creates, own = tx["to"] == "0x", tx["to"] == hexed(address(tx["key"]))
    base = 12000 + (12000 if creates else 0 if own else 9000 if tx["value"] else 3000)
    listed = 64 * sum(20 + 32 * n for n in lists)
    gas = base + 4 * zeros + 16 * (len(data) - zeros) + 7816 * len(tx.get("authorizationList", ()))
    gas += listed + sum(2900 + 2000 * n for n in lists) + (2 * ((len(data) + 31) // 32) if creates else 0)
    return gas, base + 64 * len(data) + listed


def cost(tx):
    """What the sender must hold, or the most that an account can."""
    fee = tx["gasPrice"] if tx["type"] < 2 else tx["maxFeePerGas"]
    return min(U256, tx["gasLimit"] * fee + tx["value"] + BLOB_GAS * len(tx.get("blobVersionedHashes", ())) * tx.get("maxFeePerBlobGas", 0))


def authorization(rng, pre, tx):
    signer = rng.choice((1, 2, 2, 3, 4, 5))
    entry = pre.get(hexed(address(signer)))
    nonce = int(entry["nonce"], 16) if entry else 0
    # The sender's nonce is already raised when the list runs. A second tuple of one signer needs the next nonce.
    nonce += (signer == 1) + sum(a["key"] == signer for a in tx["authorizationList"])
    to = rng.choice((*CONTRACTS, *CONTRACTS, EOA, bytes(20), address(signer), address(3), b"\1".rjust(20, b"\0")))
    out = {"chainId": rng.choice((0, 1, 1, 1)), "address": hexed(to), "nonce": min(nonce, U64), "key": signer}
    pick = rng.random()
    if pick < 0.06:
        out["nonce"] = rng.choice((min(nonce + 1, U64), max(nonce - 1, 0), U64))
    elif pick < 0.09:
        out["chainId"] = rng.choice((2, U64))
    elif pick < 0.14:
        out["fault"] = rng.choice(("high-s", "parity", "zero-r", "other"))
    return out


# One reason to refuse a transaction each. A fault that does not fit the type returns False.
def fault_nonce_low(rng, case, sender):
    if case["tx"]["nonce"] >= U64:
        return False
    sender["nonce"] = quantity(case["tx"]["nonce"] + 1)


def fault_nonce_high(rng, case, sender):
    case["tx"]["nonce"] += rng.choice((1, 1000))


def fault_nonce_max(rng, case, sender):
    case["tx"]["nonce"] = U64
    sender["nonce"] = quantity(U64)


def fault_gas_low(rng, case, sender):
    case["tx"]["gasLimit"] = max(0, max(intrinsic(case["tx"], case["fork"])) - rng.choice((1, 1, 500, 21000)))


def fault_floor(rng, case, sender):
    tx = case["tx"]
    tx["data"] = "0x" + "11" * 1500
    low, floor = intrinsic(tx, case["fork"])
    if low >= floor:
        return False
    tx["gasLimit"] = rng.choice((low, floor - 1))


def fault_gas_cap(rng, case, sender):
    rules = FORKS[case["fork"]]
    case["tx"]["gasLimit"] = rules["gasCap"] + 1
    if rules["stateGas"]:
        case["env"]["currentGasLimit"] = quantity(rules["gasCap"] + rng.choice((0, 1)))


def fault_block_gas(rng, case, sender):
    case["env"]["currentGasLimit"] = quantity(max(0, case["tx"]["gasLimit"] - 1))


def fault_fee(rng, case, sender):
    case["env"]["currentBaseFee"] = quantity(min(U256, case["tx"]["gasPrice" if case["tx"]["type"] < 2 else "maxFeePerGas"] + 1))


def fault_priority(rng, case, sender):
    if case["tx"]["type"] < 2:
        return False
    case["tx"]["maxPriorityFeePerGas"] = case["tx"]["maxFeePerGas"] + 1


def fault_funds(rng, case, sender):
    sender["balance"] = quantity(max(0, cost(case["tx"]) - 1))


def fault_sender_code(rng, case, sender):
    sender["code"] = rng.choice(("0x00", "0x00", "0xef01", "0xef0100" + "c1" * 21))


def fault_chain(rng, case, sender):
    case["tx"]["chainId"] = rng.choice((0, 2, U64))


def fault_width(rng, case, sender):
    """One integer too many bits. REVM's decoder has narrower prices than the protocol and calls that a limit."""
    tx = case["tx"]
    names = ["nonce", "gasLimit", "value", *(n for n in ("gasPrice", "maxFeePerGas", "maxFeePerBlobGas") if n in tx)]
    if tx.get("authorizationList") and rng.random() < 0.5:
        rng.choice(tx["authorizationList"])["nonce"] = 1 << 64
    else:
        name = rng.choice(names)
        tx[name] = 1 << (64 if name in ("nonce", "gasLimit") else rng.choice((255, 256)))


def fault_signature(rng, case, sender):
    case["tx"]["fault"] = rng.choice(("high-s", "parity", "zero-r", "zero-s"))


def fault_init_size(rng, case, sender):
    tx = case["tx"]
    if tx["type"] > 2:
        return False
    tx |= {"to": "0x", "data": "0x" + "00" * max(FORKS[case["fork"]]["initCode"])}
    tx["gasLimit"] = max(1 << 20, *intrinsic(tx, case["fork"]))


def fault_target(rng, case, sender):
    if case["tx"]["type"] < 3:
        return False
    case["tx"]["to"] = "0x"
    case["tx"]["gasLimit"] += 33000


def fault_blob(rng, case, sender):
    tx = case["tx"]
    if tx["type"] != 3:
        return False
    pick = rng.randrange(4)
    if pick == 0:
        tx["blobVersionedHashes"] = []
    elif pick == 1:
        tx["blobVersionedHashes"] = ["0x01" + "00" * 31] * rng.choice((7, 9, 10))
    elif pick == 2:
        tx["blobVersionedHashes"][-1] = rng.choice(("0x00", "0x02")) + "00" * 31
    else:
        case["env"]["currentExcessBlobGas"] = quantity(120_000_000)
        tx["maxFeePerBlobGas"] = 1
    sender["balance"] = quantity(10 ** 30)


def fault_no_authorization(rng, case, sender):
    if case["tx"]["type"] != 4:
        return False
    case["tx"]["authorizationList"] = []


def fault_bytes(rng, case, sender):
    """The signed bytes themselves are damaged. `at` counts from the end if it is negative."""
    case["tx"]["damage"] = [rng.choice(("cut", "add", "flip")), rng.randrange(-80, 80), rng.randrange(1, 256)]


FAULTS = [f for name, f in list(globals().items()) if name.startswith("fault_")]


def past_the_budget(rng, case, sender):
    """Calldata that costs more ordinary gas than one transaction may spend, although the gas limit allows it."""
    tx, rules = case["tx"], FORKS[case["fork"]]
    if tx["to"] == "0x" or rng.random() < 0.7:
        return False
    tx["data"] = "0x" + "00" * (rules["budget"] // 64)
    tx["gasLimit"] = max(intrinsic(tx, case["fork"])) + rng.choice((0, 10 ** 6))
    case["env"]["currentGasLimit"] = quantity(120_000_000)


# Everything that depends on the fork. A new one needs an entry here, a name in eels.py, and engines that accept it.
#   lastType   the highest transaction type
#   blobs      the most in one transaction, or in a block before that limit
#   gasCap     the highest gas limit
#   budget     the most ordinary gas in a transaction
#   stateGas   whether EIP-8037 holds: a gas limit above the budget is a reserve for state
#   code       sizes at and around the limit for a new contract, and initCode the same for its init code
#   lacks      the block's fields that the fork does not have
#   exactGas   whether a call fails if it asks for more gas than there is (before EIP-150)
#   namesChain whether a legacy signature may name its chain, and highS whether s may be over half the order
OSAKA = {"opcodes": OP, "precompiles": [*range(1, 18), 0x100], "lastType": 4, "blobs": 6, "gasCap": 1 << 24, "budget": 1 << 24,
         "code": (24576, 24577), "initCode": (49152, 49153), "lacks": ("slotNumber",), "intrinsic": prague_gas, "faults": FAULTS, "stateGas": False,
         "exactGas": False, "namesChain": True, "highS": False}
OLDER = "Frontier Homestead TangerineWhistle SpuriousDragon Byzantium ConstantinopleFix Istanbul Berlin London Paris Shanghai Cancun Prague".split()
ARRIVED = {"Homestead": "DELEGATECALL", "Byzantium": "STATICCALL REVERT RETURNDATASIZE RETURNDATACOPY", "ConstantinopleFix": "SHL SHR SAR CREATE2 EXTCODEHASH",
           "Istanbul": "CHAINID SELFBALANCE", "London": "BASEFEE", "Shanghai": "PUSH0", "Cancun": "TLOAD TSTORE MCOPY BLOBHASH BLOBBASEFEE"}


def older(fork):
    """The entry of a fork before Osaka: what came later is missing."""
    since = lambda first: OLDER.index(fork) >= OLDER.index(first)
    late = {"CLZ", *(name for first, names in ARRIVED.items() if not since(first) for name in names.split())}
    fields = {"currentBaseFee": "London", "currentRandom": "Paris", "currentExcessBlobGas": "Cancun"}
    # A fault that breaks no rule of the fork is no fault.
    lost = {fault_gas_cap} | ({fault_floor} if not since("Prague") else set()) | ({fault_init_size} if not since("Shanghai") else set())
    lost |= {fault_fee} if not since("London") else set()
    return OSAKA | {
        "opcodes": {name: byte for name, byte in OP.items() if name not in late},
        "precompiles": [*range(1, 18 if since("Prague") else 11 if since("Cancun") else 10 if since("Istanbul") else 9 if since("Byzantium") else 5)],
        "lastType": sum(map(since, ("Berlin", "London", "Cancun", "Prague"))), "blobs": 9 if since("Prague") else 6, "gasCap": U64,
        # Nothing limits a contract before EIP-170.
        "code": (24576, 24577) if since("SpuriousDragon") else (3, 24577, 30000), "lacks": ("slotNumber", *(f for f, at in fields.items() if not since(at))),
        "intrinsic": prague_gas if since("Prague") else partial(older_gas, since), "faults": [f for f in FAULTS if f not in lost],
        "exactGas": not since("TangerineWhistle"), "namesChain": since("SpuriousDragon"), "highS": not since("Homestead")}


FORKS = {name: older(name) for name in OLDER} | {
    "Osaka": OSAKA,
    "Amsterdam": OSAKA | {
        "stateGas": True, "opcodes": OP | {"SLOTNUM": 0x4b, "DUPN": 0xe6, "SWAPN": 0xe7, "EXCHANGE": 0xe8}, "gasCap": (1 << 32) - 1, "lacks": (),
        "code": (300, 5000, 24577, 65536, 65537), "initCode": (49153, 131072, 131073), "intrinsic": amsterdam_gas, "faults": [*FAULTS, past_the_budget]},
}


def world_for(rng, number):
    recursive = rng.random() < 0.12
    known = [EOA, ABSENT, MINER, *(address(n) for n in range(1, 6)), created(address(1), 0), *(created(c, 1) for c in CONTRACTS)]
    return {"recursive": recursive, "calls": 0, "natives": 0 if recursive else rng.choice((0, 1, 2, 3)), "creates": 0,
            "quiet": False, "known": known, "number": number}


def before_osaka(rng, rules, env, pre, tx):
    """What only an older block, state or signature can have."""
    if "currentRandom" in rules["lacks"]:
        env["currentDifficulty"] = quantity(rng.choice((1, 0x20000, 1 << 55)))
        # Empty accounts, which a touch deletes since EIP-161. Mainnet has a rule for account 3 alone.
        for at in (b"\3".rjust(20, b"\0"), b"\2".rjust(20, b"\0"), EOA, MINER, ABSENT):
            if rng.random() < 0.15:
                pre[hexed(at)] = account()
    if not rules["namesChain"]:
        tx["protected"] = rng.random() < 0.05
    if rules["highS"] and rng.random() < 0.2:
        tx["fault"] = "high-s"
    if "currentBaseFee" in rules["lacks"] and rng.random() < 0.15:
        tx["gasPrice"] = 0


def make(seed, index, fork="Osaka", faults=0):
    rng, rules = random.Random(f"{seed}:{index}"), FORKS[fork]
    number = rng.choice((1, 300, 1000))
    world = world_for(rng, number) | {"rules": rules}
    # A recursive or repeated call to a precompile costs the bridge one engine run each.
    world["precompiles"] = [4] if world["recursive"] else rules["precompiles"]
    base = rng.choice((7, 7, 1000, 1))
    env = {"currentCoinbase": hexed(rng.choice((MINER,) * 12 + (address(1), CONTRACTS[1], EOA, address(2)))),
           "currentGasLimit": quantity(rng.choice((60_000_000, 1 << 24, 120_000_000))), "currentNumber": quantity(number),
           "currentTimestamp": quantity(rng.choice((1000, 1_800_000_000))), "currentRandom": hexed(rng.randbytes(32)),
           "currentDifficulty": "0x00", "currentBaseFee": quantity(base),
           "currentExcessBlobGas": quantity(rng.choice((0, 0, BLOB_GAS, 10_000_000, 50_000_000)))}
    # Zero to eight bytes.
    seen = bytes.fromhex(env["currentRandom"][2:])
    env["slotNumber"] = quantity(int.from_bytes(seen[1:1 + seen[0] % 9], "big"))
    env = {name: value for name, value in env.items() if name not in rules["lacks"]}
    pre = {}
    for level, at in enumerate(CONTRACTS):
        # The first contract is the usual target, so it does the most.
        world |= {"calls": rng.randint(1, 3) + 2 * (not level), "creates": rng.choice((0, 0, 1, 2)), "quiet": rng.random() < (0.2 if level else 0.05)}
        code = program(rng, world, level, rng.randint(2, 12) if level else rng.randint(4, 24))
        if rng.random() < 0.12:
            code = damage(rng, code, rules["opcodes"])
        elif rng.random() < 0.02:
            code = rng.randbytes(rng.randint(1, 60))
        pre[hexed(at)] = account(rng.choice((1, 1, 1, 2, 127, 128, U64 - 1, U64)), rng.choice((0, 5, 10 ** 6)), code, storage(rng))
    if rng.random() < 0.7:
        pre[hexed(EOA)] = account(rng.randrange(2), 1)
    if rng.random() < 0.1:
        pre[hexed(MINER)] = account(0, 5)
    # Before EIP-7702 no account has such code.
    delegates = rules["lastType"] == 4
    for signer in range(2, 6):
        if rng.random() < 0.6:
            to = rng.choice((*CONTRACTS, address(rng.randint(2, 5)), EOA, b"\2".rjust(20, b"\0")))
            nonce = rng.choice((1, 2, U64))
            pre[hexed(address(signer))] = account(nonce, rng.choice((0, 9)), *((b"\xef\x01\0" + to, storage(rng)) if rng.random() < 0.6 and delegates else ()))
    nonce = rng.choice((0, 0, 1, 127, 128, 256, 70000))
    if rng.random() < 0.08:
        # Something already sits where a contract would be created: a balance alone does not collide.
        at = rng.choice((created(address(1), nonce), created(CONTRACTS[0], int(pre[hexed(CONTRACTS[0])]["nonce"], 16))))
        pre[hexed(at)] = rng.choice((account(0, 3), account(1, 0), account(1, 0, b"\0"), account(0, 1, b"", {1: 1})))

    kind = rng.choice([n for n in (0, 1, 2, 2, 3, 4, 4) if n <= rules["lastType"]])
    pick = rng.random()
    to = rng.choice((CONTRACTS[0],) * 8 + (CONTRACTS[1],) * 2) if pick < 0.75 else rng.choice(
        (EOA, ABSENT, MINER, address(1), address(2), address(2), address(3), rng.choice(rules["precompiles"]).to_bytes(20, "big")))
    data = rng.choice((b"", rng.randbytes(4), rng.randbytes(rng.randrange(200)), bytes(rng.randrange(100)), rng.randbytes(1200)))
    if pick > 0.88 and kind < 3:
        to = b""
        world |= {"calls": 2, "creates": 1, "quiet": False}
        data = initcode(rng, world, 0)
        if rules["stateGas"] and rng.random() < 0.02:
            data = data.ljust(rng.choice((49153, 131072)), b"\0")
    elif int.from_bytes(to, "big") in rules["precompiles"]:
        data = rng.choice([v[2] for v in vectors() if v[0] == int.from_bytes(to, "big")])
    tx = {"type": kind, "key": 1, "chainId": 1, "nonce": nonce, "gasLimit": 0, "to": hexed(to),
          "value": rng.choice((0, 0, 0, 1, 1000, 10 ** 15)), "data": hexed(data)}
    fee, tip = base + rng.choice((0, 1, 1, 50)), rng.choice((0, 1, 1, 100))
    tx |= {"gasPrice": fee} if kind < 2 else {"maxFeePerGas": fee, "maxPriorityFeePerGas": min(fee, tip)}
    if kind == 0:
        tx["protected"] = rng.random() < 0.7
    else:
        tx["accessList"] = [[hexed(rng.choice((*CONTRACTS, *world["known"], b"\4".rjust(20, b"\0")))),
                             [hexed(s.to_bytes(32, "big")) for s in rng.choices(SLOTS, k=rng.randrange(4))]]
                            for _ in range(rng.choice((0, 0, 1, 2, 4)))]
    if kind == 3:
        tx |= {"maxFeePerBlobGas": rng.choice((100_000, 1 << 40)), "blobVersionedHashes": [
            "0x01" + rng.randbytes(31).hex() for _ in range(rng.choice((1, 2, rules["blobs"])))]}
    if kind == 4:
        tx["authorizationList"] = []
        for _ in range(rng.choice((1, 1, 2, 3, 5))):
            tx["authorizationList"].append(authorization(rng, pre, tx))
    least = max(intrinsic(tx, fork))
    # Mostly enough. `edges` in fuzz.py runs a share of the cases again with less.
    tx["gasLimit"] = min(rules["budget"], least + rng.choice((rng.choice((0, 1, 2300, 2301)), rng.randrange(3000), rng.randrange(100_000), 500_000, 1_000_000, 1_000_000,
                                                              2_000_000, 2_000_000, 3_000_000, 5_000_000, rules["budget"])))
    if rules["stateGas"] and kind == 4 and rng.random() < 0.3:
        # Around the end of the delegations. One costs 227,790 for a new account and 44,190 for an old one that had none.
        tx["gasLimit"] = least + sum(rng.choice((0, 44_190, 227_790)) for _ in tx["authorizationList"]) + rng.choice((0, 183_600)) + rng.randrange(6000)
    elif rules["stateGas"] and rng.random() < 0.35:
        # A reserve, around the price of a slot, an account and a delegation, for a few of them, or for the largest contract.
        price = rng.choice((97920, 183600, 218790))
        tx["gasLimit"] = rules["budget"] + rng.choice((0, 1, price - 1, price, price + 1, rng.randrange(400_000), rng.randrange(2_000_000),
                                                       2_000_000, 110_000_000, rules["gasCap"] - rules["budget"]))
        if to == b"" and rng.random() < 0.2:
            # Only the largest contract that this can pay for: PUSH3 size, PUSH0, RETURN.
            tx |= {"data": "0x62" + rng.choice(rules["code"]).to_bytes(3, "big").hex() + "5ff3", "gasLimit": rules["budget"] + rng.choice((0, 5_000_000, 110_000_000))}
        env["currentGasLimit"] = quantity(max(int(env["currentGasLimit"], 16), tx["gasLimit"]))
    if fork in OLDER:
        before_osaka(rng, rules, env, pre, tx)
    sender = account(nonce, rng.choice((10 ** 20, 10 ** 20, 10 ** 20, cost(tx))))
    if rng.random() < 0.08 and delegates:
        sender["code"] = hexed(b"\xef\x01\0" + rng.choice(CONTRACTS))
    pre[hexed(address(1))] = sender
    case = {"id": f"{seed}:{index}", "fork": fork, "env": env, "pre": pre, "tx": tx}
    if faults or rng.random() < 0.13:
        for _ in range(faults or rng.choice((1, 1, 1, 1, 2))):
            while rng.choice(rules["faults"])(rng, case, sender) is False:
                pass
    return case


def sign(number, message, fault):
    """Parity, r and s of a toy key, changed as `fault` says."""
    parity, r, s = key(number).sign_msg_hash(keccak(message)).vrs
    if fault == "high-s":
        return 1 - parity, r, N - s
    if fault == "other":
        r += 1
    return parity + 2 * (fault == "parity"), 0 if fault == "zero-r" else r, 0 if fault == "zero-s" else s


def encode(tx):
    """The signed bytes."""
    kind, fields = tx["type"], []
    for name in LAYOUT[kind][:-3]:
        value = tx[name]
        if name == "accessList":
            value = [[bytes.fromhex(a[2:]), [bytes.fromhex(s[2:]) for s in slots]] for a, slots in value]
        elif name == "blobVersionedHashes":
            value = [bytes.fromhex(h[2:]) for h in value]
        elif name == "authorizationList":
            items = [([small(a["chainId"]), bytes.fromhex(a["address"][2:]), small(a["nonce"])], a) for a in value]
            value = [item + [small(n) for n in sign(a["key"], b"\5" + rlp.encode(item), a.get("fault"))] for item, a in items]
        else:
            value = bytes.fromhex(value[2:]) if isinstance(value, str) else small(value)
        fields.append(value)
    prefix = bytes([kind]) if kind else b""
    # A wrong chain id needs the EIP-155 form.
    protected = not kind and (tx["protected"] or tx["chainId"] != 1)
    parity, r, s = sign(tx["key"], prefix + rlp.encode(fields + ([small(tx["chainId"]), b"", b""] if protected else [])), tx.get("fault"))
    v = parity if kind else parity + (35 + 2 * tx["chainId"] if protected else 27)
    raw = bytearray(prefix + rlp.encode(fields + [small(v), small(r), small(s)]))
    if "damage" in tx:
        how, at, byte = tx["damage"]
        at %= len(raw)
        if how == "flip":
            raw[at] ^= byte
        else:
            raw[at:at + (how == "cut")] = b"" if how == "cut" else bytes([byte])
    return bytes(raw)


def row(case):
    """What the engines read."""
    return {**{k: case[k] for k in ("id", "fork", "env", "pre")}, "txbytes": hexed(encode(case["tx"]))}
