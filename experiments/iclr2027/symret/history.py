"""Structural templates, activation orders and prompts for the paired history experiment."""

import gzip
import hashlib
import itertools
import json
from copy import deepcopy

from .data import MANIFEST, checked_file
from .history_oracle import HistoryOracle
from .prompts import OUTPUT_MULTI, OUTPUT_SINGLE, REASONING, response_schema


def history_id(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class GraphBuilder:
    def __init__(self):
        self.graph = {"nodes": [], "facts": [], "rules": []}

    def node(self):
        p = f"P{len(self.graph['nodes']) + 1}"
        self.graph["nodes"].append(p)
        return p

    def fact(self):
        p = self.node()
        ident = f"F{len(self.graph['facts']) + 1}"
        self.graph["facts"].append({"id": ident, "node": p, "value": "T"})
        return p, ident

    def rule(self, p, q, value="T", premise="T"):
        i = len(self.graph["rules"]) + 1
        self.graph["rules"].append(
            {
                "id": f"R{i}",
                "order": i,
                "body": [{"node": p, "value": premise}],
                "head": {"node": q, "value": value},
            }
        )
        return f"R{i}"

    def chain(self, p, length):
        last = None
        for _ in range(length):
            q = self.node()
            last = self.rule(p, q)
            p = q
        return p, last


def history_case(lengths, control=False, diamond_branch=None, fanout_width=0):
    if len(lengths) != 3 or any(n < 1 for n in lengths):
        raise ValueError("Three positive branch lengths required")
    if diamond_branch not in (None, 0, 1, 2) or fanout_width not in (0, 1, 2):
        raise ValueError("Invalid structure")
    b = GraphBuilder()
    roots = [b.fact() for _ in range(3)]
    ends = []
    for index, ((p, _), length) in enumerate(zip(roots, lengths, strict=True)):
        if diamond_branch == index:
            left, right, join = b.node(), b.node(), b.node()
            b.rule(p, left)
            b.rule(p, right)
            b.rule(left, join)
            b.rule(right, join)
            p = join
        ends.append(b.chain(p, length)[0])
    target, cut_rule = b.chain(ends[2], 2)
    query = b.node()
    for p, value in zip([ends[0], ends[1], target], ["T", "T" if control else "F", "T"], strict=True):
        b.rule(p, query, value)
    # Branch-level fan-out gives context diversity without making the two
    # initial histories differ merely in their number of support episodes.
    for p in ends:
        for _ in range(fanout_width):
            b.rule(p, b.node())
    engine = HistoryOracle(b.graph)
    orders = [[roots[i][1] for i in order] for order in ((0, 1, 2), (1, 0, 2))]
    initials = [engine.initial(order) for order in orders]
    cf = {"node": target, "value": "F"}
    cut = {"rule_ids": [cut_rule], "fact_ids": []}
    states = [engine.run(initial, cf, cut) for initial in initials]
    if initials[0]["values"] != initials[1]["values"]:
        raise ValueError("Current values differ")
    if sum(map(len, initials[0]["histories"].values())) != sum(
        map(len, initials[1]["histories"].values())
    ):
        raise ValueError("History episode counts differ")
    if (states[0]["final"]["values"][query] == states[1]["final"]["values"][query]) != control:
        raise ValueError("History-pair label contract failed")
    parameters = {"branch_lengths": list(lengths), "control": control}
    if diamond_branch is not None:
        parameters["diamond_branch"] = diamond_branch
    if fanout_width:
        parameters["fanout_width"] = fanout_width
    family = "diamond" if diamond_branch is not None else "fanout" if fanout_width else "chain"
    return {
        "experiment": "history_pair",
        "construction_family": family,
        "parameters": parameters,
        "graph": b.graph,
        "CF": cf,
        "cut": cut,
        "queries": [query],
        "activation_orders": orders,
        "initials": initials,
        "states": states,
    }


def statements(nodes):
    return {
        node: {
            "T": f"Mira holds access credential {i:02d}.",
            "F": f"Mira does not hold access credential {i:02d}.",
        }
        for i, node in enumerate(nodes, 1)
    }


def render(public, representation):
    if representation == "symbolic":
        return public
    if representation != "access":
        raise ValueError("Unknown representation")
    result = deepcopy(public)
    graph = public["graph"]
    words = statements(graph["nodes"])

    def literal(lit):
        return words[lit["node"]][lit["value"]].rstrip(".")

    result["graph"] = {
        "nodes": [{"id": p, "statements": words[p]} for p in graph["nodes"]],
        "facts": [
            {"id": f["id"], "node": f["node"], "statement": literal(f) + "."} for f in graph["facts"]
        ],
        "rules": [
            {
                "id": r["id"],
                "order": r["order"],
                "statement": (
                    "If "
                    + " and ".join(literal(l) for l in r["body"])
                    + ", then "
                    + literal(r["head"])
                    + "."
                )
                if r["body"]
                else literal(r["head"]) + ".",
            }
            for r in graph["rules"]
        ],
    }
    result["CF"] = {**public["CF"], "statement": literal(public["CF"]) + "."}
    result["query_statements"] = [
        {"node": p, "question": f"Does Mira hold access credential {graph['nodes'].index(p) + 1:02d}?"}
        for p in public["queries"]
    ]
    return result


HISTORY_QWEN14_VARIANT = "qwen3_14b_history_multiturn_no_repeat_v1"
HISTORY_QWEN14_OUTPUT = """Output discipline for this history-pair task:
Return exactly ONE JSON object for the currently requested stage, then stop.
rule_ids is NOT a list of rules used in your reasoning. For withdrawal, forward, cf_assignment, cf_propagation and final_query, write "rule_ids": []. For backward, copy the supplied cut.rule_ids once each, without duplicates.
Include each requested node ID exactly once. Never repeat a node ID or rule ID, cycle through a list, restart the answer, or output future stages.
Keep reason to one short sentence. After completing the required fields, close the JSON object immediately. Do not continue with another object or any commentary."""


def history_prompt_variant(model, experiment, style):
    return (
        HISTORY_QWEN14_VARIANT
        if (
            model == "Qwen/Qwen3-14B"
            and experiment == "history_pair"
            and style == "multi_turn_conversation"
        )
        else None
    )


POLICY = """Use the supplied signed DAG, rule order and support histories. T/F/U denote true/false/unknown.
An application remains valid while its rule is enabled and its current premises match. Birth witnesses record provenance, not permanent dependencies.
Among valid records, protected CF governs first, then CF-grounded records, then ordinary records; within each class newest birth governs. No support means U.
Full Edit: hold the CF target U; invalidate unsupported downstream records without new inference; disable the supplied cut sources, propagate invalidations and fallbacks without inference; then insert protected CF. Close ordinary inference in topological node/rule order, then CF-grounded inference, repeating to stability. Renew an ordinary episode when its premises become CF-grounded even if their values are unchanged.
Report only the requested IDs after each requested stage. Unrelated reference histories carry no support in the task graph."""


def records_for(case, style, view="valid_histories", representation="symbolic", model=None):
    variants = [
        (str(i), "full_edit", initial, case["states"][i]) for i, initial in enumerate(case["initials"])
    ]
    result = []
    for side, method, initial, states in variants:
        scopes = [
            ("withdrawal", "after_withdrawal"),
            ("forward", "after_forward"),
            ("backward", "after_backward"),
            ("cf_assignment", "after_cf_assignment"),
            ("cf_propagation", "final"),
            ("final_query", "final"),
        ]
        requests = [{"stage": stage, "node_ids": case["queries"]} for stage, _ in scopes]
        expected = [
            {
                "stage": stage,
                "nodes": [{"node": p, "value": states[boundary]["values"][p]} for p in case["queries"]],
                "rule_ids": case["cut"]["rule_ids"] if stage == "backward" else [],
            }
            for stage, boundary in scopes
        ]
        public = {
            "graph": case["graph"],
            "given_values": initial["values"],
            "CF": case["CF"],
            "cut": case["cut"],
            "assigned_procedure": method,
            "queries": case["queries"],
        }
        if view == "valid_histories":
            public["given_histories"] = initial["histories"]
        elif view != "values_only":
            raise ValueError("Unknown history view")
        public = render(public, representation)
        multi = style == "multi_turn_conversation"
        public["requested_stages"] = requests[:1] if multi else requests
        public["response_schema"] = response_schema(public["requested_stages"], multi)
        chat = [
            {
                "role": "system",
                "content": "\n\n".join([POLICY, REASONING, OUTPUT_MULTI if multi else OUTPUT_SINGLE]),
            },
            {"role": "user", "content": json.dumps(public, sort_keys=True)},
        ]
        follow = (
            [
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "instruction": "Continue your computation; return only the requested complete JSON stage object.",
                            "requested_stages": [r],
                            "response_schema": response_schema([r], True),
                        }
                    ),
                }
                for r in requests[1:]
            ]
            if multi
            else []
        )
        variant = history_prompt_variant(model, case["experiment"], style)
        if variant:
            chat[0]["content"] += "\n\n" + HISTORY_QWEN14_OUTPUT
            for turn in follow:
                payload = json.loads(turn["content"])
                payload["instruction"] += "\n" + HISTORY_QWEN14_OUTPUT
                turn["content"] = json.dumps(payload)
        meta = {
            "case_id": case["case_id"],
            "parent_id": case["parent_id"],
            "side": side,
            "control": case["parameters"]["control"],
        }
        if variant:
            meta["prompt_variant"] = variant
        result.append(
            {
                "chat": chat,
                "follow": follow,
                "expected": expected,
                "meta": meta,
                "prompt_hash": history_id([chat, follow]),
            }
        )
    return result


def templates(split, limit=None):
    """Recreate all 6³ × 6 structures, selecting only the frozen parent IDs."""
    with gzip.open(checked_file(MANIFEST["history"]), "rt") as stream:
        index = json.load(stream)["parent_ids_by_experiment_split"]
    chosen = set(index["history_pair/" + split])
    matches = []
    for lengths in itertools.product(range(1, 7), repeat=3):
        for diamond, fanout in [(None, 0), (0, 0), (1, 0), (2, 0), (None, 1), (None, 2)]:
            params = {"branch_lengths": list(lengths)}
            if diamond is not None:
                params["diamond_branch"] = diamond
            if fanout:
                params["fanout_width"] = fanout
            parent = history_id(["history_pair", params])
            if parent in chosen:
                matches.append((parent, lengths, diamond, fanout))
    if {row[0] for row in matches} != chosen:
        raise ValueError("History templates do not cover the frozen split")
    return sorted(matches, key=lambda t: history_id([MANIFEST["split_seed"], t[0]]))[:limit]


def cases(split, limit=None):
    for parent, lengths, diamond, fanout in templates(split, limit):
        for control in (False, True):
            case = history_case(lengths, control, diamond, fanout)
            case.update(parent_id=parent, case_id=history_id([parent, control]), split=split)
            yield case
