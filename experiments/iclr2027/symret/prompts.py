"""System instructions and model-visible stage contracts shared by both procedures."""

import json
from pathlib import Path

from .data import PROMPT_SETTINGS

TEMPLATES = Path(__file__).parent / "templates"
COMMON_TASK = (TEMPLATES / "task.txt").read_text().strip()
METHOD_FILES = {"full_edit": "edit.txt", "cached_rebuild": "rebuild.txt"}
LOCAL_POLICY = """Evaluation policy
Use supplied node/rule order. Continue after given_state_stage; execute only requested_stages using P/R IDs.
Retraction holds target U. Backward simultaneously disables the supplied cut rule/fact records, then maintains only their heads, literal_supports, and target until stable, without inference.
cf_assignment inserts deferred_CF and protects only its target. cf_propagation starts there: visit heads of applicable outgoing rules, invalidate unsupported records, add missing applications of those rules, and expand a head only if its value changes. No episode renewal or separate global closure. final_query reports the endpoint without further updates."""

RESOLUTION = {
    "recency": "Aggregation: among valid records, the newest birth order governs.",
    "original_rule_priority": "Aggregation: surviving Base facts govern; otherwise remove supports opposed by a preferred rule support. If remaining supports disagree, resolve U. Use the supplied rule_preferences.",
}

REASONING = """Compute the requested operation using the supplied histories. In "reason", identify the decisive support using P/R IDs in one short sentence per stage, within 500 tokens total across all stages. Write every required JSON field completely, including "rule_ids": [] when empty. A stage answer must end with a closing brace, not a bare field name. Do not use initial values as answers unless the operation preserves them."""

OUTPUT_SINGLE = """Prediction: structured CoT
Compute every requested stage in order and provide a short support-based reason at each stage.
Return only one JSON object with key "stages": one stage object per requested stage, in order. Each has exactly "stage", "reason", "nodes", "rule_ids"; node entries have "node", "value". Report exactly requested IDs. A value is one string: "T", "F", or "U". rule_ids lists the supplied cut rules at backward; otherwise [].
Example: {"stages":[{"stage":"forward","reason":"P1 retains support from R1.","nodes":[{"node":"P1","value":"T"}],"rule_ids":[]}]}
The example reason, IDs, and value are placeholders, not answers. No code fence or text outside JSON."""

OUTPUT_MULTI = """Prediction: multi-turn CoT
Compute the current requested stage and provide a short support-based reason.
Return only one JSON stage object with exactly "stage", "reason", "nodes", "rule_ids". Node entries have "node", "value". Report exactly the currently requested IDs. A value is one string: "T", "F", or "U". rule_ids lists the supplied cut rules at backward; otherwise [].
Example: {"stage":"forward","reason":"P1 retains support from R1.","nodes":[{"node":"P1","value":"T"}],"rule_ids":[]}
The example reason, IDs, and value are placeholders, not answers. Continue your previous computation across turns without corrections. No code fence or text outside JSON."""


def system_prompt(method, aggregation, multi=False):
    method_text = (TEMPLATES / METHOD_FILES[method]).read_text().strip()
    return "\n\n".join(
        (
            COMMON_TASK,
            method_text,
            RESOLUTION[aggregation],
            LOCAL_POLICY,
            REASONING,
            OUTPUT_MULTI if multi else OUTPUT_SINGLE,
        )
    )


def messages(payload, requests, style):
    """Only public stage names/scopes enter requests; no sample answer schemas."""
    if style not in PROMPT_SETTINGS:
        raise ValueError("Use structured_cot or multi_turn_conversation")
    multi = style == "multi_turn_conversation"
    current = requests[:1] if multi else requests
    payload = {
        **payload,
        "requested_stages": current,
        "response_schema": response_schema(current, multi),
    }
    system = system_prompt(payload["assigned_procedure"], payload["aggregation"], multi)
    text = json.dumps(payload, ensure_ascii=False)
    chat = [{"role": "system", "content": system}, {"role": "user", "content": text}]
    follow = (
        [
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "instruction": "Continue from your preceding computation. Execute only this stage. Return one complete JSON stage object; no stages wrapper. No gold correction is provided.",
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
    return chat, follow


def response_schema(requests, multi):
    """Syntax-only contract derived from public scope; never receives gold values.

    Leave stage/node/rule IDs unconstrained so target selection remains measured.
    Likewise do not force rule counts or the number of predicted nodes.
    """
    stage = {
        "type": "object",
        "properties": {
            "stage": {"type": "string"},
            "reason": {"type": "string"},
            "nodes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "node": {"type": "string"},
                        "value": {"type": "string", "enum": ["T", "F", "U"]},
                    },
                    "required": ["node", "value"],
                    "additionalProperties": False,
                },
            },
            "rule_ids": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["stage", "reason", "nodes", "rule_ids"],
        "additionalProperties": False,
    }
    if multi:
        return stage
    return {
        "type": "object",
        "properties": {"stages": {"type": "array", "items": stage}},
        "required": ["stages"],
        "additionalProperties": False,
    }
