# RetractionSemantics · v1 data generation

Python 3.11+, standard library only. From the repository root:

```bash
bash shells/make_dataset.sh --version v1 --profile evaluation --run trial-001
python evaluation/evaluate.py --data runs/v1/trial-001/data --output runs/v1/trial-001/audit.json
python -m unittest discover -s versions/v1/generation/tests -v
```

Width 5 × depth 6 including base, 30 nodes per graph. Support is sampled independently as 1 or 2 for each derived node. Evaluation has 50 graphs with graph-disjoint 30/10/10 splits and
Support 1–2: every derived node independently samples one or two initial valid supports with equal probability. Base nodes have one fact each. Four cumulative cut depths: 0.5, 1.0, 1.5, 2.0.
`smoke` is a smaller pipeline check. The legacy CLI profile `paper` remains
available for compatibility; it is not the name of the graph setting.

Generation follows [the Rule Statement contract](../metadata/rule_contract.json).
CF appends an external record before retractions, preserves old history and stays
protected. RHP (Retraction + History-based Propagation) is disabled. Retractions restore existing records without new rule activations; final inference follows CF-caused value
changes only. See [schema](../SCHEMA.md) for checkpoints and phase-local labels.

Inference retains all nodes. Forward/backward sample only the frozen initial
CF governing route, capped at 2 per BM/BU; recomputation samples on/off route
strata, capped at 2 per BM/BU. Missing strata remain empty and are reported.
Graph fingerprints are disjoint across splits; same graph IDs across historical
runs do not imply compatible semantics. Query IDs include the semantic contract.

Each candidate is replayed by the production engine and independent reference;
values, histories, cuts, workloads and public labels must agree. Existing run
names are never overwritten. No release is frozen or uploaded by generation.
