"""Build prompts from an explicit public prefix, keeping reference answers separate."""

import json

from . import prompts
from .data import digest
from .oracle import solve

STAGES = {
    "withdrawal": "after_withdrawal",
    "forward": "after_forward",
    "backward": "after_backward",
    "cf_assignment": "after_cf_assignment",
    "cf_propagation": "final",
    "final_query": "final",
}

# Each diagnostic receives a correct prefix. The full run has no corrections.
PHASES = {
    "forward": ("after_withdrawal", ("forward",)),
    "backward": ("after_forward", ("backward",)),
    "cf": ("after_backward", ("cf_assignment", "cf_propagation")),
    "cf_propagation": ("after_cf_assignment", ("cf_propagation",)),
    "complete": ("prepared", tuple(STAGES)),
}


def public_state(ref, start):
    state = ref["states"][start]
    rules = ref["rules"]

    def public_source(source, node):
        if source.startswith(("fact:", "extra_fact:")):
            return source.split(":")[0] + ":" + node
        return rules.get(source, source)

    return {
        "values": [{"node": n, "value": v} for n, v in ref["values"][start].items()],
        "histories": [
            {
                "node": node,
                "records": [
                    {
                        "id": r["id"],
                        "source": public_source(r["source"], node),
                        "value": r["value"],
                        "valid": r["valid"],
                        "phase": "supplied",
                    }
                    for r in state["histories"][p]
                ],
            }
            for p, node in ref["ids"].items()
        ],
    }


def statements(p):
    subject, verb, obj = p
    if verb == "is":
        return {"T": f"{subject} is {obj}.", "F": f"{subject} is not {obj}."}
    return {
        "T": f'The relation "{verb}" holds between "{subject}" and "{obj}".',
        "F": f'The relation "{verb}" does not hold between "{subject}" and "{obj}".',
    }


def payload(parent, variant, dataset, ref, method, phase):
    start, _ = PHASES[phase]
    graph = parent["graph"]
    ids, rules = ref["ids"], ref["rules"]
    plan = ref["plan"]
    groups = {}
    for r in graph["rules"]:
        groups.setdefault(r["source"], []).append(rules[r["id"]])
    preferences = [
        [a, b]
        for preferred, other in graph["preferences"]
        for a in groups.get(preferred, [])
        for b in groups.get(other, [])
    ]

    def literal(item):
        if isinstance(item, dict):
            return {"node": ids[tuple(item["proposition"])], "value": item["value"]}
        return {"node": ids[tuple(item[:-1])], "value": "T" if item[-1] == "+" else "F"}

    facts = [literal(p) for p in parent["variants"][variant]["facts"]]
    target = ref["target"]
    operation = {
        "withdraw": literal(parent["withdraw"]),
        "hold_as": "U",
        "deferred_CF": {"node": target, "value": ref["cf"]},
        "CF_timing": "after_provided_backward_cut",
        "provided_cut": {
            "depth": plan["depth"],
            "rule_ids": [rules[r] for r in plan["rule_ids"]],
            "fact_record_ids": plan["fact_record_ids"],
            "literal_supports": [
                {"node": ids[tuple(v["node"])], "value": v["value"]} for v in plan["literal_supports"]
            ],
            "fingerprint": plan["fingerprint"],
        },
    }
    if dataset == "synthetic_english":
        english = parent["english"]
        renamed = {p[0]: node for p, node in ids.items()}
        public_graph = {
            "nodes": [{**n, "id": renamed[n["id"]]} for n in english["nodes"]],
            "rules": [{**r, "id": rules[r["id"]]} for r in english["rules"]],
        }
        words = {n["id"]: n["statements"] for n in public_graph["nodes"]}
        facts = [{"node": f["node"], "statement": words[f["node"]][f["value"]]} for f in facts]
        for key in ("withdraw", "deferred_CF"):
            operation[key]["statement"] = words[target][operation[key]["value"]]
    else:
        public_graph = {
            "nodes": [
                {
                    "id": node,
                    "proposition": list(p),
                    **({"statements": statements(p)} if dataset != "synthetic" else {}),
                }
                for p, node in ids.items()
            ],
            "rules": [
                {
                    "id": rules[r["id"]],
                    "body": [literal(l) for l in r["body"]],
                    "head": literal(r["head"]),
                }
                for r in graph["rules"]
            ],
        }
    return {
        "graph": public_graph,
        "active_base_facts": facts,
        "aggregation": "original_rule_priority" if graph["priority"] else "recency",
        "rule_preferences": preferences,
        "given_state": public_state(ref, start),
        "given_state_stage": start,
        "probe_node_ids": parent["probes"],
        "given_disabled_rule_ids": sorted(rules[r] for r in ref["states"][start]["disabled"]),
        "operation": operation,
        "assigned_procedure": "full_edit" if method == "edit" else method,
        "requested_endpoint": "final after CF propagation"
        if phase == "complete"
        else STAGES[PHASES[phase][1][-1]],
        "queries": [{"node": p} for p in parent["probes"]],
        "query_scope": "Each stage must report exactly its requested node_ids; final_query reports all queries.",
    }


def record(parent, variant, dataset, method, cut, phase, style):
    ref = solve(parent, variant, method, cut)
    start, names = PHASES[phase]
    public = payload(parent, variant, dataset, ref, method, phase)
    probes = parent["probes"]
    requests = []
    expected = []
    for name in names:
        scope = probes
        if name in ("withdrawal", "cf_assignment"):
            scope = [ref["target"]]
        elif name in ("forward", "backward"):
            scope = [p for p in probes if p not in parent["cf_probes"]]
        requests.append({"stage": name, "node_ids": scope})
        expected.append(
            {
                "stage": name,
                "nodes": [{"node": p, "value": ref["values"][STAGES[name]][p]} for p in scope],
                "rule_ids": sorted(public["operation"]["provided_cut"]["rule_ids"])
                if name == "backward"
                else [],
            }
        )
    chat, follow = prompts.messages(public, requests, style)
    meta = {
        "case_id": parent["variants"][variant]["case_id"],
        "parent_id": parent["parent_id"],
        "variant": variant,
        "target": ref["target"],
        "visited": ref["visited"],
        "prior_values": {p: ref["values"][start][p] for p in probes},
    }
    return {
        "chat": chat,
        "follow": follow,
        "meta": meta,
        "expected": expected,
        "prompt_hash": digest([chat, follow]),
    }


def training_example(parent, variant, dataset, method, cut, algorithm):
    if parent["split"] != "train":
        raise ValueError("Training examples require the train split")
    r = record(parent, variant, dataset, method, cut, "complete", "structured_cot")
    chat = r["chat"]
    if algorithm == "sft":
        public = json.loads(chat[1]["content"])
        public["query_scope"] = "Return only final values for probe_node_ids."
        public.pop("response_schema")
        instruction = "Compute the requested procedure through final_query. Return only one JSON object with key nodes, containing exactly the queried node/value entries. Each value is T, F, or U. Do not output reasoning, intermediate stages, rule_ids, or other fields."
        system = "\n\n".join(
            (
                prompts.COMMON_TASK,
                (prompts.TEMPLATES / prompts.METHOD_FILES[public["assigned_procedure"]])
                .read_text()
                .strip(),
                prompts.RESOLUTION[public["aggregation"]],
                prompts.LOCAL_POLICY,
                instruction,
            )
        )
        chat = [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(public)}]
        return {"messages": chat, "completion": json.dumps({"nodes": r["expected"][-1]["nodes"]})}
    if algorithm != "grpo":
        raise ValueError("Unknown training method")
    return {"messages": chat, "expected": r["expected"]}
