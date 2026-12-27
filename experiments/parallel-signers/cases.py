"""Blocks with faults, made from the bytes of `mixed`. Nothing is signed here: a wrong nonce is a real transaction in the wrong place, and a
wrong signature has an r that no point has. The names are those of EELS, and the words those of the REVM program."""
FIELD = 2**256 - 2**32 - 977  # secp256k1: y^2 = x^3 + 7
SIGNATURE = ("INVALID_SIGNATURE_VRS", "INVALID_SIGNATURE_VRS")
TOO_HIGH, TOO_LOW = ("NONCE_MISMATCH_TOO_HIGH", "nonce"), ("NONCE_MISMATCH_TOO_LOW", "nonce")
FUNDS = ("INSUFFICIENT_ACCOUNT_FUNDS", "lack of funds")
BASE_FEE = ("INVALID_BASEFEE_PER_GAS", "INVALID_BASEFEE_PER_GAS")


def has_point(x):
    return pow(x**3 + 7, (FIELD - 1) // 2, FIELD) == 1


def decode(raw):
    """RLP that is known to be right: bytes, or a list of items."""
    def item(at):
        head = raw[at]
        if head < 0x80:
            return raw[at:at + 1], at + 1
        base = 0xc0 if head >= 0xc0 else 0x80
        size, start = head - base, at + 1
        if size > 55:
            start += size - 55
            size = int.from_bytes(raw[at + 1:start], "big")
        end = start + size
        if base == 0x80:
            return raw[start:end], end
        out = []
        while start < end:
            value, start = item(start)
            out.append(value)
        return out, end
    value, end = item(0)
    assert end == len(raw)
    return value


def encode(value):
    if isinstance(value, bytes):
        if len(value) == 1 and value[0] < 0x80:
            return value
        body, base = value, 0x80
    else:
        body, base = b"".join(map(encode, value)), 0xc0
    if len(body) < 56:
        return bytes([base + len(body)]) + body
    size = number(len(body))
    return bytes([base + 55 + len(size)]) + size + body


def number(n):
    return n.to_bytes((n.bit_length() + 7) // 8, "big")


def fields(tx):
    """The items of a transaction. A legacy one is a list in the block, and another a byte string that starts with its type."""
    return tx if isinstance(tx, list) else decode(tx[1:])


def nonce(tx):
    return int.from_bytes(fields(tx)[0 if isinstance(tx, list) else 1], "big")


def unsigned(tx):
    """`tx` with an r for which there is no signer. Only the curve arithmetic finds that."""
    bad = next(x for x in range(1, 100) if not has_point(x))
    items = [*fields(tx)]
    items[-2] = number(bad)
    return items if isinstance(tx, list) else tx[:1] + encode(items)


def delegation():
    """A type 4 transaction of a sender that nobody knows, with three authorities. The second has no signer."""
    good, bad = (next(x for x in range(1, 100) if has_point(x) == want) for want in (True, False))
    authority = lambda r: [number(1), b"\x11" * 20, b"", b"", number(r), number(1)]
    return b"\x04" + encode([number(1), b"", number(2), number(9), number(200_000), b"\x22" * 20, b"", b"", [],
                             [authority(good), authority(bad), authority(good)], b"", number(good), number(1)])


def blocks(raw):
    """`early`, `header`, and the blocks with one or two faults: a name, the bytes, and why each program refuses it."""
    whole = decode(raw)
    txs = whole[1]
    late = max(txs, key=nonce)
    assert nonce(late) > 0 and len(txs) > 8

    def with_(edits, base_fee=None):
        header, body = [*whole[0]], [*txs]
        for at, tx in edits:
            body[at] = tx
        if base_fee is not None:
            header[15] = number(base_fee)
        return encode([header, body, *whole[2:]])

    def faults(at):
        return {"signature": (unsigned(txs[at]), SIGNATURE), "nonce": (late, TOO_HIGH) if at == 0 else (txs[0], TOO_LOW),
                "delegation": (delegation(), FUNDS)}

    last = len(txs) - 1
    both = [(f"{name} at {at}", with_([(at, tx)]), why) for at in (0, last) for name, (tx, why) in faults(at).items()]
    for first, second in ((0, 1), (0, last), (last // 2, last), (last - 1, last)):
        for one, (tx, why) in faults(first).items():
            for two, (other, _) in faults(second).items():
                both.append((f"{one} at {first}, {two} at {second}", with_([(first, tx), (second, other)]), why))
    fee = int.from_bytes(whole[0][15], "big")
    return ("early", with_([(0, late)]), TOO_HIGH), ("header", with_([], fee + 1), BASE_FEE), both
