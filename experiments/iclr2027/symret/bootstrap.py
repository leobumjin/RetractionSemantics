"""Fixed-condition, graph-cluster percentile bootstrap for saved predictions."""

import hashlib
from collections import defaultdict
from functools import lru_cache

import numpy as np

SAMPLES = 10000


def hierarchy_weights(keys):
    """Equal weight at each successive level of a fixed condition hierarchy."""
    if not keys:
        return []

    def visit(indices, depth, weight):
        if depth == len(keys[0]):
            for i in indices:
                result[i] = weight / len(indices)
            return
        groups = defaultdict(list)
        for i in indices:
            groups[keys[i][depth]].append(i)
        for group in groups.values():
            visit(group, depth + 1, weight / len(groups))

    result = np.zeros(len(keys))
    visit(list(range(len(keys))), 0, 1.0)
    return result


@lru_cache(maxsize=8)
def draws(stratum, parents):
    seed = int.from_bytes(hashlib.sha256(stratum.encode()).digest()[:8], "little")
    return (
        np.random.default_rng(seed)
        .multinomial(len(parents), np.full(len(parents), 1 / len(parents)), size=SAMPLES)
        .astype(np.int16)
    )


def universe(cells):
    result = defaultdict(set)
    for cell in cells:
        result[cell.get("stratum", "graphs")].update(cell["totals"])
    return {s: tuple(sorted(parents)) for s, parents in result.items()}


def bootstrap_means(cells, weights, population=None):
    """Keep variants, views, prompts, cuts, models and seeds in the same draw.

    Each cell has parent -> (correct sum, denominator). Parent-macro cells use
    denominator one; query-weighted tuning cells retain their query counts.
    Dataset strata are sampled independently; Synthetic views share a stratum.
    """
    population = population or universe(cells)
    result = np.zeros(SAMPLES)
    valid = np.ones(SAMPLES, dtype=bool)
    grouped = defaultdict(list)
    for c, weight in zip(cells, weights, strict=True):
        grouped[c.get("stratum", "graphs")].append((c, weight))
    for stratum, items in grouped.items():
        parents = population[stratum]
        counts = draws(stratum, parents)
        numerators = np.array([[c["totals"].get(p, (0.0, 0.0))[0] for p in parents] for c, _ in items]).T
        denominators = np.array(
            [[c["totals"].get(p, (0.0, 0.0))[1] for p in parents] for c, _ in items]
        ).T
        top = counts @ numerators
        bottom = counts @ denominators
        valid &= np.all(bottom > 0, axis=1)
        ratios = np.divide(top, bottom, out=np.zeros_like(top), where=bottom > 0)
        result += ratios @ np.array([w for _, w in items])
    result[~valid] = np.nan
    return result


def interval(samples):
    valid = samples[np.isfinite(samples)]
    if len(valid) < 0.95 * SAMPLES:
        return None
    return tuple(float(v) for v in np.quantile(valid, [0.025, 0.975]))
