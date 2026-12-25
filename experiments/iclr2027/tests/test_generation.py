"""Exercise interleaved multi-turn scheduling with a small in-memory engine."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from symret.models import GenerationConfig, VLLMModel


class Tokenizer:
    def apply_chat_template(self, messages, **kwargs):
        return " ".join(m["content"] for m in messages)

    def __call__(self, text, **kwargs):
        return {"input_ids": list(text.encode())}


class Engine:
    def __init__(self):
        self.queue = {}
        self.peak = 0

    def add_request(self, key, prompt, params):
        self.queue[key] = (prompt["prompt_token_ids"], params)
        self.peak = max(self.peak, len(self.queue))

    def step(self):
        # Complete requests out of order to detect accidental cross-trajectory state.
        key, (ids, params) = self.queue.popitem()
        completion = SimpleNamespace(text=str(params.seed), finish_reason="stop", token_ids=[42])
        return [
            SimpleNamespace(request_id=key, finished=True, prompt_token_ids=ids, outputs=[completion])
        ]


class GenerationTests(unittest.TestCase):
    def setUp(self):
        model = VLLMModel.__new__(VLLMModel)
        model.generation = GenerationConfig(batch_size=2, temperature=0.7)
        model._tokenizer = Tokenizer()
        model._context_limit = 32768
        model._sampling_type = SimpleNamespace
        model._sampling = SimpleNamespace(seed=0)
        model._json_key = "structured_outputs"
        model._json_params = SimpleNamespace
        model._llm = SimpleNamespace(llm_engine=Engine())
        self.model = model
        self.message = {"role": "user", "content": json.dumps({"response_schema": {"type": "object"}})}

    def test_seed_follows_each_request(self):
        requests = [{"chat": [self.message], "follow": [self.message] * 2, "seed": i} for i in range(5)]
        results = list(self.model.generate_records(requests))
        self.assertEqual(self.model._llm.llm_engine.peak, 2)
        self.assertEqual(sorted(i for i, *_ in results), list(range(5)))
        for i, output, chat, *_ in results:
            self.assertEqual([t["text"] for t in output["turns"]], [str(i)] * 3)
            self.assertEqual([m["content"] for m in chat if m["role"] == "assistant"], [str(i)] * 2)
            self.assertTrue(output["structured_output"])

    def test_context_exhaustion_keeps_every_case(self):
        self.model._context_limit = 1
        inputs = [{"chat": [self.message], "follow": [self.message]} for _ in range(4)]
        with self.assertLogs("symret.models", level="WARNING"):
            results = list(self.model.generate_records(inputs))
        self.assertEqual(len(results), len(inputs))
        for _, out, *_ in results:
            self.assertEqual(out["generation_error"], "context_length_exceeded")
            self.assertEqual(len(out["turns"]), 2)
            self.assertTrue(all(turn["text"] == "" for turn in out["turns"]))


if __name__ == "__main__":
    unittest.main()
