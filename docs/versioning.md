# RetractionSemantics versioning and local releases

Only v1 is registered. It uses fixed 5 × 6 graphs, with one or two initial
valid supports per derived node. Forward and backward RHP are disabled.
Surviving valid support is restored during retraction; final CF propagation
remains enabled. Retired source and runs are kept only in ignored local archives.

## Generate and audit

```bash
bash shells/make_dataset.sh --version v1 --profile smoke --run trial-001
python evaluation/evaluate.py --data runs/v1/trial-001/data --output runs/v1/trial-001/audit.json
```

The audit checks checksums, independent replay, query selection, workload and
split separation. Candidates remain under ignored `runs/`; frozen releases use
ignored `data/`. Existing runs are never overwritten.

## Website preview

```bash
python shells/export_graph_gallery.py --data runs/v1/support1to2-no-rhp-20261020-001/data
```

The website includes five previews per split, 15 total. Only the preview index
and those 15 graph payloads are tracked. Other generated graph payloads remain
local. Exporting a preview does not freeze or publish a release.

## Freeze and verify

```bash
python shells/release.py freeze v1 --run trial-001
python shells/release.py verify v1
```

Freeze audits the candidate, checks source provenance and records checksums.
It refuses to overwrite an existing release destination.
