# Versioning and local release workflow

Both versions are registered as development candidates; `latest` remains null.

- **v1:** fixed graph dimensions, width 5 × depth 6 including base (30 nodes),
  Single/Multi support. `difficulty=fixed`; no difficulty strata.
- **v2:** the previous variable-size configuration, with Single/Multi support ×
  Easy/Normal/Hard. Each version has its own source, metadata and evaluator.

The layout follows CDR-Dataset: source/configuration/metadata in `versions/vN`,
candidates in `runs/vN`, immutable releases in `data/vN`, and a registry for stable
versions. Historical pre-migration runs retain their original paths and provenance;
they are not relabeled or mixed into the new candidates.

```bash
bash shells/make_dataset.sh --version v1 --profile smoke --run trial-001
bash shells/make_dataset.sh --version v2 --profile smoke --run trial-001
python evaluation/evaluate.py --data runs/v1/trial-001/data --output runs/v1/trial-001/audit.json
python evaluation/evaluate.py --data runs/v2/trial-001/data --output runs/v2/trial-001/audit.json
```

The common audit entrypoint selects the manifest's registered version, runs an
isolated version-specific evaluator, and checks the version configuration as well
as checksums, independent replay, queries, workload and split separation. A v1
manifest cannot redefine its dimensions to silently admit a variable-size graph.

`smoke` contains 10 v1 graphs or 30 v2 graphs. The `paper` profile uses provisional
counts (320 v1 or 960 v2 graphs); those full candidates have not been generated.
Existing run names are never overwritten.

When a candidate is ready, local freeze and verify support either version:

```bash
python shells/release.py freeze v1 --run trial-001
python shells/release.py verify v1
```

Freeze audits the candidate, checks source provenance and copies into a new
`data/vN`, recording checksums and advancing the registry. No release was frozen
as part of this migration. Existing `data/v1/setup-smoke` is legacy adapter output;
freeze refuses to overwrite an existing destination.

## Website graph metadata

```bash
python shells/export_graph_gallery.py --data runs/v1/rule-statement-20261020-002/data
python shells/export_graph_gallery.py --data runs/v2/rule-statement-20261020-002/data
```

Outputs default to `docs/assets/v1-graphs` and `docs/assets/v2-graphs` respectively.
Each index records the dataset version, source run, graph/base IDs, support mode,
size, split and checksums. Individual files contain the graph, base facts, CF and
oracle checkpoints for every cut. Pages `/v1/` and `/v2/` load their own assets.
Exporting public examples does not freeze or publish a dataset release.

## Current operation policy

Both versions use layered DAGs and explicitly exclude 1-C/2-C intermediate
computation. Retraction restores the most recent surviving valid support of either polarity but cannot
create belief records. Only initial inference and final CF recomputation create
new records. Current candidates use semantics `symrev_vN_simple_dag_latest_valid_v6`
and query schema `symrev_vN_sampled_latest_valid_v7`. Old C-phase candidates stay
under their original paths; current evaluators reject those incompatible schemas.
The node bar records actual rule, base and CF belief activations, oldest at the
bottom. It is not a four-step summary. Same-valued activations remain separate;
retracted records stay visible in gray with a slash, and the current governor
has a dark outline. Cell heights adapt to the full record count. Target
retraction remains a diagnostic checkpoint and appears in cumulative slashes.

Current candidates also enforce one signed rule per ordered node pair, regardless of polarity. Dormant CF support uses a distinct source. Prior parallel-edge candidates retain their original provenance and are incompatible with the current design.

## 50-graph evaluation candidates

Use `--profile evaluation`. Each version has 50 graphs (30/10/10 splits),
with Single/Multi balanced at 25 each. v2 difficulties are 17/17/16.
Surviving same-valued support remains eligible; only an empty valid stack is U.
Initial CF governing ancestry/descendants are frozen for query sampling.
Forward/backward use only their route segments, max 2 per BM/BU; recompute uses
on/off-route × BM/BU, max 2 each. Inference retains all nodes. Missing strata
remain undersized. `query-selection.json` and statistics are audited alongside
independently reconstructed route membership and sample ranking.

## v1 final computation scope

v1 uses `symrev_v1_simple_dag_cf_triggered_v7` and query schema
`symrev_v1_sampled_cf_triggered_v8`. Only the assigned CF value starts final
computation. Fire rules from CF-caused truth-value changes, stopping when a
node's resolved value stays the same. Do not start new inference from beliefs
restored in either retraction phase, or sweep unrelated nodes. v2 retains its
separately versioned computation policy.
