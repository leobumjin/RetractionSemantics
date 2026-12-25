<h1 align="center">
  SymRet <img src="docs/assets/logo.webp" alt="SymRet logo" width="64" height="64" align="absmiddle">
</h1>

<h3 align="center">How much can one retraction change?</h3>

<p align="center">
  Two reasoning systems can agree on every belief.<br>
  Withdraw the same piece of evidence from both, and they can reach opposite conclusions.
</p>

<p align="center">
  <a href="https://leobumjin.github.io/SymRet-Dataset/">Project page</a> ·
  <a href="https://leobumjin.github.io/SymRet-Dataset/#procedures">Compare Edit and Rebuild</a> ·
  <a href="https://leobumjin.github.io/SymRet-Dataset/#results">Model results</a>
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

## What changes when support is withdrawn?

SymRet (Symbolic Retraction) studies which beliefs should change when a
conclusion loses its support. An earlier justification can become decisive
again. In the [day pass example](https://leobumjin.github.io/SymRet-Dataset/#history),
reversing the order of two earlier instructions changes the answer only
after the pass is withdrawn.

We compare two procedures on the same reasoning state. **Edit** follows
the dependencies affected by the withdrawal. **Rebuild** restarts from
the base facts and retains stored values at nodes it never revisits.
The two procedures can prescribe different answers, so we score each
against its own symbolic reference.

Across the four models, forward retraction under Edit yielded **36–85%**
accuracy on true or false beliefs that should stay fixed and **2–8%**
on beliefs that should change. See the [reported results](experiments/iclr2027/reference/main.csv).

## Paper data

The [paper inputs](experiments/iclr2027/inputs/) preserve the graphs, ordered
support histories, interventions and query selections used in the study.
Each row counts distinct graphs or theories. The symbolic and English
representations of a synthetic graph share the same answers and count once.

| Source | Train | Validation | Test |
| :--- | ---: | ---: | ---: |
| [Synthetic](experiments/iclr2027/inputs/synthetic.jsonl.gz) | 100 | 100 | 500 |
| [ProofWriter](experiments/iclr2027/inputs/proofwriter.jsonl.gz) | 100 | 87 | 944 |
| [BoardGameQA](experiments/iclr2027/inputs/boardgameqa.jsonl.gz) | 84 | 70 | 291 |
| **Total** | **284** | **257** | **1,735** |

The separate [history experiment](experiments/iclr2027/inputs/history.json.gz)
uses 100 validation and 1,000 test graphs. For each graph, we vary the order
of past support while holding the current beliefs and the withdrawal fixed.
A control pair tests whether the model can also preserve the same answer.

See the [input schema and example](experiments/iclr2027/inputs/README.md)
to inspect a test graph and compute its reference answers. Each queried
belief can be true (T), false (F) or unknown (U).

## Reproduce the experiments

Run these commands from the repository root with Python 3.11 or later.
They use the standard library to list the runs, show a model prompt and
check the data and symbolic answers against the [manifest](experiments/iclr2027/inputs/manifest.json).

```bash
python3 experiments/iclr2027/run.py plan
python3 experiments/iclr2027/run.py example synthetic_english
python3 experiments/iclr2027/run.py verify --full
```

The [ICLR 2027 reproduction guide](experiments/iclr2027/README.md) maps
each paper table to its inference, training and reporting commands.
It covers forward and backward retraction, counterfactual paths, SFT and
GRPO, cut depth and history-matched pairs.

| Resource | Contents |
| :--- | :--- |
| [Experiment code](experiments/iclr2027/symret/) | Symbolic procedures, prompts, inference, training and scoring |
| [Reported results](experiments/iclr2027/reference/) | Means from the main tables, cut-depth comparison and appendix |
| [Project website](docs/) | Interactive examples and results. Run `bash shells/serve.sh` to preview locally. |

---

<p align="center"><sub>© 2026 Bumjin Park. All rights reserved.</sub></p>
