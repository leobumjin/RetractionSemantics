"""Strict ID-aligned stage scoring. Invalid completions remain in the denominator."""

import json
import re


def unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate JSON key")
        out[k] = v
    return out


def load_completion(text):
    """Accept bare JSON or one enclosing code fence; keep strict JSON/schema checks."""
    if not isinstance(text, str):
        raise TypeError("completion must be text")
    text = text.strip()
    fence = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    return json.loads(text, object_pairs_hook=unique)


def score_stage(text, expected):
    """Exact target-set and value scoring, independent of output order."""
    result = {
        "stage": expected["stage"],
        "gold": expected,
        "valid": False,
        "target_correct": False,
        "values_correct": False,
        "rules_correct": False,
        "correct": False,
        "error": None,
    }
    try:
        obj = load_completion(text)
        if (
            not isinstance(obj, dict)
            or set(obj) != {"stage", "nodes", "rule_ids"}
            or obj["stage"] != expected["stage"]
        ):
            raise ValueError("unexpected stage schema or stage name")
        if not isinstance(obj["nodes"], list) or not isinstance(obj["rule_ids"], list):
            raise TypeError("nodes and rule_ids must be arrays")
        values = {}
        for node in obj["nodes"]:
            if (
                not isinstance(node, dict)
                or set(node) != {"node", "value"}
                or not isinstance(node["node"], str)
                or node["value"] not in ("T", "F", "U")
            ):
                raise ValueError("invalid node/value entry")
            if node["node"] in values:
                raise ValueError("duplicate node")
            values[node["node"]] = node["value"]
        if any(not isinstance(r, str) for r in obj["rule_ids"]) or len(set(obj["rule_ids"])) != len(
            obj["rule_ids"]
        ):
            raise ValueError("invalid or duplicate rule ID")
        wanted = {n["node"]: n["value"] for n in expected["nodes"]}
        target_correct = set(values) == set(wanted) and set(obj["rule_ids"]) == set(expected["rule_ids"])
        values_correct = values == wanted
        result.update(
            valid=True,
            target_correct=target_correct,
            values_correct=values_correct,
            rules_correct=set(obj["rule_ids"]) == set(expected["rule_ids"]),
            correct=target_correct and values_correct,
            prediction=obj,
            node_results=[
                {
                    "node": node,
                    "gold": value,
                    "predicted": values.get(node),
                    "correct": values.get(node) == value,
                }
                for node, value in wanted.items()
            ],
            missing_nodes=sorted(set(wanted) - set(values)),
            extra_nodes=sorted(set(values) - set(wanted)),
            missing_rules=sorted(set(expected["rule_ids"]) - set(obj["rule_ids"])),
            extra_rules=sorted(set(obj["rule_ids"]) - set(expected["rule_ids"])),
        )
    except (ValueError, TypeError) as exc:
        result["error"] = str(exc)
    return result


def score_output(record, output, multi):
    try:
        if multi:
            turns = output.get("turns", [output])
            if len(turns) != len(record["expected"]):
                raise ValueError("Wrong turn count")
            texts = [t["text"] for t in turns]
        else:
            obj = load_completion(output["text"])
            if (
                not isinstance(obj, dict)
                or set(obj) != {"stages"}
                or not isinstance(obj["stages"], list)
            ):
                raise ValueError("Expected one stages bundle")
            if len(obj["stages"]) != len(record["expected"]):
                raise ValueError("Wrong stage count")
            texts = [json.dumps(s) for s in obj["stages"]]
        scores = []
        for text, gold in zip(texts, record["expected"], strict=True):
            try:
                stage = load_completion(text)
                if not isinstance(stage, dict) or set(stage) != {"stage", "reason", "nodes", "rule_ids"}:
                    raise ValueError(
                        "Expected a structured CoT stage with stage, reason, nodes, rule_ids"
                    )
                reason = stage["reason"]
                if not isinstance(reason, str) or not reason.strip():
                    raise ValueError("reason must be a nonempty string")
                normalized = {k: stage[k] for k in ("stage", "nodes", "rule_ids")}
                scored = score_stage(json.dumps(normalized), gold)
                scores.append(scored)
            except (ValueError, TypeError, KeyError) as exc:
                scores.append({**score_stage("", gold), "error": str(exc)})
        return scores
    except (ValueError, TypeError, KeyError) as exc:
        return [{**score_stage("", gold), "error": str(exc)} for gold in record["expected"]]
