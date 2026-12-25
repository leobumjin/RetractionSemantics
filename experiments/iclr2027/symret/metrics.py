"""Paper cohorts. Keep parent, cut, generation seed and training run identities until aggregation."""

from collections import defaultdict
from dataclasses import dataclass, field

from .data import CUTS, source_name
from .grid import LEARNING


@dataclass
class Metric:
    section: str
    label: str
    procedure: str
    dataset: str
    prompt: str
    cut: float
    seed: int
    totals: dict = field(default_factory=dict)

    def add(self, parent, correct):
        hits, n = self.totals.get(parent, (0, 0))
        self.totals[parent] = (hits + int(correct), n + 1)

    @property
    def stratum(self):
        # Preserve the original bootstrap seed for both Synthetic views.
        return "synthetic_graph" if source_name(self.dataset) == "synthetic" else self.dataset

    def clusters(self):
        # Learning tables pool queries inside a fixed condition. Other tables
        # first average all eligible queries of each parent.
        if self.section == "Learning":
            return self.totals
        return {p: (hits / n, 1) for p, (hits, n) in self.totals.items()}

    def mean(self):
        if not self.totals:
            return None
        totals = self.clusters()
        return sum(h for h, _ in totals.values()) / sum(n for _, n in totals.values())


def measurements(job, cell, rows, paired=None):
    """Return one metric per fixed condition and seed, including empty cohorts."""
    proc = "Edit" if cell.method == "edit" else "Rebuild"
    metrics = {}

    def register(section, label, procedure=proc):
        for seed in job.generation_seeds:
            metrics[label, section, seed] = Metric(
                section,
                label,
                procedure,
                cell.dataset,
                cell.style,
                cell.cut,
                job.seed if job.seed is not None else seed,
            )

    if cell.phase == "history":
        for label in ("Different answers", "Same answers"):
            register("History", label, "Provided" if cell.view == "valid_histories" else "Omitted")
        for (case, side, seed), first in rows.items():
            if side != "0":
                continue
            other = rows[case, "1", seed]
            if first["parent_id"] != other["parent_id"] or first["control"] != other["control"]:
                raise ValueError("Unpaired history sides")
            label = "Same answers" if first["control"] else "Different answers"
            metrics[label, "History", seed].add(first["parent_id"], first["exact"] and other["exact"])
        return list(metrics.values())

    if cell.phase in ("forward", "backward"):
        for kind in ("BU", "BM"):
            register("Retraction", cell.phase.title() + " " + kind)
    elif cell.phase in ("cf", "cf_propagation"):
        register("Diagnostics", "Assignment + propagation" if cell.phase == "cf" else "Propagation only")
    else:
        if job.suite not in LEARNING:
            register("Retraction", "CF preservation")
            for label in ("On-CF BU", "Off-CF BU", "Off-CF BM"):
                register("Paths", label)
        if job.suite in (*LEARNING, "greedy"):
            for label in ("On-CF BU", "Off-CF BU", "Off-CF BM"):
                register("Learning", label)
    for key, row in rows.items():
        parent = row["parent_id"]
        peer = paired[key] if paired is not None else None
        if peer and (
            peer["prior_values"] != row["prior_values"]
            or peer["target"] != row["target"]
            or peer["gold"].keys() != row["gold"].keys()
        ):
            raise ValueError("Mismatched procedure inputs")
        for node, gold in row["gold"].items():
            ok = node in row["correct"]
            before = row["prior_values"][node]
            kind = "BM" if before == gold else "BU"
            if cell.phase in ("forward", "backward"):
                if kind == "BU" or before != "U":
                    metrics[cell.phase.title() + " " + kind, "Retraction", row["seed"]].add(parent, ok)
            elif cell.phase in ("cf", "cf_propagation"):
                if node == row["target"]:
                    label = "Assignment + propagation" if cell.phase == "cf" else "Propagation only"
                    metrics[label, "Diagnostics", row["seed"]].add(parent, ok)
            elif node == row["target"]:
                if job.suite not in LEARNING:
                    metrics["CF preservation", "Retraction", row["seed"]].add(parent, ok)
            else:
                on = node in row["visited"]
                if on and kind == "BM":
                    continue  # Too few eligible parents, omitted in the manuscript.
                label = ("On-CF " if on else "Off-CF ") + kind
                if job.suite not in LEARNING and (
                    on or (node not in peer["visited"] and gold == peer["gold"][node])
                ):
                    metrics[label, "Paths", row["seed"]].add(parent, ok)
                if job.suite in (*LEARNING, "greedy") and (kind == "BU" or before != "U"):
                    metrics[label, "Learning", row["seed"]].add(parent, ok)
    return list(metrics.values())


def cut_pair(cell, shallow, deep):
    """Match the same On-CF BU query and reference answer across the two independent cuts."""
    procedure = "Edit" if cell.method == "edit" else "Rebuild"
    pair = [Metric("Cut", "On-CF BU", procedure, cell.dataset, cell.style, cut, 0) for cut in CUTS]
    if shallow.keys() != deep.keys():
        raise ValueError("Mismatched cut trajectories")
    for key, a in shallow.items():
        b = deep[key]
        if a["prior_values"] != b["prior_values"] or a["target"] != b["target"]:
            raise ValueError("Cut comparison requires identical initial beliefs")
        for p in set(a["visited"]) & set(b["visited"]) & a["gold"].keys():
            if (
                p == a["target"]
                or a["gold"][p] != b["gold"].get(p)
                or a["prior_values"][p] == a["gold"][p]
            ):
                continue
            for metric, r in zip(pair, (a, b), strict=True):
                metric.add(r["parent_id"], p in r["correct"])
    return pair


def cut_statistics(metrics, draws=10000):
    """One sign per structural parent, shared by all prompts and Synthetic views."""
    import numpy as np

    from .bootstrap import hierarchy_weights

    grouped = defaultdict(dict)
    for metric in metrics:
        if metric.totals:
            grouped[metric.dataset, metric.prompt][metric.cut] = metric
    if not grouped:
        return None
    weights = hierarchy_weights(list(grouped))
    means = [0.0, 0.0]
    differences = defaultdict(float)
    for weight, (key, pair) in zip(weights, grouped.items(), strict=True):
        a, b = (pair[c].clusters() for c in CUTS)
        if a.keys() != b.keys():
            raise ValueError("Missing matched parent")
        for i, c in enumerate(CUTS):
            means[i] += float(weight) * pair[c].mean()
        for p in a:
            differences[source_name(key[0]), p] += weight * (b[p][0] - a[p][0]) / len(a)
    effects = np.asarray([differences[k] for k in sorted(differences)])
    rng = np.random.default_rng(20261108)
    extreme = 0
    for offset in range(0, draws, 256):
        flips = rng.integers(0, 2, size=(min(256, draws - offset), len(effects)), dtype=np.int8) * 2 - 1
        extreme += int((np.abs(flips @ effects) >= abs(effects.sum()) - 1e-12).sum())
    return {
        "cut_0.5": means[0],
        "cut_1.0": means[1],
        "delta_pp": 100 * (means[1] - means[0]),
        "parents": len(effects),
        "p": (1 + extreme) / (draws + 1),
        "draws": draws,
    }


def holm(pvalues):
    adjusted = [None] * len(pvalues)
    previous = 0.0
    for i, index in enumerate(sorted(range(len(pvalues)), key=pvalues.__getitem__)):
        previous = max(previous, min(1.0, (len(pvalues) - i) * pvalues[index]))
        adjusted[index] = previous
    return adjusted
