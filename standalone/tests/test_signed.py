"""Checks of the standalone signed executable at its command line, without environment and traced by strace.

    BEVM_SIGNED=/path/to/executable python3 -B -m unittest standalone.tests.test_signed

Needs Python's standard library only. A missing executable is a failure, not a skip. Set STATE_REFERENCE to pinned REVM
to compare the complete chain 1 replies too. Gas and balances are worked by hand from the EIPs. Precompile inputs, costs
and outputs are those of adapters/precompile/tests/cli.rs, which names the independent source of each.
"""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests import test_rejection_order as order, test_state_exec as execution, test_typed_execution as typed_execution
from tests.test_tx import frozen

ROOT = Path(__file__).resolve().parents[2]
VECTORS = json.loads(Path(__file__).with_name("vectors.json").read_text())
CHAINS = {"1": 1, "1337": 1337, "max": 2**64 - 1}
SENDER, *SIGNERS = (VECTORS["addresses"][str(k)] for k in range(1, 5))
ENV, MINER, TARGET, REFERENCE = execution.ENV, execution.MINER, execution.TARGET, execution.REFERENCE
DELEGATE, DESIGNATOR = "0x" + "22" * 20, "0xef0100" + "22" * 20
account, plain = execution.account, execution.plain
RICH = 10**9
GAS = 1 << 24
SHAPES = {name: {n: (int(a, 16), int(g), i, None if o == "None" else o[6:-2]) for n, a, g, i, o in re.findall(
    r'^    \("([^"]+)", (0x[0-9a-f]+), (\d+), "([0-9a-f]*)", (None|Some\("[0-9a-f]*"\))\),$', text, re.M)}
    for name, text in zip(("valid", "edge"), re.split(r"const (?:VALID|EDGE)", (ROOT / "adapters/precompile/tests/cli.rs").read_text())[1:])}
OSAKA = {*range(1, 18), 256}
# SSTORE(0, CHAINID), then return CHAINID: 2 + 2 + 22100, 2 + 2 + 6, 3 + 2.
CHAINID, CHAINID_GAS = "0x465f55465f5260205ff3", 22119
command = []


def setUpModule():
    binary = os.environ.get("BEVM_SIGNED")
    assert binary, "Set BEVM_SIGNED to the standalone executable"
    folder = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(folder.cleanup)
    done = trace("command", binary, folder.name + "/trace")
    assert done.returncode == 0, done.stderr
    command[:] = shlex.split(done.stdout)
    # Runs before the folder goes, so it covers the runs of every test.
    unittest.addModuleCleanup(check_trace, folder.name + "/trace")


def trace(*args):
    return subprocess.run(["bash", Path(__file__).with_name("trace.sh"), *args], text=True, capture_output=True)


def check_trace(folder):
    done = trace("check", folder)
    assert done.returncode == 0, done.stderr


def start(text, *args):
    return subprocess.run([*command, *args], input=text, text=True, capture_output=True, timeout=120)


def signed(rows, *args):
    done = start("".join(json.dumps(r) + "\n" for r in rows), *args)
    assert done.returncode == 0, (done.returncode, done.stderr)
    replies = [json.loads(line) for line in done.stdout.splitlines()]
    assert [r["id"] for r in replies] == [r["id"] for r in rows], "replies are missing, extra or out of order"
    return replies


def on(chain):
    return () if chain == 1 else ("--chain-id", str(chain))


def case(i, txbytes, code="0x", **pre):
    return {"id": i, "fork": "Osaka", "env": ENV, "txbytes": txbytes,
            "pre": {SENDER: account("0x00", hex(RICH)), TARGET: account("0x01", "0x64", code), **pre}}


def reason(reply):
    return reply["status"], reply.get("reason", "").removeprefix("TransactionException.")


def push(n, size=4):
    return f"{0x5f + size:02x}{n:0{2 * size}x}"


def call(address, gas, size=0, value=0, op="f1"):
    """Call with `size` bytes of memory from 0 as input and leave the flag on the stack."""
    return "5f5f" + push(size) + "5f" + (push(value, 1) if op in ("f1", "f2") else "") + push(address, 20) + push(gas) + op


def forward(address, gas, data, op="f1"):
    """A contract that copies `data` from its own code, calls `address` and returns flag, length and return data."""
    tail = call(address, gas, len(data) // 2, op=op) + "5f523d6020523d5f60403e3d6040015ff3"
    head = lambda offset: push(len(data) // 2) + push(offset) + "5f39"
    return "0x" + head(len(head(0) + tail) // 2) + tail + data


def returned(flag, data):
    return "0x" + f"{flag:064x}{len(data) // 2:064x}" + data


class Chains(unittest.TestCase):
    def test_every_type_runs_on_the_configured_chain(self):
        for name, chain in CHAINS.items():
            txs = VECTORS["chains"][name]
            pre = {DELEGATE: account("0x01", "0x00", CHAINID), **{a: account("0x00", "0x01") for a in SIGNERS}}
            rows = [case(kind, tx, CHAINID, **pre) for kind, tx in txs.items()]
            for row, reply in zip(rows, signed(rows, *on(chain)), strict=True):
                with self.subTest(chain=chain, kind=row["id"]):
                    self.check(row, reply, chain, pre)

    def check(self, row, reply, chain, pre):
        kind = row["id"]
        gas, price, blob, post = 21000 + CHAINID_GAS, 8, 0, {a: (0, 1, "0x", {}) for a in SIGNERS}
        if kind in ("legacy", "type 1"):
            price = 9
        if kind == "type 3":
            blob = 1 << 17
        if kind == "type 4":
            # The third tuple names chain 2. It is skipped but charged. Two refunds of 12500 stop at a fifth of the gas.
            gas += 75000
            gas -= min(25000, gas // 5)
            post |= {a: (1, 1, DESIGNATOR, {}) for a in SIGNERS[:2]}
        post |= {SENDER: (1, RICH - gas * price - blob, "0x", {}), MINER: (0, gas * (price - 7), "0x", {}),
                 TARGET: (1, 100, CHAINID, {0: chain}), DELEGATE: (1, 0, CHAINID, {})}
        self.assertEqual(plain(reply), {"id": kind, "status": "accepted", "success": True, "gasUsed": gas,
                                        "output": f"0x{chain:064x}", "logs": [], "post": post})

    def test_another_chain_is_refused(self):
        for name, configured in (("1", 1337), ("1337", 1), ("max", 1), ("1", 2**64 - 1), ("max", 2**64 - 2)):
            rows = [case(kind, tx) for kind, tx in VECTORS["chains"][name].items()]
            with self.subTest(signed=name, configured=configured):
                self.assertEqual({reason(r) for r in signed(rows, *on(configured))}, {("invalid", "INVALID_CHAINID")})

    def test_an_unprotected_transaction_runs_on_any_chain(self):
        for chain in CHAINS.values():
            with self.subTest(chain):
                (reply,) = signed([case("a", VECTORS["unprotected"], CHAINID)], *on(chain))
                self.assertEqual((reply["status"], reply.get("output")), ("accepted", f"0x{chain:064x}"))

    def test_the_default_is_chain_1(self):
        rows = [case("a", VECTORS["chains"]["1"]["type 2"], CHAINID)]
        self.assertEqual(signed(rows), signed(rows, "--chain-id", "1"))

    def test_the_blob_fraction_sets_the_price(self):
        # By the EIP-4844 formula this excess costs 2 at Osaka's fraction and 1 at BPO2's. The transaction offers 1.
        row = case("a", VECTORS["chains"]["1"]["type 3"], "0x4a5f5260205ff3")
        row["env"] = dict(ENV, currentExcessBlobGas=hex(5007716))
        for args in ((), ("--blob-fraction", "5007716")):
            self.assertEqual(reason(*signed([row], *args)), ("invalid", "INSUFFICIENT_MAX_FEE_PER_BLOB_GAS"))
        (reply,) = signed([row], "--blob-fraction", "11684671")
        self.assertEqual((reply["status"], reply.get("output")), ("accepted", f"0x{1:064x}"))

    def test_rejection_order(self):
        rows = [case(name, "0x" + tx) for name, (tx, _) in order.CASES.items()]
        self.assertEqual({r["id"]: reason(r) for r in signed(rows)}, {name: ("invalid", want) for name, (_, want) in order.CASES.items()})
        # On chain 2 the same bytes swap places: the chain now matches, so the later fault shows.
        want = {name: ("invalid", order.CHAIN) for name in order.CASES}
        want |= {"chain 2": ("invalid", order.EMPTY), "chain 2 and parity 34": ("invalid", order.VRS)}
        self.assertEqual({r["id"]: reason(r) for r in signed(rows, "--chain-id", "2")}, want)

    def test_the_first_of_two_faults_on_each_fork(self):
        for fork, rows, names in order.first_faults():
            with self.subTest(fork):
                self.assertEqual({r["id"]: reason(r) for r in signed(rows)}, {name: ("invalid", want) for name, want in names.items()})

    def test_the_94_frozen_decoding_fixtures(self):
        fixtures = list(frozen())
        self.assertEqual((len(fixtures), sum("exception" in want for _, _, want in fixtures)), (94, 93))
        rows = [dict(case(key, tx), pre={want["sender"].lower(): account("0x00", hex(RICH))} if "sender" in want else {})
                for key, tx, want in fixtures]
        for (key, _, want), reply in zip(fixtures, signed(rows), strict=True):
            with self.subTest(key):
                if "exception" in want:
                    self.assertIn(reason(reply), [("invalid", x.removeprefix("TransactionException.")) for x in want["exception"].split("|")])
                else:
                    self.assertEqual((reply["status"], reply.get("success")), ("accepted", True), reply)

    def test_the_example(self):
        (reply,) = signed([json.loads((ROOT / "standalone/example.jsonl").read_text())], "--chain-id", "1337")
        self.assertEqual((reply["status"], reply.get("gasUsed"), reply.get("output")), ("accepted", 43119, f"0x{1337:064x}"))


class Amsterdam(unittest.TestCase):
    SLOT = "0x4b5f5260205ff3"  # Return SLOTNUM (EIP-7843) for 15 gas.

    def rows(self, code, **env):
        """Each type on Osaka, then each on Amsterdam in slot 7."""
        osaka = [dict(case(f"Osaka {kind}", tx, code), env={**ENV, **env}) for kind, tx in VECTORS["chains"]["1"].items() if kind != "type 4"]
        return osaka, [dict(r, id=r["id"].replace("Osaka", "Amsterdam"), fork="Amsterdam", env={**r["env"], "slotNumber": "0x07"}) for r in osaka]

    def test_each_line_runs_on_its_own_fork(self):
        osaka, amsterdam = self.rows(self.SLOT)
        mixed = [row for pair in zip(osaka, amsterdam) for row in pair]
        replies = {r["id"]: r for r in signed(mixed)}
        for old, new in zip(osaka, amsterdam):
            with self.subTest(new["id"]):
                self.assertEqual((replies[old["id"]]["status"], replies[old["id"]]["success"]), ("accepted", False))
                # EIP-2780: 12000 for the sender and 3000 for the recipient.
                got = replies[new["id"]]
                self.assertEqual((got["status"], got.get("success"), got.get("gasUsed"), got.get("output")), ("accepted", True, 15015, f"0x{7:064x}"))
        if REFERENCE:
            self.assertEqual([plain(r) for r in replies.values()], [plain(r) for r in execution.run([REFERENCE], mixed)])

    def test_the_blob_fraction_is_mainnets_without_an_option(self):
        # As for Osaka above: this excess costs 1 at 11684671 and 2 at 5007716, and the type 3 transaction offers 1.
        row = next(r for r in self.rows("0x4a5f5260205ff3", currentExcessBlobGas=hex(5007716))[1] if r["id"].endswith("type 3"))
        for args in ((), ("--blob-fraction", "11684671")):
            (reply,) = signed([row], *args)
            self.assertEqual((reply["status"], reply.get("output")), ("accepted", f"0x{1:064x}"))
        self.assertEqual(reason(*signed([row], "--blob-fraction", "5007716")), ("invalid", "INSUFFICIENT_MAX_FEE_PER_BLOB_GAS"))

    def test_only_amsterdam_has_a_slot_number(self):
        osaka, amsterdam = (rows[0] for rows in self.rows(self.SLOT))
        for row in (dict(osaka, env=amsterdam["env"]), dict(amsterdam, env=osaka["env"])):
            self.assertEqual(reason(*signed([row])), ("error", "malformed input"))
        for fork in ("BPO2", "amsterdam"):
            self.assertEqual(reason(*signed([dict(amsterdam, fork=fork)])), ("unsupported", "fork is not supported"))


class Precompiles(unittest.TestCase):
    def test_the_vectors_cover_all_18(self):
        self.assertEqual([{v[0] for v in SHAPES[n].values()} for n in ("valid", "edge")], [OSAKA, OSAKA])
        self.assertEqual(set(VECTORS["direct"]), set(SHAPES["valid"]))

    def test_direct_transactions(self):
        rows = [case(name, tx) for name, tx in VECTORS["direct"].items()]
        for row, reply in zip(rows, signed(rows), strict=True):
            address, cost, data, output = SHAPES["valid"][row["id"]]
            # EIP-7623: 10 per token of calldata is the least that a transaction pays.
            tokens = sum(4 if x else 1 for x in bytes.fromhex(data))
            with self.subTest(row["id"]):
                self.assertEqual((reply["status"], reply.get("success"), reply.get("gasUsed"), reply.get("output")),
                                 ("accepted", True, 21000 + max(4 * tokens + cost, 10 * tokens), "0x" + output))
        self.same_as_revm(rows)

    def nested(self, table):
        """Each row is id: (contract, expected output). One signed transaction calls every contract."""
        rows = [case(i, VECTORS["chains"]["1"]["type 2"], code) for i, (code, _) in table.items()]
        for reply in signed(rows):
            with self.subTest(reply["id"]):
                self.assertEqual((reply["status"], reply.get("success"), reply.get("output")), ("accepted", True, table[reply["id"]][1]))
        self.same_as_revm(rows)

    def same_as_revm(self, rows):
        if REFERENCE:
            self.assertEqual([plain(r) for r in signed(rows)], [plain(r) for r in execution.run([REFERENCE], rows)])

    def test_nested_calls_cost_exactly_the_stated_gas(self):
        self.nested({f"{name}, {short} short": (forward(address, cost - short, data), returned(0, "") if short else returned(1, output))
                     for name, (address, cost, data, output) in SHAPES["valid"].items() for short in (0, 1)})

    def test_nested_edge_and_invalid_input(self):
        # The oversized modexp vector needs more gas than a nested call can have. It fails with any gas.
        self.nested({name: (forward(address, min(cost, 15_000_000), data), returned(0, "") if output is None else returned(1, output))
                     for name, (address, cost, data, output) in SHAPES["edge"].items()})

    def test_every_call_kind(self):
        data = "00112233"
        self.nested({op: (forward(4, 18, data, op), returned(1, data)) for op in ("f1", "f2", "f4", "fa")})

    def test_rollback(self):
        # `reverts` stores, pays identity 1 wei and reverts. `keeps` stores, pays identity 1 wei, then pays G1ADD, which
        # fails on empty input. Only the second store and the second wei stay.
        reverts, keeps = 0x33, 0x44
        code = {TARGET: "0x" + "".join(call(a, 500_000) + "50" for a in (reverts, keeps)) + "00",
                f"0x{reverts:040x}": "0x60015f55" + call(4, 1000, value=1) + "505f5ffd",
                f"0x{keeps:040x}": "0x60015f55" + call(4, 1000, value=1) + "600155" + call(11, 50_000, value=1) + "60025500"}
        rows = [case("a", VECTORS["chains"]["1"]["type 2"], **{a: account("0x01", "0x64", c) for a, c in code.items()})]
        (reply,) = map(plain, signed(rows))
        self.assertEqual((reply["status"], reply.get("success")), ("accepted", True), reply)
        spent = reply["gasUsed"]
        self.assertEqual(reply["post"], {
            SENDER: (1, RICH - spent * 8, "0x", {}), MINER: (0, spent, "0x", {}), TARGET: (1, 100, code[TARGET], {}),
            f"0x{reverts:040x}": (1, 100, code[f"0x{reverts:040x}"], {}), f"0x{4:040x}": (0, 1, "0x", {}),
            f"0x{keeps:040x}": (1, 99, code[f"0x{keeps:040x}"], {0: 1, 1: 1})})
        self.same_as_revm(rows)


class Existing(unittest.TestCase):
    """The hand-worked checks of the Python path, with the executable in its place."""

    def setUp(self):
        for module in (execution, typed_execution):
            patch = mock.patch.object(module, "blood", signed)
            patch.start()
            self.addCleanup(patch.stop)


class ExistingSigned(Existing, execution.SignedTransactions):
    __unittest_skip__ = False

    def test_refusals_carry_no_state(self):
        rows = [execution.case("dynamic fee", 3), execution.case("dynamic fee", 1), execution.case("dynamic fee", 2, balance=189004),
                dict(execution.case("blob", 0), txbytes=execution.WRAPPER), dict(case("", VECTORS["unprotected"]), fork="BPO2")]
        rows = [dict(row, id=str(n)) for n, row in enumerate(rows)]
        replies = signed(rows)
        self.assertEqual([reason(r) for r in replies[:3]], [("invalid", x) for x in (
            "NONCE_MISMATCH_TOO_LOW", "NONCE_MISMATCH_TOO_HIGH", "INSUFFICIENT_ACCOUNT_FUNDS")])
        self.assertEqual([r["status"] for r in replies[3:]], ["unsupported"] * 2)
        self.assertTrue(all(set(r) == {"id", "status", "reason"} for r in replies))


class ExistingTyped(Existing, typed_execution.TypedTransactions):
    __unittest_skip__ = False


class Trace(unittest.TestCase):
    def test_the_trace_catches_a_child_a_program_and_a_socket(self):
        python = [sys.executable, "-I", "-c"]
        programs = {"clean": ["/bin/true"], "child": [*python, "import os; os.fork() or os._exit(0); os.wait()"],
                    "program": [*python, "import os; os.execv('/bin/true', ['true'])"],
                    "socket": [*python, "import socket; socket.socket().close()"]}
        for name, (program, *args) in programs.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                run = shlex.split(trace("command", program, folder + "/trace").stdout)
                self.assertEqual(subprocess.run([*run, *args]).returncode, 0)
                self.assertEqual(trace("check", folder + "/trace").returncode == 0, name == "clean")


class Input(unittest.TestCase):
    def test_a_bad_chain_id_or_option_runs_nothing(self):
        line = json.dumps(case("a", VECTORS["unprotected"])) + "\n"
        for args in (["--chain-id"], ["--chain-id", ""], ["--chain-id", "x"], ["--chain-id", "-1"], ["--chain-id", "0x1"],
                     ["--chain-id", str(2**64)], ["--chain-id", "1", "2"], ["--other"],
                     ["--blob-fraction"], ["--blob-fraction", "0"], ["--blob-fraction", str(2**32)], ["--chain-id", "1", "--chain-id", "1"]):
            with self.subTest(args):
                done = start(line, *args)
                self.assertGreater(done.returncode, 0)
                self.assertEqual(done.stdout, "")

    def test_bad_input_is_never_an_ethereum_result(self):
        good = case("a", VECTORS["unprotected"])
        lines = {"not JSON": "x", "blank": "", "array": "[]", "extra field": json.dumps(dict(good, post={})),
                 "decoded field": json.dumps(dict(good, tx={})), "missing field": json.dumps({k: v for k, v in good.items() if k != "env"}),
                 "odd hex": json.dumps(dict(good, txbytes="0x0")), "no prefix": json.dumps(dict(good, txbytes=good["txbytes"][2:])),
                 "txbytes type": json.dumps(dict(good, txbytes=1)), "repeated field": json.dumps(good)[:-1] + ',"txbytes":"0x"}',
                 "cut short": json.dumps(good)[:-1]}
        for name, line in lines.items():
            with self.subTest(name):
                done = start(line + "\n")
                if done.returncode == 0:
                    self.assertEqual([json.loads(x)["status"] for x in done.stdout.splitlines()], ["error"])
                else:
                    self.assertGreater(done.returncode, 0, "killed by a signal")


if __name__ == "__main__":
    unittest.main()
