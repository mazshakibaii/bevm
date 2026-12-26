# What is compared, written before any result

Two programs run the same input lines, and each shows every transaction to an observer: [observe.blood](observe.blood) on BEVM, and [tracer.py](tracer.py), an edit of `adapters/state/revm`, on REVM at the revision of `parity/data/baselines.json`.

**Cases.** All of them, so there is nothing to choose: the 14,664 of `corpus29` (Osaka) and the 16,907 of `amsterdam`, in the order of `inputs.jsonl`. No case is left out for its length, its result or its subject. A case that a program refuses counts as a trace without instructions.

**Instructions.** Each program takes four numbers before each instruction: program counter, opcode, remaining gas and depth, where the transaction's own frame has depth 0. It folds them into a 64-bit FNV-1a hash over whole numbers in that order. Two traces are equal if both the number of instructions and the hash are equal. A second hash holds the state gas at each instruction. It is compared too, but the ticket does not ask for it.

**Other events.** The numbers of starts, ends, logs and self-destructs are compared as well.

**A difference** is printed in full for that case and explained by the specification. It is never dropped from the count.

**Results.** The same BEVM program writes its reply lines with the observer attached. They must equal those of `bevm-signed`, which has no observer, byte for byte. For each case, the starts must equal the ends.
