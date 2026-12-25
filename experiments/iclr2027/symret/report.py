"""Validate complete prediction sets and aggregate the manuscript's five comparisons."""

import csv
import gzip
import json
from collections import defaultdict
from functools import lru_cache
from itertools import groupby

from . import history
from .bootstrap import bootstrap_means, hierarchy_weights, interval
from .data import CUTS, METHODS, MODELS, ROOT, TRAIN_MODELS, VARIANTS, parents
from .grid import LEARNING, jobs
from .inference import checked_manifest, destination
from .metrics import cut_pair, cut_statistics, holm, measurements


@lru_cache(maxsize=10)
def test_cases(dataset, limit):
    if dataset in ("symbolic", "access"):
        return {
            (history.history_id([pid, control]), side): (pid, control)
            for pid, *_ in history.templates("test", limit)
            for control in (False, True)
            for side in ("0", "1")
        }
    return {
        (p["variants"][v]["case_id"], None): (p["parent_id"], v)
        for p in parents(dataset, "test", limit)
        for v in VARIANTS
    }


def read_scores(root, job, cell, limit, mock, runtimes):
    runtime = checked_manifest(root, job, cell, limit, mock)["runtime"]
    if runtimes.setdefault(job, runtime) != runtime:
        raise ValueError(f"Mixed runtime or checkpoint in {job.name}")
    if runtimes.setdefault(job.model, runtime["revision"]) != runtime["revision"]:
        raise ValueError(f"Mixed model revisions for {job.model}")
    allowed = test_cases(cell.dataset, limit)
    rows = {}
    prompts = {}
    path = destination(root, job, cell) / "scores.jsonl.gz"
    with gzip.open(path, "rt") as stream:
        for line in stream:
            r = json.loads(line)
            case = (r["case_id"], r.get("side"))
            key = (*case, r["seed"])
            ident = (r["parent_id"], r["control"] if cell.view else r["variant"])
            if key in rows or r["seed"] not in job.generation_seeds or allowed.get(case) != ident:
                raise ValueError(f"Unexpected or duplicate case in {path}")
            signature = (r["prompt_hash"], r["gold"])
            if prompts.setdefault(case, signature) != signature:
                raise ValueError(f"Sampling changed the request or reference in {path}")
            rows[key] = r
    if len(rows) != len(allowed) * len(job.generation_seeds):
        raise ValueError(f"Incomplete set of cases or seeds in {path}")
    return rows


def collect(root, job, limit, mock, learning, runtimes):
    for _, group in groupby(job.cells(), key=lambda c: (c.dataset, c.style)):
        # The largest join holds only the two methods and cuts for one fixed prompt.
        complete = {}
        for cell in group:
            if learning and cell.phase != "complete":
                continue
            rows = read_scores(root, job, cell, limit, mock, runtimes)
            if cell.phase != "complete":
                yield from measurements(job, cell, rows)
            else:
                complete[cell.method, cell.cut] = (cell, rows)
        for (method, cut), (cell, rows) in complete.items():
            peer = None
            if job.suite not in LEARNING:
                other = next(m for m in METHODS if m != method)
                peer = complete[other, cut][1]
            for metric in measurements(job, cell, rows, peer):
                if (metric.section == "Learning") == learning:
                    yield metric
            if job.suite == "greedy" and not learning and cut == CUTS[0]:
                yield from cut_pair(cell, rows, complete[method, CUTS[1]][1])


def estimate(metrics, ci):
    active = [m for m in metrics if m.totals]
    result = {
        "mean": None,
        "lower": None,
        "upper": None,
        "parents": 0,
        "queries": 0,
        "eligible_cells": len(active),
    }
    if not active:
        return result
    weights = hierarchy_weights([(m.dataset, m.prompt, m.cut, m.seed) for m in active])
    result["mean"] = float(sum(w * m.mean() for w, m in zip(weights, active, strict=True)))
    result["parents"] = len({(m.stratum, p) for m in active for p in m.totals})
    result["queries"] = sum(n for m in active for _, n in m.totals.values())
    if ci:
        cells = [{"stratum": m.stratum, "totals": m.clusters()} for m in active]
        bounds = interval(bootstrap_means(cells, weights))
        if bounds:
            result["lower"], result["upper"] = bounds
    return result


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def compare_reference(suite, rows, cuts):
    """Attach rounded table means only after computing the independent estimates."""
    reference = ROOT / "reference"
    if suite == "greedy":
        with (reference / "cuts.csv").open() as stream:
            reported = {(r["model"], r["procedure"]): r for r in csv.DictReader(stream)}
        for row in cuts:
            ref = reported[row["model"], row["procedure"]]
            for cut in CUTS:
                row[f"paper_cut_{cut}"] = float(ref[f"cut_{cut}"])
        return

    def key(row):
        return tuple(row[k] for k in ("model", "section", "weights", "procedure", "metric", "dataset"))

    reported = {}
    for file in ("main.csv", "appendix.csv"):
        with (reference / file).open() as stream:
            for r in csv.DictReader(stream):
                reported[key(r)] = float(r["mean"]) if r["mean"] else None
    for row in rows:
        paper = None if row["section"] == "Diagnostics" else reported[key(row)]
        row["paper_mean"] = paper
        row["difference_pp"] = (
            None if paper is None or row["mean"] is None else 100 * (row["mean"] - paper)
        )


def summary(title, rows, cuts):
    def percent(value):
        return "—" if value is None else f"{100 * value:.2f}"

    lines = [
        f"# {title}",
        "",
        "Accuracy is shown in percent. The interval is a 95% parent bootstrap interval. An em dash marks an empty cohort or unavailable interval.",
        "",
        "| Model | Experiment | Data | Weights | Procedure or view | Metric | Accuracy | Interval | Parents |",
        "|---|---|---|---|---|---|---:|---:|---:|",
    ]
    compare = "paper_mean" in rows[0]
    if compare:
        lines[-2] += " Paper | Difference (pp) |"
        lines[-1] += "---:|---:|"
    for r in rows:
        bounds = "—" if r["lower"] is None else f"{percent(r['lower'])}–{percent(r['upper'])}"
        lines.append(
            f"| {r['model']} | {r['section']} | {r['dataset']} | {r['weights']} | {r['procedure']} | {r['metric']} | {percent(r['mean'])} | {bounds} | {r['parents']} |"
        )
        if compare:
            diff = "—" if r["difference_pp"] is None else f"{r['difference_pp']:+.2f}"
            lines[-1] += f" {percent(r['paper_mean'])} | {diff} |"
    if cuts:
        lines += [
            "",
            "## Matched On-CF BU by cut",
            "",
            "Changes are percentage points. Holm correction requires all eight comparisons.",
            "",
            "| Model | Procedure | Cut 0.5 | Cut 1.0 | Change | Paired p | Holm p |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
        if "paper_cut_0.5" in cuts[0]:
            lines[-2] += " Paper 0.5 | Paper 1.0 |"
            lines[-1] += "---:|---:|"
        for c in cuts:
            adjusted = "—" if c["holm"] is None else f"{c['holm']:.4g}"
            lines.append(
                f"| {c['model']} | {c['procedure']} | {percent(c['cut_0.5'])} | {percent(c['cut_1.0'])} | {c['delta_pp']:+.2f} | {c['p']:.4g} | {adjusted} |"
            )
            if "paper_cut_0.5" in c:
                lines[-1] += f" {percent(c['paper_cut_0.5'])} | {percent(c['paper_cut_1.0'])} |"
    return "\n".join(lines) + "\n"


def report(root, suite, model=None, *, limit=None, mock=False):
    learning = suite == "learning"
    if learning and model is not None and model not in TRAIN_MODELS:
        raise ValueError("The learning experiment evaluates qwen4 and qwen14")
    selected = [model] if model else TRAIN_MODELS if learning else list(MODELS)
    main, appendix, detail, conditions, cuts = [], [], [], [], []
    runtimes = {}
    for key in selected:
        for run in ("greedy", *LEARNING) if learning else [suite]:
            grouped = defaultdict(list)
            by_dataset = defaultdict(list)
            by_prompt = defaultdict(list)
            by_cut = defaultdict(list)
            for job in jobs(run, key):
                for m in collect(root, job, limit, mock, learning, runtimes):
                    if m.section == "Cut":
                        by_cut[m.procedure].append(m)
                        continue
                    title = {
                        "model": key,
                        "section": m.section,
                        "weights": run.upper() if run in LEARNING else "Base",
                        "procedure": m.procedure,
                        "metric": m.label,
                    }
                    dataset = m.dataset if m.section == "History" else "All"
                    grouped[tuple(title.items()), dataset].append(m)
                    if m.section != "History":
                        by_dataset[tuple(title.items()), m.dataset].append(m)
                    by_prompt[tuple(title.items()), m.dataset, m.prompt].append(m)
                    conditions.append(
                        {
                            **title,
                            "dataset": m.dataset,
                            "prompt": m.prompt,
                            "cut": m.cut,
                            "seed": m.seed,
                            **estimate([m], False),
                        }
                    )
            for (title, dataset), metrics in grouped.items():
                main.append({**dict(title), "dataset": dataset, **estimate(metrics, not mock)})
            for (title, dataset), metrics in by_dataset.items():
                appendix.append({**dict(title), "dataset": dataset, **estimate(metrics, not mock)})
            for (title, dataset, prompt), metrics in by_prompt.items():
                detail.append(
                    {**dict(title), "dataset": dataset, "prompt": prompt, **estimate(metrics, not mock)}
                )
            for proc, metrics in by_cut.items():
                result = cut_statistics(metrics)
                if result:
                    cuts.append({"model": key, "procedure": proc, **result, "holm": None})
    if len(cuts) == 8 and not mock:
        for entry, p in zip(cuts, holm([c["p"] for c in cuts]), strict=True):
            entry["holm"] = p
    if not mock and limit is None:
        compare_reference(suite, main + appendix, cuts)
    out = root / "reports" / suite / (model or "all")
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "summary.csv", main)
    if appendix:
        write_csv(out / "by_dataset.csv", appendix)
    write_csv(out / "by_dataset_prompt.csv", detail)
    write_csv(out / "conditions.csv", conditions)
    if cuts:
        write_csv(out / "cuts.csv", cuts)
    label = (
        "Mock transport check"
        if mock
        else f"Pilot with up to {limit} parents per source"
        if limit
        else "ICLR 2027"
    )
    (out / "summary.md").write_text(summary(f"{label} · {suite}", main, cuts))
    print(out / "summary.md")
    return main
