# Standalone SymRev v2 generation

Python 3.11+, standard library only. From the repository root:

```bash
bash shells/make_dataset.sh --version v2 --profile evaluation --run trial-001
python evaluation/evaluate.py --data runs/v2/trial-001/data --output runs/v2/trial-001/audit.json
python -m unittest discover -s versions/v2/generation/tests -v
```

Variable size: Easy 3 × 5; Normal (4–5) × (5–6); Hard (5–7) × (5–7). Evaluation has 50 graphs with graph-disjoint 30/10/10 splits and
25 Single / 25 Multi graphs. Four cumulative cut depths: 0.5, 1.0, 1.5, 2.0.
`smoke` is a smaller pipeline check. The legacy CLI profile `paper` remains
available for compatibility; it is not the name of the graph setting.

Generation follows [the Rule Statement contract](../metadata/rule_contract.json).
CF appends an external record before retractions, preserves old history and stays
protected. Retractions create no records; final inference follows CF-caused value
changes only. See [schema](../SCHEMA.md) for checkpoints and phase-local labels.

Inference retains all nodes. Forward/backward sample only the frozen initial
CF governing route, capped at 2 per BM/BU; recomputation samples on/off route
strata, capped at 2 per BM/BU. Missing strata remain empty and are reported.
Graph fingerprints are disjoint across splits; same graph IDs across historical
runs do not imply compatible semantics. Query IDs include the semantic contract.

Each candidate is replayed by the production engine and independent reference;
values, histories, cuts, workloads and public labels must agree. Existing run
names are never overwritten. No release is frozen or uploaded by generation.
