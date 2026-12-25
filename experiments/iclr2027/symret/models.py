"""Continuous vLLM generation with per-trajectory seeds and dependent turns."""

from __future__ import annotations

import json
import logging
import math
import time
import uuid
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GenerationConfig:
    max_new_tokens: int = 8192
    temperature: float = 0.0
    top_p: float = 1.0
    seed: int = 0
    batch_size: int = 64
    thinking: bool = False

    def __post_init__(self) -> None:
        _positive_int("max_new_tokens", self.max_new_tokens)
        _positive_int("batch_size", self.batch_size)
        if not math.isfinite(self.temperature) or not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be a finite number in [0, 2]")
        if not math.isfinite(self.top_p) or not 0 < self.top_p <= 1:
            raise ValueError("top_p must be a finite number in (0, 1]")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError("seed must be a nonnegative integer")
        if not isinstance(self.thinking, bool):
            raise TypeError("thinking must be a boolean")


@dataclass(frozen=True)
class ModelConfig:
    model: str
    tensor_parallel_size: int = 1
    gpu_memory_utilization: float = 0.9
    max_model_len: int | None = None
    dtype: str = "auto"
    trust_remote_code: bool = False
    revision: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.model, str) or not self.model.strip():
            raise ValueError("model must be a nonempty model ID or local path")
        _positive_int("tensor_parallel_size", self.tensor_parallel_size)
        if not math.isfinite(self.gpu_memory_utilization) or not 0 < self.gpu_memory_utilization <= 1:
            raise ValueError("gpu_memory_utilization must be a finite number in (0, 1]")
        if self.max_model_len is not None:
            _positive_int("max_model_len", self.max_model_len)
        if self.dtype not in {"auto", "float16", "bfloat16", "float32", "half", "float"}:
            raise ValueError("dtype must be auto, float16, bfloat16, float32, half, or float")


def _positive_int(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def _public_response_schema(chat):
    """Read only the public contract on the current user turn, never model text."""
    for message in reversed(chat):
        if message["role"] != "user":
            continue
        try:
            payload = json.loads(message["content"])
        except (ValueError, TypeError):
            return None
        return payload.get("response_schema") if isinstance(payload, dict) else None
    return None


def _render_chat(tokenizer: Any, messages: list[dict[str, str]], thinking: bool) -> str:
    if not messages:
        raise ValueError("Each conversation must contain at least one message")
    for message in messages:
        if not isinstance(message, dict) or message.get("role") not in {"system", "user", "assistant"}:
            raise ValueError("Chat messages must use system, user, or assistant roles")
        if not isinstance(message.get("content"), str):
            raise TypeError("Chat message content must be a string")
    kwargs = {"tokenize": False, "add_generation_prompt": True, "enable_thinking": thinking}
    try:
        return tokenizer.apply_chat_template(messages, **kwargs)
    except Exception as exc:
        # Older Gemma templates reject system roles. Preserve the instruction by
        # folding it into the first user turn only when the native template fails.
        template = str(getattr(tokenizer, "chat_template", ""))
        is_gemma = (
            "gemma" in str(getattr(tokenizer, "name_or_path", "")).lower()
            or "<start_of_turn>" in template
        )
        if is_gemma and "system" in str(exc).lower() and messages[0]["role"] == "system":
            merged = [dict(message) for message in messages[1:]]
            if not merged or merged[0]["role"] != "user":
                raise ValueError("Gemma system instructions must precede a user message") from exc
            merged[0]["content"] = messages[0]["content"] + "\n\n" + merged[0]["content"]
            return tokenizer.apply_chat_template(merged, **kwargs)
        raise ValueError(
            "Cannot render the model's chat template. Use an instruction/chat model "
            f"with a supported tokenizer template. Original error: {exc}"
        ) from exc


class ContextLengthExceeded(ValueError):
    """A sample cannot fit even one output token; other samples can continue."""


CONTEXT_POLICY = "adaptive_output_budget_sample_failure_v2"


def _output_budget(
    prompt_tokens: int, limit: int | None, generation: GenerationConfig, index: int
) -> int:
    """Keep the full input and reserve only the available decode capacity."""
    if limit is None:
        raise ValueError("Cannot determine the model context limit; set max_model_len explicitly")
    available = limit - prompt_tokens
    if available < 1:
        raise ContextLengthExceeded(
            f"Conversation {index} requires {prompt_tokens} prompt tokens + at least 1 output token, "
            f"exceeding the model context limit ({limit}); inputs are never truncated."
        )
    return min(generation.max_new_tokens, available)


class VLLMModel:
    """In-process vLLM inference using the tokenizer's native chat template."""

    def __init__(self, config: ModelConfig, generation: GenerationConfig) -> None:
        try:
            import torch
            from transformers import AutoTokenizer
            from vllm import LLM, SamplingParams
        except ImportError as exc:
            raise RuntimeError(
                f"vLLM runtime import failed: {exc}. Install requirements/inference.txt."
            ) from exc
        if not torch.cuda.is_available():
            raise RuntimeError(
                "CUDA is unavailable. Refusing vLLM startup; install a CUDA/PyTorch "
                "stack compatible with this machine's NVIDIA driver."
            )
        self.config = config
        self.generation = generation
        tokenizer_kwargs: dict[str, Any] = {
            "trust_remote_code": config.trust_remote_code,
        }
        if config.revision is not None:
            tokenizer_kwargs["revision"] = config.revision
        # Initialize the native tokenizer before the vLLM
        # engine instead of depending on the engine-owned tokenizer wrapper.
        self._tokenizer = AutoTokenizer.from_pretrained(config.model, **tokenizer_kwargs)
        kwargs: dict[str, Any] = {
            "model": config.model,
            "tensor_parallel_size": config.tensor_parallel_size,
            "gpu_memory_utilization": config.gpu_memory_utilization,
            "dtype": config.dtype,
            "trust_remote_code": config.trust_remote_code,
            "seed": generation.seed,
            "enable_prefix_caching": True,
            "max_num_seqs": generation.batch_size,
        }
        if config.max_model_len is not None:
            kwargs["max_model_len"] = config.max_model_len
        if config.revision is not None:
            kwargs["revision"] = config.revision
            kwargs["tokenizer_revision"] = config.revision
        self._llm = LLM(**kwargs)
        engine = self._llm.llm_engine
        engine_config = getattr(engine, "model_config", None)
        if engine_config is None:
            engine_config = getattr(getattr(engine, "vllm_config", None), "model_config", None)
        self._context_limit = getattr(engine_config, "max_model_len", config.max_model_len)
        self._sampling_type = SamplingParams
        from vllm import sampling_params as sampling_module

        self._json_params = getattr(sampling_module, "StructuredOutputsParams", None)
        self._json_key = "structured_outputs"
        if self._json_params is None:
            self._json_params = getattr(sampling_module, "GuidedDecodingParams", None)
            self._json_key = "guided_decoding"
        self._sampling = SamplingParams(
            max_tokens=generation.max_new_tokens,
            temperature=generation.temperature,
            top_p=generation.top_p,
            seed=generation.seed,
            n=1,
        )

    def generate_records(self, records):
        """Yield completed samples while continuously refilling the request pool.

        batch_size limits concurrent samples, including their dependent followup.
        Each yielded item is (index, output, final_chat, acknowledgment, seconds).
        """
        engine = self._llm.llm_engine
        pending = iter(enumerate(records))
        active = {}
        ready = []
        prefix = uuid.uuid4().hex

        def submit(index, chat, follow, turns, started, request_seed):
            text = _render_chat(self._tokenizer, chat, self.generation.thinking)
            ids = self._tokenizer(text, add_special_tokens=False, truncation=False)["input_ids"]
            try:
                budget = _output_budget(len(ids), self._context_limit, self.generation, index)
            except ContextLengthExceeded as exc:
                failed = {
                    "text": "",
                    "finish_reason": "context_length_exceeded",
                    "error": str(exc),
                    "prompt_tokens": len(ids),
                    "completion_tokens": 0,
                    "context_limit": self._context_limit,
                    "requested_max_new_tokens": self.generation.max_new_tokens,
                    "effective_max_new_tokens": 0,
                    "context_limited": True,
                }
                # Pad only unexecuted scores, never synthesize model answers. Keep
                # planned public requests separately so later replay is exact.
                skipped = [{"text": "", "finish_reason": "not_generated_context_error"} for _ in follow]
                output = {
                    **failed,
                    "generation_error": "context_length_exceeded",
                    "failed_at_turn": len(turns),
                    "turns": turns + [failed] + skipped,
                    "unexecuted_followups": list(follow),
                }
                ready.append(
                    (index, output, chat, turns[0] if turns else None, time.monotonic() - started)
                )
                logging.getLogger(__name__).warning(
                    "[CONTEXT ERROR] sample=%s turn=%s prompt=%s limit=%s | recorded failure; continuing",
                    index,
                    len(turns),
                    len(ids),
                    self._context_limit,
                )
                return

            sampling = self._sampling
            schema = _public_response_schema(chat)
            if (
                budget != self.generation.max_new_tokens
                or schema is not None
                or request_seed != self.generation.seed
            ):
                extra = {}
                if schema is not None:
                    if getattr(self, "_json_params", None) is None:
                        raise RuntimeError(
                            "Structured decoding requires the vLLM version in requirements/inference.txt"
                        )
                    extra[self._json_key] = self._json_params(json=schema)
                sampling = self._sampling_type(
                    max_tokens=budget,
                    temperature=self.generation.temperature,
                    top_p=self.generation.top_p,
                    seed=request_seed,
                    n=1,
                    **extra,
                )
            if budget != self.generation.max_new_tokens:
                logging.getLogger(__name__).warning(
                    "[CONTEXT] sample=%s turn=%s prompt=%s limit=%s output_budget=%s->%s (input preserved)",
                    index,
                    len(turns),
                    len(ids),
                    self._context_limit,
                    self.generation.max_new_tokens,
                    budget,
                )
            request_id = f"{prefix}-{index}-{len(turns)}"
            engine.add_request(request_id, {"prompt_token_ids": ids}, sampling)
            active[request_id] = (index, chat, follow, turns, started, budget, request_seed)

        def refill():
            while len(active) < self.generation.batch_size:
                item = next(pending, None)
                if item is None:
                    break
                index, record = item
                follow = record.get("follow") or []
                if isinstance(follow, dict):
                    follow = [follow]
                submit(
                    index,
                    record["chat"],
                    list(follow),
                    [],
                    time.monotonic(),
                    record.get("seed", self.generation.seed),
                )

        try:
            refill()
            while active or ready:
                completed = list(ready)
                ready.clear()
                for output in engine.step() if active else []:
                    if not output.finished:
                        continue
                    index, chat, follow, turns, started, budget, request_seed = active.pop(
                        output.request_id
                    )
                    completion = output.outputs[0]
                    result = {
                        "text": completion.text,
                        "finish_reason": completion.finish_reason,
                        "prompt_tokens": len(output.prompt_token_ids),
                        "completion_tokens": len(completion.token_ids),
                        "requested_max_new_tokens": self.generation.max_new_tokens,
                        "effective_max_new_tokens": budget,
                        "context_limit": self._context_limit,
                        "context_limited": budget < self.generation.max_new_tokens,
                        "structured_output": _public_response_schema(chat) is not None,
                    }
                    if follow:
                        chat = chat + [{"role": "assistant", "content": result["text"]}, follow[0]]
                        submit(index, chat, follow[1:], turns + [result], started, request_seed)
                    else:
                        if turns:
                            result["turns"] = turns + [dict(result)]
                        completed.append(
                            (
                                index,
                                result,
                                chat,
                                turns[0] if turns else None,
                                time.monotonic() - started,
                            )
                        )
                # Refill before handing results to the writer; no batch barrier.
                refill()
                completed.extend(ready)
                ready.clear()
                yield from completed
        finally:
            if active:
                engine.abort_request(list(active))

    def close(self) -> None:
        engine = getattr(getattr(self, "_llm", None), "llm_engine", None)
        shutdown = getattr(engine, "shutdown", None)
        if not callable(shutdown):
            # vLLM V1 LLMEngine has no shutdown(); the worker process is owned
            # by its EngineCoreClient. Dropping the wrapper alone is insufficient.
            shutdown = getattr(getattr(engine, "engine_core", None), "shutdown", None)
        if callable(shutdown):
            shutdown()
        self._llm = None
        self._tokenizer = None
        import gc

        gc.collect()
