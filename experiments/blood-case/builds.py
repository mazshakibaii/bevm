"""Offline S03 developer feedback probe. Requires prefetched cargo and Blood on PATH."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

root = Path(__file__).resolve().parents[2]
out = Path(sys.argv[1]).resolve()
out.mkdir()
source = out / "source"
source.mkdir()
for name in ("adapters/revm", "core/bevm", "core/bevm_frame"):
    shutil.copytree(root / name, source / name, ignore=shutil.ignore_patterns("target", ".blood"))
shutil.copy(root / "workspace.blood", source)
cargo = Path(os.environ["CARGO_HOME"]).resolve()
manifest = ["--manifest-path", "adapters/revm/Cargo.toml", "--locked", "--offline"]
os.environ.update(BLOOD_CC="clang-18", BLOOD_LIBLLVM="/lib/x86_64-linux-gnu/libLLVM.so.20.1",
                  BLOOD_OFFLINE="1", BLOOD_CALLS="off", BLOOD_NO_VERDICT_CACHE="1",
                  BLOOD_TOOLCHAIN_AUTO="0", BLOOD_TOOLCHAIN="local", CARGO_INCREMENTAL="0",
                  RUSTFLAGS=f"--remap-path-prefix={source}=/bevm --remap-path-prefix={cargo}=/cargo")
for name, cmd in (("Blood", ["blood"]), ("Rust", ["rustc"]), ("Clang", ["clang-18"]), ("linker", ["ld"])):
    print(name, subprocess.check_output(cmd + ["--version"], text=True).splitlines()[0], flush=True)

for lang, src, build, check in [
    ("Blood", "core/bevm_frame/cli.blood", ["blood","build","bevm_frame.cli.main","--release","-o","frame"],
     ["blood","check"]),
    ("Rust", "adapters/revm/src/main.rs", ["cargo","build","--release",*manifest], ["cargo","check",*manifest])
]:
    for trial in (1, 2):
        folder = out / f"{lang}-{trial}"
        folder.mkdir()
        for sub in ("cache", "state"):
            (folder / sub).mkdir()
        os.environ.update(CARGO_TARGET_DIR=str(folder / "target"), BLOOD_DB=str(folder / "store"),
                          XDG_CACHE_HOME=str(folder / "cache"), XDG_STATE_HOME=str(folder / "state"),
                          BLOOD_OBJ_CACHE=str(folder / "cache/objs"))
        exe = source / "frame" if lang == "Blood" else folder / "target/release/revm-frame"
        def measure(step, command):
            start = time.perf_counter()
            result = subprocess.run(command, cwd=source, text=True, capture_output=True)
            seconds = round(time.perf_counter()-start, 4)
            if result.returncode:
                sys.exit(result.stdout[-800:] + result.stderr[-800:])
            row = dict(engine=lang, trial=trial, step=step, seconds=seconds)
            if command == build:
                blob = exe.read_bytes()
                row.update(binary_bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest(),
                           work_KiB=int(subprocess.check_output(["du","-sk",folder]).split()[0]))
            print(json.dumps(row), flush=True)
        if lang == "Blood":
            exe.unlink(missing_ok=True)
        measure("clean", build)
        shutil.copy(exe, out / f"{lang}-{trial}.bin")
        if trial == 1:
            for _ in range(3):
                measure("unchanged", build)
            measure("first-check", check)
            for _ in range(3):
                measure("warm-check", check)
            path = source / src
            before = path.read_text()
            assert "usage:" in before
            path.write_text(before.replace("usage:", "usage for probe:"))
            measure("edit-check", check)
            measure("edit-build", build)
            path.write_text(before)
