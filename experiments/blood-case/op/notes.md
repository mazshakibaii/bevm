# EQ, AND, OR, XOR extension timing (synthetic)

Base c63947ed13a87a85cc6e44d06cb21c3abcb047a6, Blood 0.0.21, temp copy only. Raw red and green output: [observations.log](observations.log).

- Red: base build passes, 0/104 cases pass (sample failures show `unsupported`). 01:42:45 to 01:42:55 UTC, build 4.36 s.
- Green: first edit compiles, 104/104 pass. Started 01:43:03 UTC, build 2.99 s. Nine existing tests, check and lint pass by 01:43:17.
- One implementation iteration, zero failed compiles, zero compiler diagnostics.
- Agent estimate of 52 s from first repository read to final check, for an agent that had the S03 source open. This is not a human maintainer estimate.

Covered on Prague and Osaka: per-limb literal words, operand swap, EQ with one high bit differing in each limb, exact and short gas, zero and one stack items.
The adapter reports only `exception`, so these cases do not distinguish underflow from out of gas by name. Underflow cases have ample gas.
No REVM comparison here. Zero diagnostics on four simple handlers says nothing about Blood catching mistakes.

Replay from the root, with fresh temporary directories:

    TREE=$(mktemp -d)
    NEW=$(mktemp -d)
    git archive HEAD | tar x -C "$TREE"
    git cat-file -e fe9544cb8c51520e5821f501f63c77b39e8d7c91 || git fetch origin refs/pull/18/head
    git show fe9544cb8c51520e5821f501f63c77b39e8d7c91:experiments/blood-case/op/handlers.patch > "$TREE/handlers.patch"
    (cd "$TREE" && git apply handlers.patch)
    (. adapters/blood-env.sh && blood_env "$NEW" && cd "$TREE" && "$blood" build bevm.cli.main --release -o "$NEW/frame")
    python3 experiments/blood-case/op/check.py "$NEW/frame"
