# Frozen ICLR 2027 inputs

These files are the inputs to the [paper experiments](../README.md). They
preserve the selected parents and model-visible graph content from the
original experiment. The compact export leaves out predictions, unselected
parents and precomputed evaluation answers. The symbolic engines recompute
the answers.

| File | Train | Validation | Test | Test trajectories per condition |
| --- | ---: | ---: | ---: | ---: |
| `synthetic.jsonl.gz` | 100 | 100 | 500 | 1,000 per representation |
| `proofwriter.jsonl.gz` | 100 | 87 | 944 | 1,888 |
| `boardgameqa.jsonl.gz` | 84 | 70 | 291 | 582 |
| **Shared parents** | **284** | **257** | **1,735** | **4,470 across four representations** |
| `history.json.gz` | 0 | 100 | 1,000 | 4,000 per representation and view |

The two Synthetic representations share parent IDs, activation variants and
answers. The derived tasks use grounded theories from ProofWriter (Tafjord,
Dalvi and Clark, 2021) and BoardGameQA (Kazemi et al., 2023). The scores
refer to retraction queries on experimental splits. They are not scores on
the original benchmark questions.

## Read a parent

From `experiments/iclr2027/`, the following prints the first test parent's
fixed queries, followed by its On-CF visits and final values.

```python
from symret.data import parents
from symret.oracle import solve

parent = next(parents("synthetic", "test"))
ref = solve(parent, "plus0", "edit", 0.5)
print(parent["probes"])
print(ref["visited"])
print({node: ref["values"]["final"][node] for node in parent["probes"]})
```

Each compressed JSONL line contains one parent. Activation variants share
the graph, intervention and probe selection.

| Field | Meaning |
| --- | --- |
| `parent_id`, `split`, `source_split` | Structural identity, effective experimental partition and original source partition |
| `reference_tokens` | Maximum reference input length used for context filtering |
| `graph` | Ordered proposition triples, signed rules, preference pairs and priority flag |
| `english` | Synthetic access-domain node and rule statements |
| `withdraw`, `query` | Signed target and original supporting proposition |
| `probes`, `cf_probes` | Up to eight fixed P IDs, target first, and the designated CF-path IDs omitted from Forward and Backward |
| `variants.plus0`, `variants.plus1` | Case ID, active facts, resolved values and ordered histories for each prepared state |

Node and rule IDs follow graph order, starting at P1 and R1. Values are T,
F and U. Each support record has a source, value, event ID and validity.
The +0 variant withholds one Base fact. The +1 variant restores it and
propagates the addition while keeping the earlier history. Cut 0.5 disables
direct support rules for the target. Cut 1.0 also removes supports for the
previous values of its immediate premises. Each cut starts from the same
prepared state and the target receives the opposite protected CF value.

## Selection and provenance

The partition seed is 20261108. The source construction used seed 20261107
for native-theory mining. ProofWriter and BoardGameQA each receive a two-edge
CF path over existing initially unknown propositions. BoardGameQA keeps rule
preferences. The other sources resolve by recency.

The original split plan retained 100 training parents per source and moved
remaining eligible training parents into the experimental test pool. Context
filtering used Qwen3-14B with thinking disabled on the Forward diagnostic
under Edit, CoT and cut 0.5. It kept reference prompts shorter than 40,000
tokens for Synthetic and ProofWriter and 20,000 for BoardGameQA. Seven
BoardGameQA validation parents moved into training. The Synthetic test set
uses the fixed 500-parent selection from 1,400 eligible parents. The export
already incorporates these selections.

The separate history index fixes structural parents from 1,296 templates.
[The generator](../symret/history.py) recreates chain, diamond and fan-out
graphs, two support orders and a same-answer control. Each pair shares its
current values, episode count, withdrawal, direct-support cut and CF value.

[The manifest](manifest.json) records the source and manuscript revisions,
original selection hashes, input checksums, split counts and reference digests.
The shared oracle digest covers all node values at six boundaries, the visited
set and the cut fingerprint for every variant, procedure and cut. The history
digest covers graphs, initial states and outcomes. Training digests cover
ordered prompts with final labels for SFT and stage targets for GRPO.
Run `python3 run.py verify --full` to recompute them.
