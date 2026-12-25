"""Frozen experimental inputs and paper settings. All paths are relative to this checkout."""

import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "inputs"
OUTPUT = ROOT.parents[1] / "runs" / "iclr2027"
MANIFEST = json.loads((INPUTS / "manifest.json").read_text())
SOURCES = ("synthetic", "proofwriter", "boardgameqa")
DATASETS = ("synthetic", "synthetic_english", "proofwriter", "boardgameqa")
MODELS = {
    "qwen4": "Qwen/Qwen3-4B-Instruct-2507",
    "qwen14": "Qwen/Qwen3-14B",
    "gemma4": "google/gemma-3-4b-it",
    "gemma12": "google/gemma-3-12b-it",
}
TRAIN_MODELS = ("qwen4", "qwen14")
TRAIN_SEEDS = (42, 43, 44)
CUTS = (0.5, 1.0)
METHODS = ("cached_rebuild", "edit")
PROMPT_SETTINGS = ("structured_cot", "multi_turn_conversation")
VARIANTS = ("plus0", "plus1")
VIEWS = ("valid_histories", "values_only")
HISTORY_REPRESENTATIONS = ("symbolic", "access")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(path)


def source_name(dataset):
    return "synthetic" if dataset == "synthetic_english" else dataset


def checked_file(entry):
    path = INPUTS / entry["file"]
    if file_hash(path) != entry["sha256"]:
        raise ValueError(f"Input checksum mismatch in {path}")
    return path


def parents(dataset, split, limit=None):
    """Use the same ordered parents for both activation variants and Synthetic views."""
    source = source_name(dataset)
    spec = MANIFEST["sources"][source]
    expected = spec["parents"][split]
    if limit is not None:
        if limit < 1:
            raise ValueError("Parent limit must be positive")
        expected = min(limit, expected)
    seen = set()
    with gzip.open(checked_file(spec), "rt", encoding="utf8") as stream:
        for line in stream:
            parent = json.loads(line)
            if parent["split"] != split:
                continue
            key = parent["parent_id"]
            if key in seen or set(parent["variants"]) != set(VARIANTS):
                raise ValueError(f"Duplicate parent or incomplete activation pair {key}")
            seen.add(key)
            yield parent
            if limit and len(seen) == limit:
                break
    if len(seen) != expected:
        raise ValueError(f"Unexpected parent count in {dataset}/{split}")
