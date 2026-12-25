<h1 align="center">
  SymRet <img src="docs/assets/logo.webp" alt="SymRet logo" width="64" height="64" align="absmiddle">
</h1>

<h3 align="center">Symbolic Retraction</h3>

<p align="center">
  A dataset for rule propagation, belief retraction,<br>
  and counterfactual rule propagation on symbolic graphs.
</p>

<p align="center">
  <a href="https://leobumjin.github.io/SymRet-Dataset/">Project Page</a> ·
  <a href="https://leobumjin.github.io/SymRet-Dataset/rules/">Rule Statement</a> ·
  <a href="https://leobumjin.github.io/SymRet-Dataset/tasks/">Task Statement</a>
</p>

<hr>

<p align="center">
  <img src="docs/assets/iclr-logo.svg" alt="ICLR" width="107" height="32" align="absmiddle"> <strong>2027</strong>
</p>

<h3 align="center"><a href="https://openreview.net/forum?id=o1Y4xIlOo3">Belief Maintenance under Retraction in Large Language Models</a></h3>

<p align="center">
  <a href="https://openreview.net/forum?id=o1Y4xIlOo3">OpenReview</a> ·
  <a href="experiments/iclr2027/README.md">Reproduction guide</a> ·
  <a href="experiments/iclr2027/inputs/README.md">Paper data</a>
</p>

## Paper reproduction

The [ICLR 2027 reproduction guide](experiments/iclr2027/README.md) covers
retraction diagnostics, On-CF and Off-CF evaluation, SFT and GRPO, cut depth,
and history-matched pairs.

The [paper inputs](experiments/iclr2027/inputs/README.md) contain 284 training,
257 validation and 1,735 test graphs or theories, plus a separate history task.
The paper scores T/F/U predictions. The v1 generator below produces a separate
development dataset with binary value-change questions.

Check the paper data and recompute the symbolic references with Python 3.11+
from the repository root. Both commands use only the standard library.

```bash
python3 experiments/iclr2027/run.py plan
python3 experiments/iclr2027/run.py verify --full
```

## SymRet v1 overview

How should a reasoning system revise its conclusions when a belief is withdrawn?
SymRet studies this question using symbolic graphs with explicit rules and
support histories. It separates initial inference, downstream conclusion
retraction, upstream premise retraction, and propagation from a counterfactual
assignment.

**Rules + Base beliefs + Query → Resolved belief**

| Task | What it evaluates |
| :--- | :--- |
| **T1 · Propagation** | Infer node values from base beliefs and ordered rules. |
| **T2 · Conclusion Retraction** | Retract conclusions that depended on a cancelled belief. |
| **T3 · Premise Retraction** | Retract upstream premises within a specified cut depth. |
| **T4 · CF Rule Propagation** | Propagate a counterfactual assignment through applicable rules. |

Beliefs take three values: **T** (True), **F** (False), and **U** (Unknown).
The newest surviving valid support governs a node's value.
Explore the tasks through the [interactive examples](https://leobumjin.github.io/SymRet-Dataset/tasks/).

## Dataset versions

| Version | Width | Depth | Support | Backward-RHP | Forward-RHP | Graphs | Questions |
| :--- | :---: | :---: | :---: | :---: | :---: | ---: | ---: |
| [v1](versions/v1/README.md) | 5 | 6 | 1–2 | None | None | 50 | 3,252 |

Graphs are disjoint across **train / validation / test: 30 / 10 / 10**.
Each derived node independently receives one or two initial valid supports.

v1 disables **RHP (Retraction + History-based Propagation)**: retraction restores
surviving support without activating new rules. Final CF rule propagation remains
enabled. Counts describe the current validated development candidate.

## Data generation

Graphs, support histories, and reference answers are generated symbolically.
An independent reference implementation checks the production engine's results.
Generation uses **Python 3.11+**, with no external dependencies, GPU, or teacher API.

```bash
bash shells/make_dataset.sh --version v1 --profile evaluation --run trial-001
python evaluation/evaluate.py --data runs/v1/trial-001/data --output runs/v1/trial-001/audit.json
```

The current export asks whether a query node's value changed during an operation,
using `{"value_changed": true}` or `{"value_changed": false}`. Website examples
illustrate direct U/T/F label questions. See the [schema](versions/v1/SCHEMA.md)
and [generation guide](versions/v1/generation/README.md) for details.

## Explore locally

```bash
bash shells/serve.sh
```

Open **http://127.0.0.1:8000/**. The graph explorer includes **15 previews**,
five per split, loaded on demand.

## Repository

| Directory | Contents |
| :--- | :--- |
| [`docs/`](docs/) | Project website and interactive examples |
| [`experiments/iclr2027/`](experiments/iclr2027/) | Paper inputs, prompts, inference, training and table reproduction |
| [`versions/v1/`](versions/v1/) | Generator, configuration, metadata, and schema |
| [`evaluation/`](evaluation/) | Integrity audits and reference checks |
| [`shells/`](shells/) | Generation, preview, and release tools |
| `runs/` · `data/` | Local outputs, excluded from Git |

For validation, preview exports, and local release procedures, see the
[development guide](docs/development.md) and [versioning guide](docs/versioning.md).

---

<p align="center"><sub>© 2026 Bumjin Park. All rights reserved.</sub></p>
