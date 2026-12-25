"""Execute one model or merged checkpoint, one independently resumable condition at a time."""

import gzip
import json
import tempfile
from dataclasses import asdict
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

from . import history
from .artifacts import checkpoint, fingerprint, revision
from .data import MODELS, VARIANTS, file_hash, parents, write_json
from .grid import LEARNING
from .models import GenerationConfig, ModelConfig, VLLMModel
from .scoring import score_output
from .tasks import record


@lru_cache(maxsize=1)
def _test_parents(dataset, limit):
    # Reuse a single immutable input partition across prompts, cuts and methods.
    return tuple(parents(dataset, "test", limit))


def records(job, cell, limit):
    if cell.view:
        for case in history.cases("test", limit):
            yield from history.records_for(case, cell.style, cell.view, cell.dataset, MODELS[job.model])
    else:
        group = _test_parents(cell.dataset, limit)
        for variant in VARIANTS:
            for parent in group:
                yield record(
                    parent, variant, cell.dataset, cell.method, cell.cut, cell.phase, cell.style
                )


def requests(rows):
    """This is the entire model interface. No answer key or evaluation metadata."""
    for row, seed in rows:
        yield {"chat": row["chat"], "follow": row["follow"], "seed": seed}


def mock_generate(inputs):
    """Exercise both transports using a deliberately uninformative always-U response."""
    for index, request in enumerate(inputs):
        chat = request["chat"]
        multi = "Return only one JSON stage object" in chat[0]["content"]
        turns = []
        for message in [chat[-1], *request["follow"]]:
            stages = []
            for stage in json.loads(message["content"])["requested_stages"]:
                stages.append(
                    {
                        "stage": stage["stage"],
                        "reason": "Mock response",
                        "nodes": [{"node": p, "value": "U"} for p in stage["node_ids"]],
                        "rule_ids": [],
                    }
                )
            turns.append(
                {"text": json.dumps(stages[0] if multi else {"stages": stages}), "finish_reason": "mock"}
            )
        yield index, ({"turns": turns} if multi else turns[0]), None, None, None


def score(row, output, multi, seed):
    """Retain the endpoint, including each missing or malformed prediction as a miss."""
    endpoint = score_output(row, output, multi)[-1]
    meta = row["meta"]
    result = {
        key: meta[key]
        for key in (
            "case_id",
            "parent_id",
            "side",
            "control",
            "variant",
            "target",
            "prior_values",
            "visited",
        )
        if key in meta
    }
    result.update(
        seed=seed,
        prompt_hash=row["prompt_hash"],
        valid=endpoint["valid"],
        exact=endpoint["correct"],
        gold={n["node"]: n["value"] for n in endpoint["gold"]["nodes"]},
        correct=[n["node"] for n in endpoint.get("node_results", []) if n["correct"]],
    )
    return result


def destination(root, job, cell):
    return root / "predictions" / job.suite / job.name / cell.name


def checked_manifest(root, job, cell, limit, mock):
    path = destination(root, job, cell)
    receipt = json.loads((path / "manifest.json").read_text())
    runtime = receipt["runtime"]
    generation = GenerationConfig(
        temperature=job.temperature, batch_size=runtime["generation"]["batch_size"]
    )
    if (
        runtime["model"] != MODELS[job.model]
        or runtime["generation"] != asdict(generation)
        or runtime["seeds"] != list(job.generation_seeds)
        or (
            not mock
            and (not runtime["revision"] or bool(runtime["epoch2_manifest"]) != (job.suite in LEARNING))
        )
    ):
        raise ValueError(f"Unexpected inference configuration in {path}")
    if (
        receipt["job"] != asdict(job)
        or receipt["cell"] != asdict(cell)
        or receipt["limit"] != limit
        or receipt["mock"] != mock
        or receipt["code"] != fingerprint()
        or receipt["samples"] != cell.samples(limit) * len(job.generation_seeds)
    ):
        raise ValueError(f"Run identity or coverage mismatch in {path}")
    for kind in ("predictions", "scores"):
        if file_hash(path / (kind + ".jsonl.gz")) != receipt[kind + "_sha256"]:
            raise ValueError(f"{kind} checksum mismatch in {path}")
    return receipt


def execute(root, job, *, limit=None, mock=False, batch_size=64, weights_root=None):
    model_name = MODELS[job.model]
    pin = weights = None
    if not mock:
        pin = revision(weights_root or root, job.model)
        if job.suite in LEARNING:
            model_name, weights = checkpoint(weights_root or root, job)
    generation = GenerationConfig(batch_size=batch_size, temperature=job.temperature)
    runtime = {
        "model": MODELS[job.model],
        "revision": pin,
        "epoch2_manifest": weights,
        "generation": asdict(generation),
        "seeds": list(job.generation_seeds),
        "packages": {} if mock else {k: version(k) for k in ("torch", "vllm", "transformers")},
    }
    backend = None
    try:
        for cell in job.cells():
            path = destination(root, job, cell)
            if path.exists():
                if checked_manifest(root, job, cell, limit, mock)["runtime"] != runtime:
                    raise ValueError(f"Runtime changed in {path}. Use another output directory.")
                continue
            if not mock and backend is None:
                backend = VLLMModel(
                    ModelConfig(model_name, revision=None if weights else pin), generation
                )
            generate = mock_generate if mock else backend.generate_records
            if not mock:
                print(f"{job.suite} | {job.name} | {cell.name}", flush=True)
            rows = [(r, seed) for r in records(job, cell, limit) for seed in job.generation_seeds]
            if len(rows) != cell.samples(limit) * len(job.generation_seeds):
                raise ValueError(f"Incomplete input grid for {cell}")
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=path.parent, prefix=".pending-") as tmp:
                pending = Path(tmp) / "result"
                pending.mkdir()
                raw = pending / "predictions.jsonl.gz"
                scores = pending / "scores.jsonl.gz"
                seen = set()
                with (
                    gzip.open(raw, "wt", compresslevel=1) as out,
                    gzip.open(scores, "wt", compresslevel=1) as summary,
                ):
                    for i, output, *_ in generate(requests(rows)):
                        if not 0 <= i < len(rows) or i in seen:
                            raise ValueError("Unexpected or duplicate output index")
                        seen.add(i)
                        row, seed = rows[i]
                        outcome = score(row, output, cell.style == "multi_turn_conversation", seed)
                        summary.write(json.dumps(outcome) + "\n")
                        out.write(
                            json.dumps(
                                {
                                    "meta": row["meta"],
                                    "expected": row["expected"],
                                    "seed": seed,
                                    "prompt_hash": row["prompt_hash"],
                                    "output": output,
                                }
                            )
                            + "\n"
                        )
                if len(seen) != len(rows):
                    raise ValueError(f"Backend returned only {len(seen)}/{len(rows)} trajectories")
                write_json(
                    pending / "manifest.json",
                    {
                        "job": asdict(job),
                        "cell": asdict(cell),
                        "code": fingerprint(),
                        "mock": mock,
                        "limit": limit,
                        "runtime": runtime,
                        "samples": len(seen),
                        "predictions_sha256": file_hash(raw),
                        "scores_sha256": file_hash(scores),
                    },
                )
                pending.rename(path)
    finally:
        if backend is not None:
            backend.close()
