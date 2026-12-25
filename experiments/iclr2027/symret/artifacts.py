"""Pin model revisions locally and keep inference and training receipts verifiable."""

import json
import re
from functools import lru_cache

from .data import MODELS, ROOT, digest, file_hash, write_json


@lru_cache
def fingerprint(training=False):
    names = [
        "data.py",
        "grid.py",
        "oracle.py",
        "tasks.py",
        "prompts.py",
        "models.py",
        "scoring.py",
        "templates/*",
    ]
    if training:
        names.extend(["training.py", "reward.py", "rollout.py"])
    else:
        names.extend(["history*.py", "inference.py"])
    files = [f for name in names for f in (ROOT / "symret").glob(name)]
    files.append(ROOT / "inputs/manifest.json")
    return digest({str(f.relative_to(ROOT)): file_hash(f) for f in files})


def revision(root, model):
    """Resolve each model ID once, shared across all environments and seeds."""
    path = root / "revisions" / f"{model}.json"
    if path.exists():
        info = json.loads(path.read_text())
    else:
        from huggingface_hub import HfApi

        info = {"model": MODELS[model], "revision": HfApi().model_info(MODELS[model]).sha}
        write_json(path, info)
    if info["model"] != MODELS[model] or not re.fullmatch(r"[0-9a-f]{40}", info["revision"]):
        raise ValueError(f"Invalid model pin in {path}")
    return info["revision"]


def model_path(root, job):
    return root / "training" / job.suite / job.name


def checkpoint(root, job):
    directory = model_path(root, job)
    manifest = json.loads((directory / "manifest.json").read_text())
    config = manifest["config"]
    if (
        config["revision"] != revision(root, job.model)
        or config["model"] != MODELS[job.model]
        or config["method"] != job.method
        or config["seed"] != job.seed
        or config["algorithm"] != job.suite
        or config["schedule_epochs"] != job.horizon
        or config["code"] != fingerprint(training=True)
        or abs(manifest["epoch"] - 2) > 1e-5
    ):
        raise ValueError(f"Training configuration mismatch in {directory}")
    export = directory / "export"
    files = {str(f.relative_to(export)): file_hash(f) for f in export.rglob("*") if f.is_file()}
    if (
        "config.json" not in files
        or not any(name.endswith(".safetensors") for name in files)
        or manifest["files"] != files
    ):
        raise ValueError(f"Invalid merged checkpoint in {directory}")
    return str(export), digest(manifest)
