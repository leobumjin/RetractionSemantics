# RetractionSemantics development guide

The v1 development dataset illustrates rule propagation, belief retraction
and counterfactual reasoning on symbolic graphs. The generator and independent
reference checker implement the shared [Rule Statement](rules/index.html).
The [paper experiments](../experiments/iclr2027/README.md) use separate inputs.
Generation and validation require Python 3.11+ and its standard library; no GPU
or teacher API is required.

| Version | Graph dimensions | Support | Validated candidate |
| --- | --- | --- | --- |
| v1 | Width 5 × depth 6 (30 nodes) | 1–2 per derived node | 50 graphs · 3,252 queries |

The graph-disjoint splits contain 30 training, 10 validation, and 10 test graphs.
Each derived node independently receives one or two initial valid supports.
Only v1 is included in the repository. Retired source is preserved locally under
`runs/archive/`, which is excluded from Git.

## Rules and execution

- Initial inference follows dependency order and rule-number order. The newest
  valid support determines a node's resolved value.
- Retraction removes invalid support and restores the newest surviving valid
  record, including records with the same value. A node becomes U when no valid
  support remains.
- CF assignment preserves the target's history and adds a protected external
  record without a rule justification.
- Forward retraction maintains downstream support; backward retraction applies
  the selected upstream cut. Neither phase activates new rules.
- Final computation starts from the protected CF assignment. Further propagation
  continues only when a node's truth value changes.

Execution order:

**inference → target_assignment → forward_retraction → backward_retraction → recomputation**

The CF record is added once; final computation uses that existing assignment.
v1 disables **RHP (Retraction + History-based Propagation)** in both retraction
phases. History restoration and validity maintenance remain enabled, as does
final CF rule propagation.

The machine-readable contract is
[rule_contract.json](../versions/v1/metadata/rule_contract.json).
The current semantics identifier is `symret_v1_support1to2_no_rhp_v1`.
Historical candidates remain local; the evaluator rejects incompatible versions
and semantics.

## Generation and validation

```bash
bash shells/make_dataset.sh --version v1 --profile evaluation --run trial-001
python evaluation/evaluate.py --data runs/v1/trial-001/data --output runs/v1/trial-001/audit.json
python -m unittest discover -s versions/v1/generation/tests -v
```

Use `--dry-run` to print the generation plan. Existing run directories are never
overwritten. The current website candidate is
`runs/v1/support1to2-no-rhp-20261020-001`.

Validation checks source provenance, the rule contract, checksums, production
replay, and independent reference values, histories, cuts, and workloads. It also
checks query labels and selection. Query IDs include the semantics and query
schema to distinguish incompatible candidates.

The current dataset export asks phase-local value-change questions: BM means the
endpoint value is maintained; BU means it changes between T, F, and U. CF setup
has its own checkpoint and is excluded from the four task workloads. Initial
inference includes all nodes. Revision selection uses the frozen initial
governing route to form on/off-path groups, caps selection at two queries per
BM/BU class in each selection stratum, and reports missing groups explicitly.
See [SCHEMA.md](../versions/v1/SCHEMA.md) for the comparison endpoints and file formats.
The Task Statement's illustrative interactions ask for resolved U/T/F labels;
they do not change the current export's boolean answer format.

## Website

```bash
bash shells/serve.sh
python shells/export_graph_gallery.py --data runs/v1/support1to2-no-rhp-20261020-001/data
```

Open http://127.0.0.1:8000/. The site includes `/rules/`, `/tasks/`, and `/v1/`.
For GitHub Pages, serve `/docs` from the branch containing the site.
The local preview server reuses connections and caches static assets. Restart it
after changing server code.

The website gallery contains audited candidate examples. Generated datasets and
run outputs are excluded from Git; source code, metadata, and website previews
are tracked. See the [versioning guide](versioning.md) for local release
procedures.

### Graph preview

The gallery exporter includes five graphs per split by default (15 previews in
total). Only the index and preview files numbered 01–05 for each split are
included in Git under `docs/assets/v1-graphs/`. Full graph payloads remain local.
Dataset statistics describe all 50 graphs. The browser loads the selected graph
on demand and retains at most three graph payloads in memory.

To export the complete gallery locally without replacing the website preview:

```bash
python shells/export_graph_gallery.py --data runs/v1/support1to2-no-rhp-20261020-001/data --all-graphs --output runs/v1/gallery-full
```
