<h1 align="center">
  SymRet <img src="docs/assets/logo.webp" alt="SymRet logo" width="64" height="64" align="absmiddle">
</h1>

<h3 align="center">Symbolic Retraction</h3>

<p align="center">
  A dataset for rule propagation, belief retraction,<br>
  and counterfactual rule propagation on symbolic graphs.
</p>

<p align="center">
  <a href="https://leobumjin.github.io/SymRev-Dataset/">Project Page</a> ·
  <a href="https://leobumjin.github.io/SymRev-Dataset/rules/">Rule Statement</a> ·
  <a href="https://leobumjin.github.io/SymRev-Dataset/tasks/">Task Statement</a>
</p>

<p align="center"><strong>v1 · Dataset in development</strong></p>

## Overview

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
Explore the tasks through the [interactive examples](https://leobumjin.github.io/SymRev-Dataset/tasks/).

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
| [`versions/v1/`](versions/v1/) | Generator, configuration, metadata, and schema |
| [`evaluation/`](evaluation/) | Integrity audits and reference checks |
| [`shells/`](shells/) | Generation, preview, and release tools |
| `runs/` · `data/` | Local outputs, excluded from Git |

For validation, preview exports, and local release procedures, see the
[development guide](docs/development.md) and [versioning guide](docs/versioning.md).

---

<p align="center"><sub>© 2026 Bumjin Park. All rights reserved.</sub></p>
