"""Independent cached-frontier retraction, deferred CF, signed propagation.

The given prepared history is the task input. CF protects its target only;
ordinary rule priorities elsewhere are preserved. Both procedures operate locally.
"""

from copy import deepcopy
from dataclasses import dataclass

from .data import CUTS, digest


def atom(literal):
    return tuple(literal[:-1]), "T" if literal[-1] == "+" else "F"


@dataclass
class Rule:
    id: str
    source: str
    body: tuple
    head: tuple


class Oracle:
    def __init__(self, parent, variant):
        graph = parent["graph"]
        raw = parent["variants"][variant]
        self.nodes = [tuple(p) for p in graph["nodes"]]
        self.rank = {p: i for i, p in enumerate(self.nodes)}
        self.initial = {
            "values": {tuple(r["proposition"]): r["value"] for r in raw["values"]},
            "histories": {tuple(r["proposition"]): deepcopy(r["records"]) for r in raw["histories"]},
            "disabled": set(),
            "held": None,
            "protected": None,
            "clock": 0,
        }
        if set(self.initial["values"]) != set(self.nodes) or set(self.initial["histories"]) != set(
            self.nodes
        ):
            raise ValueError("Incomplete prepared state")
        ids = [e["id"] for h in self.initial["histories"].values() for e in h]
        self.initial["clock"] = max(ids, default=0)
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate history event IDs")

        def literal(item):
            return tuple(item["proposition"]), item["value"]

        self.rules = [
            Rule(r["id"], r["source"], tuple(map(literal, r["body"])), literal(r["head"]))
            for r in graph["rules"]
        ]
        self.by_id = {r.id: r for r in self.rules}
        self.incoming = {p: [] for p in self.nodes}
        self.children = {p: set() for p in self.nodes}
        for r in self.rules:
            self.incoming[r.head[0]].append(r)
            for p, _v in r.body:
                self.children[p].add(r.head[0])
        self.prefs = set(map(tuple, graph["preferences"]))
        self.priority = graph["priority"]
        self.facts = {tuple(p[:-1]) for p in raw["facts"]}
        self.target, self.old = atom(parent["withdraw"])
        self.query = tuple(parent["query"])
        self.cf = "F" if self.old == "T" else "T"
        if self.initial["values"][self.target] != self.old:
            raise ValueError("Withdrawal literal not active")
        if self.target == self.query:
            raise ValueError("Query must differ from withdrawal target")
        for p in self.nodes:
            if self.resolve_value(self.initial, p) != self.initial["values"][p]:
                raise ValueError("Prepared value/history mismatch")

    def resolve_value(self, s, p):
        if p == s["held"]:
            return "U"
        if s["protected"] and p == s["protected"][0]:
            return s["protected"][1]
        live = [e for e in s["histories"][p] if e["valid"]]
        if not live:
            return "U"
        if not self.priority:
            return live[-1]["value"]
        facts = [e for e in live if e["source"].startswith(("fact:", "extra_fact:"))]
        if facts:
            vals = {e["value"] for e in facts}
            if len(vals) != 1:
                raise ValueError("Conflicting source facts")
            return next(iter(vals))
        records = [
            (self.by_id[e["source"]].source if e["source"] in self.by_id else e["source"], e["value"])
            for e in live
        ]
        winners = {
            v
            for src, v in records
            if not any(v != w and (other, src) in self.prefs for other, w in records)
        }
        return next(iter(winners)) if len(winners) == 1 else "U"

    def applicable(self, s, r):
        return r.id not in s["disabled"] and all(s["values"][p] == v for p, v in r.body)

    def visit(self, s, p, phase, infer=False, triggers=None):
        for event in s["histories"][p]:
            r = self.by_id.get(event["source"])
            if event["valid"] and r and not self.applicable(s, r):
                event["valid"] = False
        s["values"][p] = self.resolve_value(s, p)
        if not infer or p == s["held"] or (s["protected"] and p == s["protected"][0]):
            return
        for r in self.incoming[p]:
            if triggers is not None and not any(n in triggers for n, v in r.body):
                continue
            if self.applicable(s, r) and not any(
                e["valid"] and e["source"] == r.id for e in s["histories"][p]
            ):
                self.add(s, p, r.head[1], r.id, phase)

    def add(self, s, p, v, source, phase):
        s["clock"] += 1
        s["histories"][p].append(
            {"id": s["clock"], "source": source, "value": v, "valid": True, "phase": phase}
        )
        s["values"][p] = self.resolve_value(s, p)

    def reachable(self, p):
        found = {p}
        todo = [p]
        while todo:
            for child in self.children[todo.pop()]:
                if child not in found:
                    found.add(child)
                    todo.append(child)
        return found

    def maintain(self, s, scope, phase):
        for _ in range(sum(map(len, s["histories"].values())) + 2):
            before = [(s["values"][p], sum(e["valid"] for e in s["histories"][p])) for p in self.nodes]
            for p in self.nodes:
                if p in scope:
                    self.visit(s, p, phase)
            after = [(s["values"][p], sum(e["valid"] for e in s["histories"][p])) for p in self.nodes]
            if after == before:
                return
        raise ValueError("Retraction did not converge")

    def forward(self, withdrawn, method):
        s = deepcopy(withdrawn)
        if method == "edit":
            self.maintain(s, self.reachable(self.target) - {self.target}, "forward")
        elif method == "cached_rebuild":
            pending = self.facts | {self.target}
            done = set()
            while pending:
                p = min(pending, key=self.rank.get)
                pending.remove(p)
                if p in done:
                    continue
                done.add(p)
                before = s["values"][p]
                self.visit(s, p, "forward", infer=True)
                if p == self.target or s["values"][p] == before:
                    continue
                pending.update(
                    r.head[0]
                    for r in self.rules
                    if self.applicable(s, r) and any(n == p for n, v in r.body)
                )
        else:
            raise ValueError("Unknown procedure")
        return s

    def propagate(self, s, start, phase):
        pending = {start}
        steps = 0
        visited = []
        cap = max(100, 20 * len(self.rules) * len(self.nodes))
        while pending:
            trigger = min(pending, key=self.rank.get)
            pending.remove(trigger)
            heads = {
                r.head[0]
                for r in self.rules
                if self.applicable(s, r) and any(n == trigger for n, v in r.body)
            }
            for p in self.nodes:
                if p not in heads or p == start:
                    continue
                before = s["values"][p]
                self.visit(s, p, phase, infer=True, triggers={trigger})
                visited.append(p)
                if s["values"][p] != before:
                    pending.add(p)
                steps += 1
                if steps > cap:
                    raise ValueError("Signed propagation did not converge")
        return visited


def materialize(oracle):
    initial = oracle.initial

    def support_rules(nodes):
        return {
            e["source"]
            for p in nodes
            for e in initial["histories"][p]
            if e["valid"]
            and e["value"] == initial["values"][p]
            and e["source"] in oracle.by_id
            and oracle.applicable(initial, oracle.by_id[e["source"]])
        }

    direct = support_rules({oracle.target})
    near = {p for r in direct for p, v in oracle.by_id[r].body}
    rules = set()
    facts = set()
    literals = set()
    plans = []
    for depth in CUTS:
        if depth == 0.5:
            rules.update(direct)
        if depth == 1.0:
            nodes = near
            literals.update(nodes)
            rules.update(
                r.id
                for r in oracle.rules
                if r.head[0] in nodes and r.head[1] == initial["values"][r.head[0]]
            )
            facts.update(
                e["id"]
                for p in nodes
                for e in initial["histories"][p]
                if e["valid"]
                and e["value"] == initial["values"][p]
                and e["source"].startswith(("fact:", "extra_fact:"))
            )
        plan = {
            "depth": depth,
            "rule_ids": sorted(rules),
            "fact_record_ids": sorted(facts),
            "literal_supports": [
                {"node": list(p), "value": initial["values"][p]} for p in oracle.nodes if p in literals
            ],
        }
        plan["fingerprint"] = digest(
            {k: plan[k] for k in ("rule_ids", "fact_record_ids", "literal_supports")}
        )
        plans.append(plan)
    return plans


def apply_cut(oracle, state, plan):
    """Invalidate exactly listed inputs; resolve scope without adding inference."""
    state = deepcopy(state)
    state["disabled"].update(plan["rule_ids"])
    removed = set(plan["fact_record_ids"])
    scope = {oracle.target}
    scope.update(tuple(lit["node"]) for lit in plan["literal_supports"])
    scope.update(oracle.by_id[r].head[0] for r in plan["rule_ids"])
    for p in oracle.nodes:
        for event in state["histories"][p]:
            if event["source"] in state["disabled"] or event["id"] in removed:
                event["valid"] = False
    oracle.maintain(state, scope, "backward_depth")
    return state


def solve(parent, variant, method, cut):
    """Start each cut at the same prepared state. Keep all six oracle boundaries."""
    oracle = Oracle(parent, variant)
    plan = next(p for p in materialize(oracle) if p["depth"] == cut)
    withdrawn = deepcopy(oracle.initial)
    withdrawn["held"] = oracle.target
    withdrawn["values"][oracle.target] = "U"
    forward = oracle.forward(withdrawn, method)
    backward = apply_cut(oracle, forward, plan)
    assigned = deepcopy(backward)
    assigned["held"] = None
    assigned["protected"] = (oracle.target, oracle.cf)
    oracle.add(assigned, oracle.target, oracle.cf, "CF", "cf_assignment")
    final = deepcopy(assigned)
    visited = oracle.propagate(final, oracle.target, "cf_recompute")
    states = {
        "prepared": oracle.initial,
        "after_withdrawal": withdrawn,
        "after_forward": forward,
        "after_backward": backward,
        "after_cf_assignment": assigned,
        "final": final,
    }
    ids = {p: f"P{i}" for i, p in enumerate(oracle.nodes, 1)}
    rules = {r.id: f"R{i}" for i, r in enumerate(oracle.rules, 1)}
    values = {stage: {ids[p]: s["values"][p] for p in oracle.nodes} for stage, s in states.items()}
    return {
        "ids": ids,
        "rules": rules,
        "plan": plan,
        "states": states,
        "values": values,
        "target": ids[oracle.target],
        "cf": oracle.cf,
        "visited": sorted({ids[p] for p in visited}),
    }
