"""GRPO rewards partial value accuracy. Evaluation uses the separate strict scorer."""

from collections import Counter

from .scoring import load_completion


def stage_credit(block, gold):
    """Return value accuracy and the schema, scope and rule penalty."""
    penalty = len(set(block) ^ {"stage", "reason", "nodes", "rule_ids"})
    if "reason" in block and (not isinstance(block["reason"], str) or not block["reason"].strip()):
        penalty += 1
    nodes = block.get("nodes", [])
    if not isinstance(nodes, list):
        penalty += 1
        nodes = []
    targets = {n["node"]: n["value"] for n in gold["nodes"]}
    ids = Counter(n["node"] for n in nodes if isinstance(n, dict) and isinstance(n.get("node"), str))
    penalty += sum(ids.values()) - len(ids) + len(set(ids) - targets.keys())
    hits = 0
    for n in nodes:
        if not isinstance(n, dict) or not isinstance(n.get("node"), str):
            penalty += 1
            continue
        penalty += len(set(n) ^ {"node", "value"})
        p = n["node"]
        if ids[p] == 1 and p in targets and n.get("value") == targets[p]:
            hits += 1
    rules = block.get("rule_ids", [])
    if not isinstance(rules, list):
        rules = []
        penalty += 1
    distinct = {r for r in rules if isinstance(r, str)}
    penalty += len(distinct ^ set(gold["rule_ids"])) + len(rules) - len(distinct)
    return hits / len(targets) if targets else 0.0, penalty


def reward(text, expected):
    """70% final, 30% mean over intermediate stages, discounted for format errors."""
    try:
        obj = load_completion(text)
    except (ValueError, TypeError):
        return 0.0
    if not isinstance(obj, dict) or not isinstance(obj.get("stages"), list):
        return 0.0
    names = [s["stage"] for s in expected]
    total = sum(len(s["nodes"]) for s in expected)
    penalty = len(set(obj) - {"stages"})
    blocks = {name: [] for name in names}
    order = []
    for block in obj["stages"]:
        name = block.get("stage") if isinstance(block, dict) else None
        if not isinstance(name, str) or name not in blocks:
            nodes = block.get("nodes", []) if isinstance(block, dict) else []
            penalty += max(1, len(nodes)) if isinstance(nodes, list) else 1
            continue
        blocks[name].append(block)
        order.append(name)
    indices = [names.index(s) for s in order if len(blocks[s]) == 1]
    penalty += sum(a > b for i, a in enumerate(indices) for b in indices[i + 1 :])
    accuracies = {}
    for gold in expected:
        name = gold["stage"]
        if len(blocks[name]) != 1:
            # Missing and duplicate stages both receive zero credit.
            penalty += max(0, len(blocks[name]) - 1)
            accuracies[name] = 0.0
            continue
        accuracies[name], cost = stage_credit(blocks[name][0], gold)
        penalty += cost
    final = accuracies.pop("final_query")
    intermediate = sum(accuracies.values()) / len(accuracies)
    discount = total / (total + penalty)
    return 0.7 * (final * discount) + 0.3 * (intermediate * discount)
