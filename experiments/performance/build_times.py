"""Seconds to build the bench program from the old and new sources. Usage: build_times.py BUILD_DIR NEW_DIR [ROUNDS]

empty: no store and no object cache. repeat: nothing changed. edit: one more constant in flow.blood. objects: a new store
with the object cache kept, as in a second checkout. dev: `--dev` after an edit.
"""
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time

build, out, rounds = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int((sys.argv + ["3"])[3])
out.mkdir()
found = {}


def run(side, *flags):
    d = out / side
    env = {**os.environ, "BLOOD_DB": str(d / "store"), "XDG_CACHE_HOME": str(d / "cache"), "XDG_STATE_HOME": str(d / "state"),
           "BLOOD_OBJ_CACHE": str(d / "cache/objs")}
    env.pop("BLOOD_JOBS", None)
    start = time.perf_counter()
    subprocess.run(["blood", "build", "bench.cli.main", *flags, "-o", str(d / "bench")], cwd=d, env=env, check=True, capture_output=True)
    return time.perf_counter() - start


for i in range(rounds):
    for side in ("old", "new") if i % 2 == 0 else ("new", "old"):
        d = out / side
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
        shutil.copytree(build / side / "core", d / "core")
        shutil.copy(build / side / "workspace.blood", d)
        (d / "cache").mkdir()
        (d / "state").mkdir()
        got = {"empty": run(side), "repeat": run(side)}
        flow = d / "core/bevm/flow.blood"
        for n, name in enumerate(("edit", "dev")):
            text = flow.read_text()
            flow.write_text(text.replace("let small = x == Word.of(x.d) && x.d < 32", f"let small = x == Word.of(x.d) && x.d + {n} < {32 + n}"))
            assert flow.read_text() != text
            got[name] = run(side, *(["--dev"] if name == "dev" else []))
            flow.write_text(text)
        run(side)
        shutil.rmtree(d / "store")
        got["objects"] = run(side)
        for k, v in got.items():
            found.setdefault(k, {}).setdefault(side, []).append(round(v, 3))
    print(json.dumps({k: {s: x[-1] for s, x in v.items()} for k, v in found.items()}))
print(json.dumps({k: {s: statistics.median(x) for s, x in v.items()} for k, v in found.items()}))
