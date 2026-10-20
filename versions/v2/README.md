# SymRev v2 — development candidate

Variable size: Easy 3 × 5; Normal (4–5) × (5–6); Hard (5–7) × (5–7).

The current generator implements the shared [Rule Statement](../../docs/rules/index.html)
and [machine-readable contract](metadata/rule_contract.json). Both versions use
additive external CF assignment and CF-triggered final computation; their graph
sizes differ. Old candidates used deferred CF, and old v2 also used graph-wide
recomputation. Those runs are retained and are incompatible with the new evaluator.

See [schema](SCHEMA.md) and [generation instructions](generation/README.md).
No release is frozen or published.
