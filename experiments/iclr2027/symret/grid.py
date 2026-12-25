"""Experiment matrix shared by execution, completeness checks and reporting."""

from dataclasses import dataclass
from itertools import product

from .data import (
    CUTS,
    DATASETS,
    HISTORY_REPRESENTATIONS,
    MANIFEST,
    METHODS,
    MODELS,
    PROMPT_SETTINGS,
    TRAIN_MODELS,
    TRAIN_SEEDS,
    VIEWS,
    source_name,
)
from .tasks import PHASES

LEARNING = ("sft", "grpo")
SUITES = ("sampled", "greedy", "history", *LEARNING)


@dataclass(frozen=True)
class Job:
    model: str
    suite: str
    method: str | None = None
    seed: int | None = None

    @property
    def name(self):
        return self.model if self.method is None else f"{self.model}/{self.method}/seed-{self.seed}"

    @property
    def horizon(self):
        return 3 if self.suite == "grpo" and self.seed == 42 else 2

    @property
    def generation_seeds(self):
        return range(5 if self.suite == "sampled" else 1)

    @property
    def temperature(self):
        return 0.7 if self.suite == "sampled" else 0.0

    def cells(self):
        if self.suite == "history":
            for dataset, style, view in product(HISTORY_REPRESENTATIONS, PROMPT_SETTINGS, VIEWS):
                yield Cell(dataset, style, "edit", 0.5, "history", view)
        else:
            methods = [self.method] if self.method else METHODS
            phases = ["complete"] if self.method else PHASES
            for args in product(DATASETS, PROMPT_SETTINGS, methods, CUTS, phases):
                yield Cell(*args)


@dataclass(frozen=True)
class Cell:
    dataset: str
    style: str
    method: str
    cut: float
    phase: str
    view: str | None = None

    @property
    def name(self):
        if self.view:
            return f"{self.dataset}/{self.style}/{self.view}"
        return f"{self.dataset}/{self.style}/{self.method}/cut-{self.cut}/{self.phase}"

    def samples(self, limit=None):
        if self.view:
            parents = MANIFEST["history"]["counts"]["history_pair/test"]["parents"]
            return 4 * min(limit or parents, parents)
        parents = MANIFEST["sources"][source_name(self.dataset)]["parents"]["test"]
        return 2 * min(limit or parents, parents)


def jobs(suite, model=None, method=None, seed=None):
    if suite not in SUITES:
        raise ValueError(f"Unknown suite {suite}")
    available = TRAIN_MODELS if suite in LEARNING else MODELS
    if model and model not in available:
        raise ValueError(f"{suite} has no {model} condition")
    for key in [model] if model else available:
        if suite in LEARNING:
            for procedure, run in product(
                [method] if method else METHODS, [seed] if seed else TRAIN_SEEDS
            ):
                yield Job(key, suite, procedure, run)
        else:
            yield Job(key, suite)


def plan():
    print("Suite       Model / checkpoint jobs    Conditions    Test trajectories")
    for suite in SUITES:
        group = list(jobs(suite))
        cells = [(j, c) for j in group for c in j.cells()]
        n = sum(len(j.generation_seeds) * c.samples() for j, c in cells)
        print(f"{suite:<12}{len(group):>23,}    {len(cells):>10,}    {n:>17,}")
    print("SFT and GRPO each train 12 adapters on 1,536 examples per job.")
    print("Evaluate epoch 2. GRPO seed 42 uses a three-epoch schedule, all others two.")
