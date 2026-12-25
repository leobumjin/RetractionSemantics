"""Small offline regressions against the original experiment and its table definitions."""

import csv
import json
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from symret import history, tasks
from symret.data import (
    CUTS,
    DATASETS,
    HISTORY_REPRESENTATIONS,
    METHODS,
    MODELS,
    PROMPT_SETTINGS,
    ROOT,
    VARIANTS,
    VIEWS,
    digest,
    parents,
)
from symret.grid import SUITES, Cell, Job, jobs
from symret.inference import checked_manifest, destination, execute, requests, score
from symret.metrics import Metric, cut_pair, cut_statistics, holm, measurements
from symret.report import compare_reference, estimate, read_scores, report
from symret.reward import reward
from symret.training import arguments, encode


class PromptTests(unittest.TestCase):
    def test_shared_prompts_and_labels(self):
        # Digests were captured before the refactor, including serialized user messages.
        hashes = []
        for dataset in DATASETS:
            for split in ("train", "test"):
                parent = next(parents(dataset, split))
                for variant, method, cut in product(VARIANTS, METHODS, CUTS):
                    if split == "train":
                        for alg in ("grpo", "sft"):
                            row = tasks.training_example(parent, variant, dataset, method, cut, alg)
                            hashes.append(
                                digest(
                                    [row["messages"], row["expected" if alg == "grpo" else "completion"]]
                                )
                            )
                    else:
                        for style, phase in product(PROMPT_SETTINGS, tasks.PHASES):
                            row = tasks.record(parent, variant, dataset, method, cut, phase, style)
                            hashes.append(digest([row["chat"], row["follow"], row["expected"]]))
        self.assertEqual(len(hashes), 384)
        self.assertEqual(
            digest(hashes), "07dad2ffe09aca4be8ddef4b4a8a96829f63ec0d37425275b0377401d770879c"
        )

    def test_history_prompts_and_controls(self):
        hashes = []
        for case in history.cases("test", 1):
            for model, view, style, rep in product(
                ("qwen4", "qwen14"), VIEWS, PROMPT_SETTINGS, HISTORY_REPRESENTATIONS
            ):
                pair = history.records_for(case, style, view, rep, MODELS[model])
                a, b = pair
                self.assertEqual(a["chat"] == b["chat"], view == "values_only")
                self.assertEqual(a["expected"][-1] == b["expected"][-1], a["meta"]["control"])
                hashes.extend(digest([r["chat"], r["follow"], r["expected"]]) for r in pair)
        self.assertEqual(len(hashes), 64)
        self.assertEqual(
            digest(hashes), "5cd2402eb31031e992e0b35e19eb1fc8263262fe2f801e87a159f54523f4f7dd"
        )

    def test_only_public_stages_reach_the_model(self):
        p = next(parents("synthetic", "test"))
        row = tasks.record(p, "plus0", "synthetic", "edit", 1.0, "complete", "multi_turn_conversation")
        payloads = list(requests([(row, seed) for seed in range(5)]))
        self.assertEqual([r["seed"] for r in payloads], list(range(5)))
        for req in payloads:
            self.assertEqual(set(req), {"chat", "follow", "seed"})
            public = json.loads(req["chat"][-1]["content"])
            self.assertEqual(public["given_state_stage"], "prepared")
            self.assertNotIn("expected", public)
            self.assertEqual(len(req["follow"]), 5)
            forward = json.loads(req["follow"][0]["content"])
            self.assertFalse(set(p["cf_probes"]) & set(forward["requested_stages"][0]["node_ids"]))
            for message in req["follow"]:
                self.assertEqual(
                    set(json.loads(message["content"])),
                    {"instruction", "requested_stages", "response_schema"},
                )
        with self.assertRaises(ValueError):
            tasks.training_example(p, "plus0", "synthetic", "edit", 0.5, "sft")


class MetricTests(unittest.TestCase):
    def test_known_vs_all_and_matched_vs_own(self):
        row = {
            "parent_id": "g",
            "target": "A",
            "prior_values": {"A": "T", "B": "U", "C": "U", "D": "T", "E": "F", "F": "U"},
            "gold": {"A": "F", "B": "U", "C": "T", "D": "U", "E": "F", "F": "T"},
            "visited": ["F"],
            "correct": ["A", "B", "C", "F"],
            "seed": 0,
        }
        peer = {**row, "gold": {**row["gold"], "C": "F"}}
        cell = Cell("synthetic", "structured_cot", "edit", 0.5, "complete")
        values = {
            (m.section, m.label): m.mean()
            for m in measurements(Job("qwen4", "greedy"), cell, {0: row}, {0: peer})
        }
        self.assertEqual(values["Retraction", "CF preservation"], 1.0)
        self.assertEqual(values["Paths", "Off-CF BM"], 0.5)
        self.assertEqual(values["Learning", "Off-CF BM"], 0.0)
        self.assertEqual(values["Paths", "Off-CF BU"], 0.0)
        self.assertEqual(values["Learning", "Off-CF BU"], 0.5)
        self.assertEqual(values["Paths", "On-CF BU"], 1.0)

    def test_malformed_output_counts_as_wrong_and_empty_is_missing(self):
        p = next(parents("proofwriter", "test"))
        row = tasks.record(p, "plus0", "proofwriter", "cached_rebuild", 0.5, "forward", "structured_cot")
        outcome = score(row, {"text": '{"stages":[],"stages":[]}'}, False, 0)
        self.assertFalse(outcome["valid"])
        self.assertFalse(outcome["correct"])
        cell = Cell("proofwriter", "structured_cot", "cached_rebuild", 0.5, "forward")
        metrics = measurements(Job("qwen14", "greedy"), cell, {0: outcome})
        self.assertIsNone(metrics[0].mean())
        self.assertEqual(metrics[1].mean(), 0.0)

    def test_history_needs_both_sides(self):
        cell = Cell("symbolic", "structured_cot", "edit", 0.5, "history", "valid_histories")
        rows = {("c", str(i), 0): {"parent_id": "g", "control": False, "exact": i == 1} for i in (0, 1)}
        scores = measurements(Job("qwen4", "history"), cell, rows)
        self.assertEqual(scores[0].mean(), 0.0)
        self.assertIsNone(scores[1].mean())

    def test_parent_macro_and_query_weighting(self):
        m = Metric("Retraction", "Forward BM", "Edit", "synthetic", "structured_cot", 0.5, 0)
        m.add("a", True)
        for _ in range(3):
            m.add("b", False)
        self.assertEqual(m.mean(), 0.5)
        m.section = "Learning"
        self.assertEqual(m.mean(), 0.25)

    def test_bootstrap_pairs_synthetic_views(self):
        a = Metric(
            "Paths",
            "On-CF BU",
            "Edit",
            "synthetic",
            "structured_cot",
            0.5,
            0,
            {"a": (1, 1), "b": (0, 1)},
        )
        b = Metric(
            "Paths",
            "On-CF BU",
            "Edit",
            "synthetic_english",
            "structured_cot",
            0.5,
            0,
            {"a": (0, 1), "b": (1, 1)},
        )
        result = estimate([a, b], True)
        self.assertEqual(result["parents"], 2)
        self.assertEqual((result["mean"], result["lower"], result["upper"]), (0.5, 0.5, 0.5))

    def test_cut_matches_query_reference_and_visit(self):
        cell = Cell("synthetic", "structured_cot", "edit", 0.5, "complete")
        a = {
            "parent_id": "p",
            "prior_values": {"x": "U", "y": "U", "z": "U"},
            "target": "t",
            "visited": ["x", "y", "z"],
            "gold": {"x": "T", "y": "T", "z": "T"},
            "correct": ["y", "z"],
        }
        b = {**a, "gold": {**a["gold"], "y": "F"}, "visited": ["x", "y"], "correct": ["x"]}
        pair = cut_pair(cell, {0: a}, {0: b})
        self.assertEqual([m.totals for m in pair], [{"p": (0, 1)}, {"p": (1, 1)}])
        stats = cut_statistics(pair, draws=64)
        self.assertEqual(stats["delta_pp"], 100)
        self.assertEqual(stats["p"], 1.0)
        self.assertEqual(holm([0.04, 0.01, 0.8, 0.25]), [0.12, 0.04, 0.8, 0.5])


class TrainingTests(unittest.TestCase):
    def test_settings(self):
        for suite in ("grpo", "sft"):
            group = list(jobs(suite))
            self.assertEqual(len(group), 12)
            for job in group:
                self.assertEqual(
                    arguments(job)["num_train_epochs"], 3 if suite == "grpo" and job.seed == 42 else 2
                )
                self.assertEqual(job.temperature, 0.0)
                self.assertEqual(len(list(job.cells())), 16)
        self.assertEqual(list(Job("gemma4", "sampled").generation_seeds), list(range(5)))
        self.assertEqual(Job("qwen14", "sampled").temperature, 0.7)
        with self.assertRaises(ValueError):
            list(jobs("sft", "gemma4"))

    def test_sft_mask(self):
        class Tokenizer:
            eos_token_id = 99

            def apply_chat_template(self, *args, **kwargs):
                return "prefix"

            def __call__(self, text, **kwargs):
                return {"input_ids": [1, 2] if text == "prefix" else [3]}

        row = encode(
            {"messages": [{"role": "user", "content": "task"}], "completion": "answer"}, Tokenizer()
        )
        self.assertEqual(row["labels"], [-100, -100, 3, 99])

    def test_grpo_reward(self):
        target = {"stage": "forward", "nodes": [{"node": "P1", "value": "T"}], "rule_ids": []}
        expected = [target, {**target, "stage": "final_query"}]
        a, b = [{**s, "reason": "R1 supports P1."} for s in expected]

        def value(*stages):
            return reward(json.dumps({"stages": stages}), expected)

        self.assertEqual(value(a, b), 1.0)
        self.assertEqual(value(b), 0.7)
        self.assertEqual(value(a), 0.3)
        self.assertLess(value(b, a), 1.0)
        self.assertLess(value(a, b, b), 0.3)
        self.assertEqual(reward("invalid", expected), 0.0)


class ArtifactTests(unittest.TestCase):
    def test_all_manuscript_rows_have_a_report(self):
        def read(path):
            with path.open() as stream:
                return list(csv.DictReader(stream))

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for suite in SUITES:
                for job in jobs(suite):
                    execute(root, job, limit=1, mock=True)
            main, appendix = [], []
            for suite in ("sampled", "history", "learning", "greedy"):
                rows = report(root, suite, limit=1, mock=True)
                output = root / "reports" / suite / "all"
                self.assertTrue(all("paper_mean" not in r for r in rows))
                if suite == "greedy":
                    cuts = read(output / "cuts.csv")
                    self.assertEqual(len(cuts), 8)
                    self.assertFalse(any("paper_cut_0.5" in r for r in cuts))
                    compare_reference(suite, [], cuts)
                    self.assertEqual(len({(r["model"], r["procedure"]) for r in cuts}), 8)
                    continue
                main.extend(rows)
                if suite != "history":
                    appendix.extend(read(output / "by_dataset.csv"))
            for name, generated, count in (("main", main, 132), ("appendix", appendix, 400)):
                expected = read(ROOT / "reference" / f"{name}.csv")
                self.assertEqual(len(expected), count)
                fields = [field for field in expected[0] if field != "mean"]
                actual = [row for row in generated if row["section"] != "Diagnostics"]
                self.assertCountEqual(
                    [tuple(row[k] for k in fields) for row in actual],
                    [tuple(row[k] for k in fields) for row in expected],
                )

    def test_offline_pipeline_and_integrity(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            job = Job("qwen14", "history")
            cell = next(job.cells())
            execute(root, job, limit=1, mock=True)
            execute(root, job, limit=1, mock=True)
            rows = report(root, "history", "qwen14", limit=1, mock=True)
            self.assertEqual(len(rows), 8)
            self.assertTrue(all(r["parents"] == 1 and r["queries"] == 2 for r in rows))
            self.assertTrue(all("paper_mean" not in r for r in rows))
            compare_reference("history", rows, [])
            self.assertEqual(rows[0]["paper_mean"], 0.012)
            with self.assertRaises(ValueError):
                checked_manifest(root, job, cell, 1, False)
            with self.assertRaises(ValueError):
                checked_manifest(root, job, cell, None, True)
            path = destination(root, job, cell)
            (path / "scores.jsonl.gz").write_bytes(b"broken")
            with self.assertRaisesRegex(ValueError, "checksum"):
                read_scores(root, job, cell, 1, True, {})


if __name__ == "__main__":
    unittest.main()
