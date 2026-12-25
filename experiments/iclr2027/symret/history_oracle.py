"""Closure-based Edit with renewed CF-grounded supports for history pairs."""

import heapq
from copy import deepcopy


class HistoryOracle:
    def __init__(self, graph):
        self.graph = deepcopy(graph)
        self.nodes = list(graph["nodes"])
        if len(set(self.nodes)) != len(self.nodes):
            raise ValueError("Duplicate node IDs")
        if len({r["order"] for r in graph["rules"]}) != len(graph["rules"]):
            raise ValueError("Rule order must be unique")
        if len({f["id"] for f in graph["facts"]}) != len(graph["facts"]):
            raise ValueError("Duplicate fact IDs")
        if len({f["node"] for f in graph["facts"]}) != len(graph["facts"]):
            raise ValueError("One original Base fact per node required")
        literals = (
            list(graph["facts"])
            + [r["head"] for r in graph["rules"]]
            + [lit for r in graph["rules"] for lit in r["body"]]
        )
        if any(l["node"] not in self.nodes or l["value"] not in ("T", "F") for l in literals):
            raise ValueError("Unknown node or invalid signed literal")
        self.rules = {r["id"]: deepcopy(r) for r in graph["rules"]}
        if len(self.rules) != len(graph["rules"]):
            raise ValueError("Duplicate rule IDs")
        self.incoming = {p: [] for p in self.nodes}
        self.children = {p: set() for p in self.nodes}
        indegree = dict.fromkeys(self.nodes, 0)
        for r in self.rules.values():
            p = r["head"]["node"]
            self.incoming[p].append(r)
            for lit in r["body"]:
                q = lit["node"]
                if p not in self.children[q]:
                    self.children[q].add(p)
                    indegree[p] += 1
        rank = {p: i for i, p in enumerate(self.nodes)}
        ready = [rank[p] for p in self.nodes if indegree[p] == 0]
        heapq.heapify(ready)
        ordered = []
        while ready:
            p = self.nodes[heapq.heappop(ready)]
            ordered.append(p)
            for q in self.children[p]:
                indegree[q] -= 1
                if indegree[q] == 0:
                    heapq.heappush(ready, rank[q])
        if len(ordered) != len(self.nodes):
            raise ValueError("Paper reference requires a DAG; no cycle projection is performed")
        self.nodes = ordered
        for rules in self.incoming.values():
            rules.sort(key=lambda r: r["order"])
        self.facts = {f["id"]: deepcopy(f) for f in graph["facts"]}

    def empty(self):
        return {
            "clock": 0,
            "values": dict.fromkeys(self.nodes, "U"),
            "histories": {p: [] for p in self.nodes},
            "disabled_rules": [],
            "disabled_facts": [],
            "held": None,
            "cf_touched": [],
        }

    @staticmethod
    def governor(state, node):
        if node == state["held"]:
            return None
        return max(
            (r for r in state["histories"][node] if r["valid"]),
            key=lambda r: (r["priority"], r["birth_order"]),
            default=None,
        )

    def resolve(self, state, node):
        winner = self.governor(state, node)
        state["values"][node] = winner["value"] if winner else "U"

    def birth(self, state, node, value, source, body=(), cf=False, source_fact=False):
        grounded = cf or any((g := self.governor(state, l["node"])) and g["cf_grounded"] for l in body)
        state["clock"] += 1
        event = {
            "id": state["clock"],
            "source": source,
            "value": value,
            "valid": True,
            "birth_order": state["clock"],
            "priority": 2 if cf else 1 if grounded else 0,
            "cf_grounded": bool(grounded),
            "source_fact": source_fact,
            "premise_witnesses": [self.governor(state, l["node"])["id"] for l in body],
        }
        state["histories"][node].append(event)
        self.resolve(state, node)
        return event

    def applicable(self, state, rule):
        return rule["id"] not in state["disabled_rules"] and all(
            l["node"] != state["held"] and state["values"][l["node"]] == l["value"] for l in rule["body"]
        )

    def inspect(self, state, node, infer=True, inference_class=None):
        for event in state["histories"][node]:
            if not event["valid"] or event["source_fact"] or event["priority"] == 2:
                continue
            if not self.applicable(state, self.rules[event["source"]]):
                event["valid"] = False
        self.resolve(state, node)
        if not infer or node == state["held"]:
            return
        for rule in self.incoming[node]:
            if not self.applicable(state, rule):
                continue
            grounded = any(
                (g := self.governor(state, l["node"])) and g["cf_grounded"] for l in rule["body"]
            )
            if inference_class == "ordinary" and grounded or inference_class == "cf" and not grounded:
                continue
            if grounded and node not in state["cf_touched"]:
                state["cf_touched"].append(node)
            old = next(
                (e for e in state["histories"][node] if e["valid"] and e["source"] == rule["id"]), None
            )
            if old is not None and not old["cf_grounded"] and grounded:
                old["valid"] = False
                old = None
            if old is None:
                self.birth(state, node, rule["head"]["value"], rule["id"], rule["body"])

    def closure(self, state):
        for _ in range(2 * len(self.nodes) + 2):
            before = (state["clock"], tuple(state["values"].values()))
            for kind in ("ordinary", "cf"):
                for node in self.nodes:
                    self.inspect(state, node, inference_class=kind)
            if before == (state["clock"], tuple(state["values"].values())):
                return state
        raise ValueError("Paper closure failed to converge")

    def add_sources(self, state, ids=None):
        ids = list(self.facts) if ids is None else ids
        for ident in ids:
            if ident in state["disabled_facts"]:
                continue
            fact = self.facts[ident]
            self.birth(state, fact["node"], fact["value"], ident, source_fact=True)

    def initial(self, activation_order=None):
        state = self.empty()
        if activation_order is None:
            self.add_sources(state)
            self.closure(state)
        else:
            if set(activation_order) != set(self.facts) or len(activation_order) != len(self.facts):
                raise ValueError("Activation history must cover the same source facts exactly once")
            for ident in activation_order:
                self.add_sources(state, [ident])
                self.closure(state)
        self.validate(state, closure=True)
        return state

    def cut(self, state, cut):
        if not set(cut["rule_ids"]) <= set(self.rules) or not set(cut["fact_ids"]) <= set(self.facts):
            raise ValueError("Unknown cut IDs")
        state["disabled_rules"] = sorted(set(state["disabled_rules"]) | set(cut["rule_ids"]))
        state["disabled_facts"] = sorted(set(state["disabled_facts"]) | set(cut["fact_ids"]))
        for node in self.nodes:
            for event in state["histories"][node]:
                if (
                    event["source"] in state["disabled_rules"]
                    or event["source"] in state["disabled_facts"]
                ):
                    event["valid"] = False
            self.resolve(state, node)

    def insert_cf(self, state, cf):
        state["held"] = None
        self.birth(state, cf["node"], cf["value"], "CF", cf=True)

    def run(self, initial, cf, cut):
        self.validate(initial, closure=True)
        state = deepcopy(initial)
        state["held"] = cf["node"]
        self.resolve(state, cf["node"])
        checkpoints = {"prepared": deepcopy(initial), "after_withdrawal": deepcopy(state)}
        for node in self.nodes:
            if node != cf["node"]:
                self.inspect(state, node, infer=False)
        checkpoints["after_forward"] = deepcopy(state)
        self.cut(state, cut)
        for node in self.nodes:
            self.inspect(state, node, infer=False)
        checkpoints["after_backward"] = deepcopy(state)
        self.insert_cf(state, cf)
        checkpoints["after_cf_assignment"] = deepcopy(state)
        self.closure(state)
        self.validate(state, closure=True, cf=cf)
        checkpoints["final"] = deepcopy(state)
        return checkpoints

    def validate(self, state, closure=False, cf=None):
        ids = [e["id"] for es in state["histories"].values() for e in es]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate support identities")
        for node in self.nodes:
            old = state["values"][node]
            copy = {**state, "values": dict(state["values"])}
            self.resolve(copy, node)
            if copy["values"][node] != old:
                raise ValueError("Inconsistent resolved value")
            active = [e["source"] for e in state["histories"][node] if e["valid"]]
            if len(active) != len(set(active)):
                raise ValueError("Multiple live episodes per rule")
            for event in state["histories"][node]:
                if any(w not in ids or w >= event["id"] for w in event["premise_witnesses"]):
                    raise ValueError("Invalid birth witness")
                if event["valid"] and event["priority"] != 2 and not event["source_fact"]:
                    rule = self.rules[event["source"]]
                    if closure and not self.applicable(state, rule):
                        raise ValueError("Stale live support at closure")
                    if (
                        closure
                        and any(
                            (g := self.governor(state, l["node"])) and g["cf_grounded"]
                            for l in rule["body"]
                        )
                        and not event["cf_grounded"]
                    ):
                        raise ValueError("Unrenewed CF support")
            if closure:
                for rule in self.incoming[node]:
                    if self.applicable(state, rule) != (rule["id"] in active):
                        raise ValueError("Not closed")
        if cf and state["values"][cf["node"]] != cf["value"]:
            raise ValueError("Protected CF lost")
