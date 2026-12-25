"""GRPO rollout settings for the reference TRL/vLLM environment."""

from contextlib import contextmanager


def arguments(eos):
    return {
        "num_generations": 4,
        "generation_batch_size": 4,
        "max_completion_length": 8192,
        "temperature": 0.7,
        "top_p": 1.0,
        "top_k": 0,
        "beta": 0.0,
        "use_vllm": True,
        "loss_type": "grpo",
        "scale_rewards": "group",
        "mask_truncated_completions": True,
        "num_iterations": 1,
        "disable_dropout": True,
        "epsilon": 0.2,
        "epsilon_high": 0.2,
        "delta": None,
        "importance_sampling_level": "token",
        "top_entropy_quantile": 1.0,
        "shuffle_dataset": True,
        "vllm_mode": "colocate",
        "vllm_tensor_parallel_size": 1,
        "vllm_gpu_memory_utilization": 0.25,
        "vllm_enable_sleep_mode": False,
        "vllm_importance_sampling_correction": True,
        "vllm_max_model_length": 32768,
        "vllm_importance_sampling_mode": "token_truncate",
        "vllm_importance_sampling_clip_max": 2.0,
        "vllm_importance_sampling_clip_min": None,
        "generation_kwargs": {"stop_token_ids": [eos], "ignore_eos": True},
    }


@contextmanager
def resident_engine():
    """Apply engine flags that are not exposed by the pinned GRPOConfig."""
    from trl.generation import vllm_generation

    original = vllm_generation.LLM

    def eager(*args, **kwargs):
        return original(*args, **{**kwargs, "enforce_eager": True, "enable_sleep_mode": False})

    vllm_generation.LLM = eager
    try:
        yield
    finally:
        vllm_generation.LLM = original


class CheckedEngine:
    def __init__(self, engine):
        self.engine = engine

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def generate(self, prompts, **kwargs):
        ids = [p["prompt_token_ids"] for p in prompts]
        if any(not row or len(row) > 32768 - 8192 for row in ids):
            raise ValueError("GRPO prompt exceeds the training context")
        outputs = self.engine.generate(prompts, **kwargs)
        if len(outputs) != len(ids) or any(
            out.prompt_token_ids != row for out, row in zip(outputs, ids, strict=True)
        ):
            raise RuntimeError("vLLM changed or reordered GRPO prompt token IDs")
        return outputs


def check_trainer(trainer, tokenizer):
    if trainer.eos_token_ids != [tokenizer.eos_token_id]:
        raise ValueError("GRPO generation and loss-mask EOS must match")
    backend = trainer.vllm_generation
    if backend.llm.get_tokenizer().get_vocab() != tokenizer.get_vocab():
        raise ValueError("Rollout and training tokenizers differ")
    backend.llm = CheckedEngine(backend.llm)
