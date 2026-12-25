# Sourced by the library tests with `root` and `work` set: build the vector program as $work/probe.
. "$root/standalone/direct/env.sh"
bash "$root/standalone/direct/workspace.sh" "$work/ws"
(cd "$work/ws" && blood build bevm_probe.main --release -o "$work/probe" >&2)
