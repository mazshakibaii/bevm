# BEVM glossary

| Term | Meaning here |
|---|---|
| BEVM | Blood Ethereum Virtual Machine. The candidate embeddable Ethereum implementation. |
| REVM | The pinned Rust EVM comparator. Its results aid diagnosis. Official fixtures remain the parity oracle. |
| Beth | Optional Ethereum execution client built around BEVM. It pairs with a consensus client. |
| BloodVM | Optional guest runtime with new native resource and permission semantics. Disabled in Ethereum mode. |
| Frame | One invocation with its own code, stack, memory, gas and outcome. Frame gas excludes transaction intrinsic costs. |
| EELS | Ethereum Execution Layer Specification. Use the release and source pins in the kit. |
| Fill | Matched quantity and price that create obligations. A fill alone cannot move settled balances. |
| DvP | Delivery versus payment. In the single-ledger example securities and cash change together or both economic changes abort. |
| Register of record | The authority recognised for the balance of one asset. Specify it separately for each leg. |
| Settlement intent | A uniquely identified instruction with domain, rights, assets, quantities, policy, expiry and parent. |
| Sequencer | The component proposing or recording an order. The ledger decides which history is authoritative. |
| Finality | The route-specific evidence required before reporting a commitment as final. Legal status requires separate analysis. |
| Validity proof | Evidence for a specified transition. It does not choose between competing valid proposals or supply missing data. |
| Shadow execution | An observer replays inputs without any write or signing authority. |
| Spike | A capped experiment with its own evidence and stop condition. |
| Gate | An investment or release decision by a named owner. Review marks have no authority to pass one. |
