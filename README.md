<h1 align="center">
  RetractionSemantics <img src="docs/assets/logo.webp" alt="" width="56" height="56" align="absmiddle">
</h1>

<h3 align="center">How much can one retraction change?</h3>

<p align="center">
  Two reasoning systems can agree on every belief.<br>
  Withdraw the same piece of evidence from both, and they can reach opposite conclusions.
</p>

<p align="center">
  <a href="https://leobumjin.github.io/RetractionSemantics/">Project page</a> ·
  <a href="https://leobumjin.github.io/RetractionSemantics/rules/">Rule Statement</a> ·
  <a href="https://leobumjin.github.io/RetractionSemantics/tasks/">Task Statement</a> ·
  <a href="https://leobumjin.github.io/RetractionSemantics/#results">Model results</a>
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

RetractionSemantics studies how the order of evidence and the rules for
withdrawing it determine which beliefs change.

In the [library example](https://leobumjin.github.io/RetractionSemantics/#history),
two libraries post “Open” at noon and withdraw that notice an hour later.
Their earlier notices came in opposite orders.

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/history.png">
    <img src="assets/history.gif" width="740" alt="Both libraries retract the same noon notice. East returns to Closed, while West stays Open.">
  </picture>
</p>

The [two procedures](https://leobumjin.github.io/RetractionSemantics/#procedures)
start with the same stored beliefs. When a library withdraws its “Open on
Mondays” notice, which beliefs should each procedure check?

- **Edit updates locally.** It starts with the library’s opening status and
  follows the dependency to borrowing. Both become unknown.
- **Rebuild reasons again from the base facts.** It’s still Monday, but
  without the notice that fact no longer establishes that the library is open.
  Rebuild never reaches the borrowing rule, so it keeps the answer from noon.

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/edit-rebuild.png">
    <img src="assets/edit-rebuild.gif" width="940" alt="Edit starts at the library and changes borrowing to Unknown. Rebuild starts at Monday and keeps the stored answer, Allowed.">
  </picture>
</p>

We score each procedure against its own symbolic reference.
Across the four models, forward retraction under Edit yielded **36–85%**
accuracy on true or false beliefs that should stay fixed and **2–8%**
on beliefs that should change. See the [reported results](experiments/iclr2027/reference/main.csv).

## Reproduce the experiments

The [paper inputs](experiments/iclr2027/inputs/README.md) include synthetic
graphs, theories from ProofWriter and BoardGameQA, and a separate history
experiment. The input guide describes the splits, support histories and
queries, with an example for computing reference answers.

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
| [Project website](docs/) | Worked examples, rule and task definitions, and results. Run `bash shells/serve.sh` to preview locally. |

---

<p align="center"><sub>© 2026 Bumjin Park. All rights reserved.</sub></p>
