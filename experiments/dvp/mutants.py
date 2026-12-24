"""Break the contract one line at a time and require the tests to notice.

  DVP_WORK=DIR python3 -B experiments/dvp/mutants.py     (after build.sh, which puts solc and the runner in DIR)
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ["DVP_WORK"])
SOURCE = (HERE / "contracts/Dvp.sol").read_text()
MUTANTS = {
    "none (control)": ("", ""),
    "payment failure ignored": ("require(cash.transferFrom(i.buyer, i.seller, pence));",
                                "try cash.transferFrom(i.buyer, i.seller, pence) {} catch {}"),
    "asset returning false accepted": ("require(cash.transferFrom(i.buyer, i.seller, pence));",
                                       "cash.transferFrom(i.buyer, i.seller, pence);"),
    "expiry off by one": ("block.timestamp >= i.expiry", "block.timestamp > i.expiry"),
    "parent unchecked": ("if (i.parent != head) revert StaleParent(i.parent, head);", ""),
    "changed terms replayed": ("&& prior.terms != terms) revert IdConflict(i.id);", "&& false) revert IdConflict(i.id);"),
    "seller grant unchecked": ("if (!granted[i.seller][terms]) revert NotGranted(i.seller);", ""),
    "fill reusable": ("if (fillSettledBy[i.fillId] != 0)", "if (false)"),
    "zero id accepted": ("i.id == 0 || i.fillId == 0", "i.fillId == 0"),
    "zero fill accepted": ("i.id == 0 || i.fillId == 0", "i.id == 0"),
    "every failure made terminal": ("if (reason.length < 4) return false;", "if (reason.length < 99999) return true;"),
    "empty returndata made terminal": ("if (reason.length < 4) return false;", "if (reason.length < 4) return true;"),
    "allowance failure not terminal": ("|| e == TestAsset.InsufficientAllowance.selector", ""),
    "price scale": ("i.units * i.unitPence;", "i.units * i.unitPence / 100;"),
}


def judge(item):
    name, (old, new) = item
    assert not old or SOURCE.count(old) == 1, name
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "Dvp.sol").write_text(SOURCE.replace(old, new) if old else SOURCE)
        flags = json.loads((HERE / "artifacts.json").read_text())["flags"].split()
        built = json.loads(subprocess.run([WORK / "solc-0.8.39", *flags, "--combined-json", "bin", "Dvp.sol"], cwd=d,
                                          check=True, capture_output=True, text=True).stdout)["contracts"]
        (d / "a.json").write_text(json.dumps({"contracts": {k.split(":")[1]: v for k, v in built.items()}}))
        env = dict(os.environ, DVP_ARTIFACTS=str(d / "a.json"), DVP_RESULTS=str(d / "r.json"))
        env.pop("DVP_RUNNER", None)
        with open(d / "r.json", "w") as out:
            subprocess.run([sys.executable, "-B", HERE / "harness.py", "run", WORK / "target/release/dvp-runner"],
                           env=env, stdout=out, check=True)
        log = subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.test_dvp"], cwd=HERE.parents[1], env=env,
                             capture_output=True, text=True)
        return name, log.returncode, sorted(set(re.findall(r"^(?:FAIL|ERROR): (?:test_)?(\w+)", log.stderr, re.M)))


with ThreadPoolExecutor(os.cpu_count()) as pool:
    results = list(pool.map(judge, MUTANTS.items()))
for name, code, tests in results:
    print(f"{'caught' if code else 'passes'}  {name}: {', '.join(tests) or '-'}")
sys.exit(any((code == 0) != name.startswith("none") for name, code, _ in results))
