# BEVM glossary

| Term | Meaning here |
|---|---|
| BEVM | Blood Ethereum Virtual Machine. An embeddable Ethereum execution library written in Blood. |
| REVM | The pinned Rust EVM comparator. Its results aid diagnosis. Official fixtures remain the parity oracle. |
| Beth | Optional Ethereum execution client built around BEVM. It pairs with a consensus client. |
| BloodVM | Optional guest runtime with new native resource and permission semantics. Disabled in Ethereum mode. |
| Frame | One invocation with its own code, stack, memory, gas and outcome. Frame gas excludes transaction intrinsic costs. |
| EELS | Ethereum Execution Layer Specification. Use the release and source pins in the kit. |
| Transaction | A signed request to change state. BEVM takes a decoded transaction and a recovered sender. |
| Rejection | The transaction fails a validity check before execution, or a block breaks a rule. A rejected block changes nothing. |
| Revert | A valid transaction or nested call rolls back its changes. The gas spent still counts. |
| Whole block | A block run from its bytes and compared with its header. BEVM does it from Paris to Amsterdam. Choosing between blocks stays with the host. |
| System call | A call that a block makes itself, from the system address, and that no transaction pays for. |
| Observer | What a caller writes to watch a transaction as it runs. It cannot change the result. |
| Access record | Every account and slot that one transaction, or one group of system calls, read, with the new values of those it changed. |
| State source | What a host provides so that the engine can ask for an account or slot when it first needs it. |
| Unsupported | The engine lacks an input or capability and cannot determine the Ethereum outcome. |
