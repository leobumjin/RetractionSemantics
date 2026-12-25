# RetractionSemantics · v1 Rule Statement contract

Semantics: `symret_v1_support1to2_no_rhp_v1`.
Query schema: `symrev_v1_rule_statement_queries_v1`.
Machine-readable contract: [metadata/rule_contract.json](metadata/rule_contract.json).

Width 5 × depth 6 including base, 30 nodes per graph. Support is sampled independently as 1 or 2 for each derived node. Support 1–2: each derived node independently samples one or two initially valid justifications with equal probability. Base nodes retain one fact each.
Graphs are signed unary layered DAGs with one edge per directed node pair.

| Rule | Execution |
| --- | --- |
| A-1 | Dependency order, then numeric incoming rule-ID order. |
| A-2 | Newest valid history record governs. |
| A-3 | A changed value can enable new downstream rules. |
| R-1 | Invalidate support; restore newest surviving support, including the same value. U only if none remains. |
| R-2 | Maintain target descendants without creating records. |
| R-3 | Apply cumulative cuts on frozen initial governing ancestry; maintain dependent support. |
| C-1 | Append external CF record, without a rule justification; preserve prior history. |
| C-2 | Seed final computation from CF only; continue only on resolved truth-value change. |

RHP (Retraction + History-based Propagation) is disabled in v1. Retraction restores existing records and invalidates dependent support, but never activates newly applicable rules from restored values. Final CF rule propagation is separate and remains enabled.

## Timeline and labels

`inference → target_assignment → forward_retraction → backward_retraction → recomputation`

CF assignment occurs once, before retraction, and stays protected. Final computation
uses that same assignment without appending a duplicate CF record. The backward cut
may invalidate old rule support at the target, but cannot remove the external CF.
Cut 0.5 disables an incoming edge; 1.0 also purges its source's initial polarity;
1.5 also cuts the next upstream edge; 2.0 also purges the next source's initial
polarity. Opposite support survives. Edge-only cuts do not purge their source.

| Query step | Before | After |
| --- | --- | --- |
| 1_base_infer | base values | inference |
| 2_forward_retract | target_assignment | forward_retraction |
| 3_backward_retract | forward_retraction | backward_retraction |
| 4_recompute | backward_retraction | recomputation |

BM/BU measures only endpoint T/F/U changes. Support-only changes are BM.
CF setup is a separate checkpoint, excluded from the four measured task workloads.
The final task measures propagation, not a second CF setup.

## Payload and verification

Graph/base/query JSONL files are separate. Cases retain complete histories, traces,
cut variants and workloads. `instructions.json` and `rule_contract.json` travel
with each candidate. Query IDs include semantics and query schema to distinguish
changed labels from historical runs. Dataset manifests pin checksums and the rule
contract; run manifests pin versioned source/config/metadata SHA-256 hashes.

The evaluator checks checksums, schema, contract, graph-disjoint splits, frozen
selection, phase-local answers, workload counters and independent execution.
The reference interpreter does not import the production oracle or cut planner.
Old deferred-CF and graph-wide-recompute candidates require their original source;
the new evaluator rejects them rather than silently relabeling them.
