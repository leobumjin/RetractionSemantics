"""Recompute reference states and check appendix counts without a language model."""

from collections import Counter
from itertools import product

from . import history
from .data import CUTS, MANIFEST, METHODS, SOURCES, VARIANTS, digest, parents
from .oracle import solve

# Rows of "Final probe composition under Edit" in the paper, in table order.
# On BU, On BM-known, Off BU, Off BM-known, Off U -> U. On U -> U is empty.
COMPOSITION = {
    "synthetic": {0.5: [1665, 4, 2030, 3295, 6], 1.0: [1665, 4, 3030, 2295, 6]},
    "proofwriter": {0.5: [3784, 4, 696, 5778, 2926], 1.0: [3784, 4, 2584, 3890, 2926]},
    "boardgameqa": {0.5: [1164, 0, 115, 1267, 1524], 1.0: [1164, 0, 697, 685, 1524]},
}
SPLITS = ("train", "validation", "test")
COUNTS = {"synthetic": [100, 100, 500], "proofwriter": [100, 87, 944], "boardgameqa": [84, 70, 291]}


def check_parent(parent, source):
    probes = parent["probes"]
    if not 1 <= len(probes) <= 8 or len(set(probes)) != len(probes):
        raise ValueError("Invalid fixed query set")
    if not 0 < parent["reference_tokens"] < (20000 if source == "boardgameqa" else 40000):
        raise ValueError("Reference prompt exceeds the frozen cutoff")
    before, after = ({tuple(f) for f in parent["variants"][v]["facts"]} for v in VARIANTS)
    if not before < after or len(after - before) != 1:
        raise ValueError("Activation must restore exactly one fact")
    if (source == "synthetic") != ("english" in parent):
        raise ValueError("Missing or unexpected matched English graph")


def verify_source(source, full):
    seen = set()
    signatures = []
    counts = []
    composition = {cut: [0] * 5 for cut in CUTS}
    for split in SPLITS:
        n = 0
        for parent in parents(source, split):
            check_parent(parent, source)
            pid = parent["parent_id"]
            if pid in seen:
                raise ValueError(f"Split overlap in {source} at {pid}")
            seen.add(pid)
            n += 1
            if not full:
                continue
            for variant, method, cut in product(VARIANTS, METHODS, CUTS):
                ref = solve(parent, variant, method, cut)
                values = ref["values"]
                target = ref["target"]
                if parent["probes"][0] != target or values["final"][target] != ref["cf"]:
                    raise ValueError(f"Incorrect CF intervention for {pid}")
                signatures.append(
                    (
                        parent["variants"][variant]["case_id"],
                        method,
                        str(cut),
                        digest([values, ref["visited"], ref["plan"]["fingerprint"]]),
                    )
                )
                if split == "test" and method == "edit":
                    for p in parent["probes"][1:]:
                        b, y = values["prepared"][p], values["final"][p]
                        on = p in ref["visited"]
                        if on and b == y == "U":
                            raise ValueError("Unexpected On-CF U -> U")
                        index = (0 if on else 2) + (0 if b != y else 1 if y != "U" else 2)
                        composition[cut][index] += 1
        counts.append(n)
    if counts != COUNTS[source]:
        raise ValueError(f"{source} parent counts differ from the paper: {counts}")
    if full:
        if digest(sorted(signatures)) != MANIFEST["sources"][source]["oracle_sha256"]:
            raise ValueError(f"{source} oracle boundary, CF visit or cut mismatch")
        if composition != COMPOSITION[source]:
            raise ValueError(f"{source} probe composition differs from the paper: {composition}")
    print(
        f"{source} | train, validation, test = {counts}"
        + (" | oracle and query counts OK" if full else ""),
        flush=True,
    )


def verify(full=False):
    for source in SOURCES:
        verify_source(source, full)
    seen = set()
    signatures = []
    for split, count in [("validation", 100), ("test", 1000)]:
        templates = history.templates(split)
        ids = {pid for pid, *_ in templates}
        if len(ids) != count or ids & seen:
            raise ValueError(f"History split mismatch in {split}")
        seen.update(ids)
        families = Counter(
            "diamond" if d is not None else "fanout" if f else "chain" for _, _, d, f in templates
        )
        if families != MANIFEST["history"]["counts"]["history_pair/" + split]["families"]:
            raise ValueError(f"History structure mismatch in {split}")
        if full:
            for c in history.cases(split):
                signatures.append((c["case_id"], digest([c["graph"], c["initials"], c["states"]])))
    if full and digest(sorted(signatures)) != MANIFEST["history"]["oracle_sha256"]:
        raise ValueError("History oracle mismatch")
    print("history | validation, test = [100, 1000]" + (" | paired states OK" if full else ""))

    if full:
        from .grid import LEARNING, Job
        from .training import examples

        for algorithm, method in product(LEARNING, METHODS):
            job = Job("qwen4", algorithm, method, 42)
            count = sum(1 for _ in examples(job))
            print(f"{algorithm} | {method} | {count} ordered prompts and targets OK", flush=True)
