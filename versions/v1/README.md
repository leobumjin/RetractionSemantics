# RetractionSemantics · v1 development data

Width 5 × depth 6 including base, 30 nodes per graph. Support is sampled independently as 1 or 2 for each derived node.

The current generator implements the shared [Rule Statement](../../docs/rules/index.html)
and [machine-readable contract](metadata/rule_contract.json). v1 disables RHP (Retraction + History-based Propagation), preserving recency restoration and CF-triggered final computation. Historical candidates are retained; the current evaluator requires the explicit no-RHP contract.

See [schema](SCHEMA.md) and [generation instructions](generation/README.md).
No release is frozen or published.
