"""Check the worked library example against the paper oracle and scorer."""

import re
import unittest
from pathlib import Path

from experiments.iclr2027.symret.oracle import solve
from experiments.iclr2027.symret.scoring import score_output
from experiments.iclr2027.symret.tasks import record

DOCS = Path(__file__).resolve().parents[2] / "docs"
TASKS = (DOCS / "tasks/index.html").read_text(encoding="utf-8")
RULES = (DOCS / "rules/index.html").read_text(encoding="utf-8")


def library_case():
    nodes = [["Monday"], ["Open"], ["Borrow"]]

    def literal(i, value="T"):
        return {"proposition": nodes[i], "value": value}

    def rule(name, source, target, value="T"):
        return {
            "id": name, "source": name,
            "body": [literal(source, value)], "head": literal(target, value),
        }

    rules = [rule("notice", 0, 1), rule("allow", 1, 2), rule("forbid", 1, 2, "F")]
    initial = {
        "case_id": "library",
        "facts": [["Monday", "+"]],
        "values": [literal(i) for i in range(3)],
        "histories": [
            {
                "proposition": nodes[i],
                "records": [{"source": source, "value": "T", "valid": True, "id": i + 1}],
            }
            for i, source in enumerate(["fact:monday", "notice", "allow"])
        ],
    }
    return {
        "parent_id": "library",
        "graph": {"nodes": nodes, "rules": rules, "priority": False, "preferences": []},
        "withdraw": ["Open", "+"], "query": ["Borrow"],
        "variants": {"example": initial}, "probes": ["P3"], "cf_probes": [],
    }


class StatementExamples(unittest.TestCase):
    def test_all_six_stages_match_both_procedures(self):
        table = TASKS.split('class="trace-table">')[1].split("</table>")[0]
        displayed = re.findall(r'<td[^>]*>([TFU])</td>', table)
        edit, rebuild = [
            solve(library_case(), "example", method, 0.5)["values"]
            for method in ("edit", "cached_rebuild")
        ]
        expected = []
        for stage in ("prepared", "after_withdrawal", "after_forward", "after_backward",
                      "after_cf_assignment", "final"):
            self.assertEqual(edit[stage]["P2"], rebuild[stage]["P2"])
            expected.extend([edit[stage]["P2"], edit[stage]["P3"], rebuild[stage]["P3"]])
        self.assertEqual(displayed, expected)

    def test_forward_response_passes_the_actual_scorer(self):
        response = TASKS.split("<pre><code>")[1].split("</code></pre>")[0]
        prompt = record(library_case(), "example", "synthetic", "edit", 0.5, "forward", "structured_cot")
        result, = score_output(prompt, {"text": response}, multi=False)
        self.assertTrue(result["correct"], result)

    def test_both_directions_link_to_the_corresponding_examples(self):
        for page, path, target in ((TASKS, "rules", RULES), (RULES, "tasks", TASKS)):
            anchors = re.findall(rf'href="\.\./{path}/#([^"]+)"', page)
            self.assertTrue(anchors)
            for anchor in anchors:
                self.assertIn(f'id="{anchor}"', target)
        self.assertEqual(set(re.findall(r'data-example="(\d+)"', RULES)), set("12345678"))
        self.assertEqual(set(re.findall(r'id="task-tab-(\d+)"', TASKS)), set("1234"))
