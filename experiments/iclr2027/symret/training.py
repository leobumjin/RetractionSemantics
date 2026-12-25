"""Single-GPU Qwen3 training. Both algorithms start at the same base revision."""

import json
from importlib.metadata import version
from itertools import product
from pathlib import Path

from . import rollout
from .artifacts import checkpoint, fingerprint, model_path, revision
from .data import (
    CUTS,
    DATASETS,
    MANIFEST,
    MODELS,
    VARIANTS,
    digest,
    file_hash,
    parents,
    write_json,
)
from .models import _render_chat
from .reward import reward
from .tasks import training_example


def examples(job, limit=None):
    """Keep the original source, variant, parent and cut iteration order."""
    signatures = []
    for dataset in DATASETS:
        group = list(parents(dataset, "train", limit))
        for variant, parent, cut in product(VARIANTS, group, CUTS):
            example = training_example(parent, variant, dataset, job.method, cut, job.suite)
            key = "completion" if job.suite == "sft" else "expected"
            signatures.append(digest([example["messages"], example[key]]))
            yield example
    if limit is None and (
        len(signatures) != 1536
        or digest(signatures) != MANIFEST["training_sha256"][job.suite][job.method]
    ):
        raise ValueError(f"Training order, prompts or labels differ for {job.suite}/{job.method}")


def encode(example, tokenizer):
    prompt = _render_chat(tokenizer, example["messages"], False)

    def tokens(text):
        return tokenizer(text, add_special_tokens=False, truncation=False)["input_ids"]

    prefix = tokens(prompt)
    if "completion" in example:
        answer = tokens(example["completion"]) + [tokenizer.eos_token_id]
        if len(prefix) + len(answer) > 32768:
            raise ValueError("SFT example exceeds the context limit")
        return {
            "input_ids": prefix + answer,
            "attention_mask": [1] * (len(prefix) + len(answer)),
            "labels": [-100] * len(prefix) + answer,
        }
    if len(prefix) + 8192 > 32768:
        raise ValueError("GRPO prompt exceeds the context limit")
    return {"prompt": prompt, "expected_json": json.dumps(example["expected"])}


def correctness(completions, expected_json, **kwargs):
    return [
        reward(c if isinstance(c, str) else c[0]["content"], json.loads(e))
        for c, e in zip(completions, expected_json, strict=True)
    ]


def arguments(job):
    return {
        "num_train_epochs": job.horizon,
        "per_device_train_batch_size": 1,
        "gradient_accumulation_steps": 4,
        "learning_rate": 2e-5 if job.suite == "sft" else 1e-6,
        "optim": "adamw_torch",
        "adam_beta1": 0.9,
        "adam_beta2": 0.999,
        "adam_epsilon": 1e-8,
        "weight_decay": 0.0,
        "max_grad_norm": 1.0,
        "warmup_steps": 0,
        "lr_scheduler_type": "linear",
        "bf16": True,
        "gradient_checkpointing": True,
        "gradient_checkpointing_kwargs": {"use_reentrant": False},
        "seed": job.seed,
        "data_seed": job.seed,
        "report_to": "none",
        "logging_steps": 1,
        "save_strategy": "epoch",
        "remove_unused_columns": False,
        "dataloader_num_workers": 0,
        "eval_strategy": "no",
    }


def train(root, job):
    import torch
    from datasets import Dataset
    from peft import LoraConfig, get_peft_model
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        Trainer,
        TrainerCallback,
        TrainingArguments,
        default_data_collator,
        set_seed,
    )
    from transformers.trainer_utils import get_last_checkpoint
    from transformers.utils.hub import cached_file

    out = model_path(root, job)
    if (out / "manifest.json").exists():
        checkpoint(root, job)
        print(f"Verified existing epoch-2 export in {out}")
        return
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError("Set CUDA_VISIBLE_DEVICES to one CUDA GPU for training")
    pin = revision(root, job.model)
    name = MODELS[job.model]
    args = arguments(job)
    lora = {
        "r": 16,
        "lora_alpha": 32,
        "lora_dropout": 0.0,
        "target_modules": "all-linear",
        "task_type": "CAUSAL_LM",
        "bias": "none",
    }
    packages = ["torch", "transformers", "datasets", "peft", "accelerate"]
    if job.suite == "grpo":
        packages.extend(["trl", "vllm"])
    config = {
        "model": name,
        "revision": pin,
        "algorithm": job.suite,
        "seed": job.seed,
        "method": job.method,
        "schedule_epochs": job.horizon,
        "code": fingerprint(training=True),
        "arguments": args,
        "lora": lora,
        "packages": {k: version(k) for k in packages},
    }
    folder = out / "checkpoints"
    if out.exists() and json.loads((out / "config.json").read_text()) != config:
        raise ValueError(f"Training configuration changed in {out}. Use a separate output root.")
    write_json(out / "config.json", config)
    resume = get_last_checkpoint(str(folder)) if folder.is_dir() else None
    set_seed(job.seed)
    tokenizer = AutoTokenizer.from_pretrained(name, revision=pin)
    if tokenizer.eos_token_id is None:
        raise ValueError("Training requires EOS")
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right" if job.suite == "sft" else "left"
    dataset = Dataset.from_list([encode(r, tokenizer) for r in examples(job)])
    base = AutoModelForCausalLM.from_pretrained(name, revision=pin, torch_dtype=torch.bfloat16)
    native_eos = base.generation_config.eos_token_id
    config_eos = base.config.eos_token_id
    base.config.use_cache = False
    base.enable_input_require_grads()
    model = get_peft_model(base, LoraConfig(**lora), autocast_adapter_dtype=True)

    class EpochTwo(TrainerCallback):
        # Keep the original LR horizon when seed 42 reaches the reported epoch.
        def on_epoch_end(self, args, state, control, **kwargs):
            if state.epoch >= 2:
                control.should_training_stop = True
            return control

    common = {
        "model": model,
        "processing_class": tokenizer,
        "train_dataset": dataset,
        "callbacks": [EpochTwo()],
    }
    if job.suite == "sft":
        trainer = Trainer(
            **common,
            args=TrainingArguments(output_dir=str(folder), **args),
            data_collator=default_data_collator,
        )
    else:
        from trl import GRPOConfig, GRPOTrainer

        model.name_or_path = str(Path(cached_file(name, "config.json", revision=pin)).parent)
        model.generation_config.eos_token_id = tokenizer.eos_token_id
        with rollout.resident_engine():
            trainer = GRPOTrainer(
                **common,
                reward_funcs=correctness,
                args=GRPOConfig(
                    output_dir=str(folder), **args, **rollout.arguments(tokenizer.eos_token_id)
                ),
            )
        rollout.check_trainer(trainer, tokenizer)
    saved = json.loads((Path(resume) / "trainer_state.json").read_text()) if resume else None
    if saved and abs(saved["epoch"] - 2) < 1e-5:
        # A previous run finished optimization but was interrupted during export.
        from peft import set_peft_model_state_dict
        from safetensors.torch import load_file

        set_peft_model_state_dict(model, load_file(str(Path(resume) / "adapter_model.safetensors")))
        epoch = 2
        logs = saved["log_history"]
    else:
        trainer.train(resume_from_checkpoint=resume)
        epoch = trainer.state.epoch
        logs = trainer.state.log_history
    if job.suite == "grpo" and not any(row.get("grad_norm", 0) > 0 for row in logs):
        raise ValueError(
            "GRPO ended without any nonzero gradient. Check the rollout outputs and reward."
        )
    if abs(epoch - 2) > 1e-5:
        raise ValueError(f"Expected epoch 2, observed {epoch}")
    export = out / "export"
    merged = model.merge_and_unload()
    merged.config.use_cache = True
    merged.generation_config.eos_token_id = native_eos
    merged.config.eos_token_id = config_eos
    merged.save_pretrained(export, safe_serialization=True)
    tokenizer.save_pretrained(export)
    write_json(
        out / "manifest.json",
        {
            "epoch": epoch,
            "examples": len(dataset),
            "config": config,
            "files": {
                str(p.relative_to(export)): file_hash(p) for p in export.rglob("*") if p.is_file()
            },
        },
    )
    print(f"Saved {export}")
