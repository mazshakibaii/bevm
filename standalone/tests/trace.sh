#!/usr/bin/env bash
# Run one executable without environment in an empty directory, and record what it asks of the system.
#   trace.sh command BINARY NEW_DIR    print the command that runs it
#   trace.sh check NEW_DIR             fail unless each recorded run was one program, with no child and no network
# strace follows its own child, which needs no privilege or system setting.
set -euo pipefail
usage() { echo 'Usage: trace.sh command BINARY NEW_DIR | check NEW_DIR' >&2; exit 2; }
case ${1-} in
  command)
    [[ $# = 3 && -x $2 && ! -e $3 ]] || usage
    binary=$(realpath "$2") dir=$(realpath -m "$3")
    [[ $binary$dir != *[[:space:]]* ]] || { echo 'The paths must have no spaces' >&2; exit 2; }
    strace=$(command -v strace) || { echo 'strace is missing' >&2; exit 1; }
    mkdir -p "$dir/cwd" "$dir/log"
    # One log for each process, so a child would leave a log without an execve.
    echo "$(command -v env) -i -C $dir/cwd $strace -ff -qq --seccomp-bpf -e trace=%process,%network -e signal=none -o $dir/log/run $binary"
    ;;
  check)
    [[ $# = 2 && -d $2/log ]] || usage
    shopt -s nullglob
    logs=("$2"/log/run.*)
    ((${#logs[@]})) || { echo 'No run was recorded' >&2; exit 1; }
    for log in "${logs[@]}"; do
      # Each log is the first execve, then nothing but the exit. Anything else is a child, another program or a socket.
      awk 'NR == 1 { ok = /^execve\(.* = 0$/; next } !/^exit(_group)?\(|^\+\+\+ exited with / { ok = 0 } END { exit !ok }' "$log" ||
        { echo "Unexpected system calls in $log:" >&2; head -20 "$log" >&2; exit 1; }
    done
    [[ -z $(ls -A "$2/cwd") ]] || { echo 'The executable wrote files' >&2; exit 1; }
    echo "${#logs[@]} runs: one program each, no child, no network"
    ;;
  *) usage ;;
esac
