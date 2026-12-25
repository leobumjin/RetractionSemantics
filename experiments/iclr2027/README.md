# Belief Maintenance under Retraction in Large Language Models

RetractionSemantics provides the code and data to reproduce the experiments
in the [ICLR 2027 manuscript](https://openreview.net/forum?id=o1Y4xIlOo3).
The [frozen inputs](inputs/README.md)
include the exact parent splits, graph representations, prepared support histories
and query selections. All reference answers are recomputed locally. The
[v1 development data generator](../../versions/v1/README.md) is independent of this pipeline.

Run the commands below from `experiments/iclr2027/`. Outputs default to
`runs/iclr2027/` at the repository root. Use the same `--output /path/to/run`
on each command to store them elsewhere.

## Start on CPU

Python 3.11 or later can check the inputs, inspect a prompt and verify every
symbolic result without downloading model weights.

```bash
python3 run.py plan
python3 run.py example synthetic_english
python3 run.py verify --full
```

`verify` checks input hashes, paired variants, parent counts, disjoint splits and
context cutoffs. `--full` also compares the six boundary states, CF visits,
cut fingerprints, Edit query counts, history-pair outcomes and 6,144 ordered
training prompts and targets with the original implementation.

For a small end-to-end check, install NumPy and run the tests.

```bash
python3 -m venv .venv-cpu
.venv-cpu/bin/python -m pip install -r requirements/cpu.txt
.venv-cpu/bin/python run.py smoke
.venv-cpu/bin/python -m unittest discover -s tests -v
```

`smoke` uses one parent per source, both activation variants and an always-U
mock responder. It exercises both prompt formats, checks Direct JSON labels
and GRPO rewards, and writes sample reports under `smoke/`. It does not load
weights or perform optimization.

## Which runs produce each table?

| Manuscript comparison | Required predictions | Report |
| --- | --- | --- |
| Retraction accuracy and CF preservation | `sampled` | `report sampled` → Retraction |
| On-CF and Off-CF accuracy | `sampled` | `report sampled` → Paths |
| Learnability after SFT and GRPO | `greedy`, `sft`, `grpo` | `report learning` |
| Cut 0.5 versus 1.0 | `greedy` | `report greedy` → `cuts.csv` |
| History provided versus omitted | `history` | `report history` |
| Appendix tables by model and dataset | `sampled`, `greedy`, `sft`, `grpo` | `by_dataset.csv` in the sampled and learning reports |
| Appendix breakdowns by format and temperature | `sampled`, `greedy` | Compare `by_dataset_prompt.csv` across runs |

The main comparisons use **Rebuild** (`cached_rebuild`) and **Edit** (`edit`).
The shared tasks retain cached values, protect the CF target and propagate
locally. The history experiment uses its own closure-based Edit oracle.

## GPU environments

The reference runs used NVIDIA B200 GPUs, one GPU per job. Use Linux, a
compatible CUDA stack and Python 3.11–3.13 for the pinned GPU environments.
The three profiles follow the original inference, SFT and GRPO package versions.
Install only the profiles you plan to run. Use an account with access to the
model repositories, including Gemma if you run the full grid.

```bash
for profile in inference sft grpo; do
  python3.11 -m venv ".venv-$profile"
  ".venv-$profile/bin/python" -m pip install -r "requirements/$profile.txt"
done
export CUDA_VISIBLE_DEVICES=0
```

| `--model` | Hugging Face ID | Experiments |
| --- | --- | --- |
| `qwen4` | `Qwen/Qwen3-4B-Instruct-2507` | All |
| `qwen14` | `Qwen/Qwen3-14B` | All |
| `gemma4` | `google/gemma-3-4b-it` | Baselines and history |
| `gemma12` | `google/gemma-3-12b-it` | Baselines and history |

The first GPU job resolves the model ID and records its commit in
`revisions/<model>.json`. Copy these files when distributing jobs across
machines. The manuscript does not specify the original model commit hashes.
Pinning the revisions makes subsequent runs in the same output root consistent.

### Try a small real run

```bash
.venv-inference/bin/python run.py infer greedy --model qwen4 --limit 2
.venv-inference/bin/python run.py report greedy --model qwen4 --limit 2
```

`--limit N` selects up to N parents per source before expanding variants,
controls and seeds. Pilot outputs stay in `pilots/N/`. A limited evaluation
of a trained model still reads the full training checkpoint.

### Baselines and history

```bash
.venv-inference/bin/python run.py infer sampled
.venv-inference/bin/python run.py report sampled
.venv-inference/bin/python run.py infer greedy
.venv-inference/bin/python run.py report greedy
.venv-inference/bin/python run.py infer history
.venv-inference/bin/python run.py report history
```

Omitting `--model` runs all eligible models sequentially. Use `plan` to check the
workload first. The sampled grid alone contains 3,576,000 trajectories.
Both baselines include four isolated diagnostics and one complete run, two
cuts and two formats. Structured CoT returns a stage bundle in one response.
MultiTurn appends the model's own answer before requesting each next stage.

Sampling uses temperature 0.7, top-p 1 and generation seeds 0–4, with one
trajectory per seed. Greedy and history runs use temperature 0 and seed 0.
The vLLM backend uses batch size 64, disables native thinking where supported
and allows up to 8,192 new tokens per turn. It preserves the input when context
is short, reduces the output budget and records a failed turn if no token fits.
The JSON schema constrains syntax while leaving the IDs and answers to the model.

### Training and transfer evaluation

```bash
.venv-sft/bin/python run.py train sft
.venv-grpo/bin/python run.py train grpo
.venv-inference/bin/python run.py infer sft
.venv-inference/bin/python run.py infer grpo
.venv-inference/bin/python run.py report learning
```

The learning report reuses the greedy baseline. Each algorithm starts from the
same base revision and trains a separate adapter for each Qwen model, procedure
and training seed (42, 43, 44). To run a single job, append
`--model qwen4 --method edit --seed 42` to its training and inference commands.

| Setting | SFT | GRPO |
| --- | --- | --- |
| Training examples per job | 1,536 | 1,536 |
| Supervision | Direct JSON final values, completion and EOS loss | Structured CoT, 70% final and 30% intermediate stage accuracy with schema and ID penalties |
| Learning rate | 2e-5 | 1e-6 |
| Linear schedule horizon | 2 epochs | 3 epochs for seed 42, 2 for seeds 43 and 44 |
| Evaluation checkpoint | Epoch 2 | Epoch 2 |

Both profiles use BF16, AdamW, no warmup, microbatch 1, four accumulation
steps, context length 32,768 and all-linear LoRA with rank 16 and alpha 32.
GRPO samples four completions, standardizes within group, clips at 0.2 and
uses zero KL coefficient. Optimization stops at the reported epoch 2 while
preserving the seed-specific learning-rate horizon. Evaluation uses the merged
weights, greedy generation and both original test formats.

## Read the results

Each completed condition has a manifest, raw `predictions.jsonl.gz` and
endpoint `scores.jsonl.gz` in `predictions/<suite>/`. Training checkpoints,
merged weights and training manifests live under `training/<algorithm>/`.
Rerun a command to reuse completed conditions with matching settings and file
hashes. A report requires every expected case, seed and condition for its
selected models. Use a new output root when changing the protocol.

Reports live in `reports/<suite>/<model-or-all>/`.

| File | Contents |
| --- | --- |
| `summary.md` | Accuracy in percent, 95% intervals and manuscript comparisons |
| `summary.csv` | Means and bounds as fractions, parent and query counts, and differences in percentage points where applicable |
| `by_dataset.csv` | Dataset-specific estimates averaged across formats, eligible cuts and seeds |
| `by_dataset_prompt.csv` | Breakdown by representation and prompt format |
| `conditions.csv` | Individual cuts and seeds with their denominators |
| `cuts.csv` | Greedy paired cut effects, permutation p-values and Holm adjustment across all eight comparisons |

[Main table means](reference/main.csv), [cut means](reference/cuts.csv)
and [appendix means](reference/appendix.csv)
are transcribed from the manuscript with its original rounding and converted
to fractions. The reporter joins them after scoring full runs. Blank values
mark unavailable estimates. No model predictions or trained weights are bundled.

### Scoring conventions

- **Retraction** compares each requested value with the oracle boundary
  immediately before that stage. Forward and Backward use known-value
  maintenance only. Rebuild has no eligible Forward BU queries. CF preservation
  uses the target in the complete run's final query. The two independent CF
  diagnostics appear separately.
- **Paths** excludes the CF target. On-CF BU uses each procedure's visited
  region. Off-CF compares nodes outside both regions with identical final
  references. BM includes U → U. On-CF BM is omitted because its cohort is sparse.
- **Learning** uses each procedure's own final reference, excludes U → U from
  BM and pools queries within a fixed condition. The Base column follows this
  same definition.
- **Cut depth** retains identical On-CF BU queries and reference values across
  cuts. The two-sided permutation test uses 10,000 draws with seed 20261108
  and a shared sign per parent across formats and Synthetic views. These
  simulation settings are explicit reproduction choices. Holm-adjusted values
  require the complete four-model grid.
- **History** requires both sides of each pair to be correct. The different-
  and same-answer pairs share a structural parent. Values-only sides have
  identical prompts.

Malformed and missing predictions receive zero credit within the appropriate
cohort. Empty cohorts remain unavailable. Baselines and history average
within parents first. Dataset conditions, prompt formats, eligible cuts and
seeds receive equal weight. The 95% percentile intervals use 10,000 parent
bootstrap replicates with both Synthetic representations drawn together.
