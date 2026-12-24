"""Check the S04 Blood host with one child and one grandchild."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

controls = Path(__file__).resolve().parents[1] / "controls"
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    tree = root/"blood"
    shutil.copytree(controls/"blood", tree)
    (root/"cache").mkdir()
    (root/"state").mkdir()
    env = dict(os.environ, BLOOD_DB=str(root/"db"), BLOOD_OBJ_CACHE=str(root/"cache/objs"),
               BLOOD_CC="clang-18", XDG_CACHE_HOME=str(root/"cache"), XDG_STATE_HOME=str(root/"state"),
               BLOOD_LIBLLVM="/lib/x86_64-linux-gnu/libLLVM.so.20.1", BLOOD_NO_VERDICT_CACHE="1",
               BLOOD_TOOLCHAIN="local", BLOOD_TOOLCHAIN_AUTO="0", BLOOD_OFFLINE="1", BLOOD_CALLS="off")
    def call(*args):
        return subprocess.run(args,cwd=tree,env=env,text=True,capture_output=True,timeout=60)
    for depth in (1, 2):
        for close, want in (("forgot", None), ("commit", 42), ("discard", 10*depth)):
            code = ["namespace frame", "pub fn execute() needs { host.Host } {",
                    "let p0 = host.open()", "host.Host.store(10)"]
            for i in range(1, depth+1):
                code += [f"let p{i} = host.nest(move p{i-1})"]
                if i < depth:
                    code += ["host.Host.store(20)"]
            code += ["let returned = {", "host.Host.store(42)"]
            if want is not None:
                code += [f"host.{close}(move p{depth})"]
            code += ["}", "host.commit(" * depth + "move returned" + ")" * depth, "}"]
            (tree/"frame/frame.blood").write_text("\n".join(code)+"\n")
            result = call("blood", "check")
            log = result.stdout + result.stderr
            if want is None:
                assert result.returncode and "type_mismatch" in log, log
                print(depth, close, "type_mismatch")
                continue
            assert not result.returncode, log
            result = call("blood", "build", "run.main", "--release", "-o", "case.bin")
            assert not result.returncode, result.stdout+result.stderr
            actual = call("./case.bin")
            assert not actual.returncode and actual.stdout.strip() == f"slot={want}", actual
            print(depth, close, actual.stdout.strip())
