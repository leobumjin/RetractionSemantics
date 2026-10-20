"""Integrity, independent logic/reference, public BM/BU, cuts, workload and split audit."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'versions/v1/generation/src'))
from dataset import audit_record, all_queries, queries, TASKS, STEPS, QUERY_SCHEMA, canonical, public_graph, base_record
from oracle import SEMANTICS
from sampling import inventory
from validation import validate_query, validate_selection
from prompt import model_input


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def evaluate(data):
    data = Path(data)
    manifest = json.loads((data / 'manifest.json').read_text())
    if manifest.get('semantics') != SEMANTICS or manifest.get('query_schema') != QUERY_SCHEMA or manifest.get('schema_version') != 2:
        raise ValueError('Unsupported schema/semantics; preserve old runs with their old evaluator')
    if manifest.get('version') != 'v1' or manifest.get('rhp_enabled') is not False:raise ValueError('Dataset version mismatch')
    design = json.loads((ROOT / 'versions/v1/generation/configs/design.json').read_text())
    if manifest['design'] != design:raise ValueError('Candidate design differs from version configuration')
    expected = manifest['files']
    actual = {p.name for p in data.iterdir() if p.is_file() and p.name != 'manifest.json'}
    if actual != set(expected):raise ValueError('Data file inventory mismatch')
    for name, checksum in expected.items():
        if Path(name).name != name or hashlib.sha256((data / name).read_bytes()).hexdigest() != checksum:
            raise ValueError(f'Unsafe path or checksum mismatch: {name}')
    contract=json.loads((data/'rule_contract.json').read_text())
    if contract != json.loads((ROOT/'versions/v1/metadata/rule_contract.json').read_text()) or contract['id']!=SEMANTICS or manifest.get('rule_contract')!=SEMANTICS:
        raise ValueError('Rule contract mismatch')
    instructions = json.loads((data / 'instructions.json').read_text())
    if instructions != json.loads((ROOT / 'versions/v1/metadata/instructions.json').read_text()):
        raise ValueError('Common instructions disagree with versioned semantics')
    seen, query_ids, base_ids = set(), set(), set()
    cells, labels, task_counts = Counter(), Counter(), Counter()
    labels_by_cut = Counter()
    initial_support_counts=Counter()
    graph_count = query_count = revision_count = 0
    expected_inventory=[]
    reverse_steps = {step: task for task, step in STEPS.items()}
    for split, default_count in manifest['config']['graphs_per_cell'].items():
        cases = read_rows(data / f'{split}.cases.jsonl')
        expected_queries, expected_graphs, expected_bases = [], [], []
        case_map = {}
        for record in cases:
            if record.get('version') != 'v1':raise ValueError('Case version mismatch')
            if record['split'] != split or record['graph_id'] in seen:
                raise ValueError('Structural graph leakage or duplicate graph')
            if record['belief_base_id'] in base_ids:raise ValueError('Duplicate base assignment')
            seen.add(record['graph_id']);base_ids.add(record['belief_base_id'])
            case_map[record['graph_id']] = record
            limits = manifest['design']['difficulties'][record['difficulty']]
            if not limits['width'][0] <= record['width'] <= limits['width'][1] or not limits['depth'][0] <= record['depth'] <= limits['depth'][1]:
                raise ValueError('Difficulty bounds violated')
            if set(record['revisions']) != {f'{d:.1f}' for d in manifest['design']['backward_cut_depths']}:
                raise ValueError('Missing/extra cut variants')
            audit_record(record)
            initial=next(iter(record['revisions'].values()))['checkpoints']['inference']
            initial_support_counts.update(str(sum(e['valid'] for e in initial['histories'][n['id']])) for n in record['graph']['nodes'] if n['layer']>0)
            selected=list(queries(record))
            expected_inventory.extend(inventory(record,list(all_queries(record)),selected))
            expected_queries.extend(selected)
            expected_graphs.append({'graph_id':record['graph_id'], **public_graph(record['graph'])})
            expected_bases.append(base_record(record))
            cells[f"{split}/{record['support_mode']}/{record['difficulty']}"] += 1
            graph_count += 1;revision_count += len(record['revisions'])
        actual_graphs = read_rows(data / f'{split}.graphs.jsonl')
        actual_bases = read_rows(data / f'{split}.belief_bases.jsonl')
        if actual_graphs != expected_graphs or actual_bases != expected_bases:
            raise ValueError('Public graph/base references disagree with validated cases')
        actual_queries = read_rows(data / f'{split}.queries.jsonl')
        if canonical(actual_queries) != canonical(expected_queries):
            raise ValueError('Public queries differ from validated checkpoints/workloads/metadata')
        for query in actual_queries:
            if query['query_id'] in query_ids:raise ValueError('Duplicate query ID')
            query_ids.add(query['query_id'])
            record = case_map[query['graph_id']]
            validate_query(query,record)
            graph = {'graph_id':record['graph_id'], **public_graph(record['graph'])}
            prompt = model_input(query,graph,base_record(record),instructions)
            if set(prompt['query']) & {'query_type','answer','metadata','computation_workload'}:
                raise ValueError('Answer/analysis leakage into model input')
            task = reverse_steps[query['query_step']]
            labels_by_cut[f"{task}/{query['backward_retraction_type'] or 'none'}/{query['query_type']}"] += 1
            labels[f"{split}/{record['support_mode']}/{record['difficulty']}/{task}/{query['query_type']}"] += 1
        for record in cases:
            validate_selection(record,[q for q in actual_queries if q['graph_id']==record['graph_id']])
        for task, step in STEPS.items():
            task_queries = read_rows(data / f'{split}.{task}.queries.jsonl')
            if canonical(task_queries) != canonical([q for q in actual_queries if q['query_step'] == step]):
                raise ValueError('Task-specific subset mismatch')
            task_counts[task] += len(task_queries)
        query_count += len(actual_queries)
        for support in manifest['design']['support_modes']:
            for difficulty in manifest['design']['difficulties']:
                count=manifest['config'].get('graph_counts',{}).get(f'{split}/{support}/{difficulty}',default_count)
                if cells[f'{split}/{support}/{difficulty}'] != count:
                    raise ValueError('Graph strata unbalanced')
    if json.loads((data/'query-selection.json').read_text()) != {'policy':'initial_governing_route_cap2_v1','strata':expected_inventory}:raise ValueError('Query selection inventory mismatch')
    statistics = json.loads((data / 'statistics.json').read_text())
    expected_selection={'strata':len(expected_inventory),'selected':sum(s['selected'] for s in expected_inventory),'shortfall':sum(s['shortfall'] for s in expected_inventory),'empty_strata':sum(s['available']==0 for s in expected_inventory)}
    if statistics['selection']!=expected_selection:raise ValueError('Selection shortage statistics mismatch')
    for name, value in {'initial_support_counts':dict(initial_support_counts),'rhp_enabled':False,'graphs':graph_count,'belief_bases':len(base_ids),'revision_cases':revision_count,
                        'queries':query_count,'cells':dict(cells),'labels':dict(labels),
                        'queries_per_task':dict(task_counts),'labels_by_step_and_cut':dict(labels_by_cut),'query_schema':QUERY_SCHEMA}.items():
        if statistics[name] != value:raise ValueError(f'Statistics mismatch: {name}')
    return {'valid':True,'version':'v1','rhp_enabled':False,'semantics':SEMANTICS,'query_schema':QUERY_SCHEMA,
            'initial_support_counts':dict(initial_support_counts),'graphs':graph_count,'belief_bases':len(base_ids),'revision_cases':revision_count,
            'queries':query_count,'queries_per_task':dict(task_counts),'cells':dict(cells),
            'checks':['checksums','production_replay','independent_reference_values_histories',
                      'half_step_cut_specification','recency_and_live_support','latest_valid_restore','independent_stratified_selection',
                      'additive_external_cf_history_and_protection','versioned_rule_contract','cf_triggered_recomputation','no_births_in_pure_retraction','no_rhp_forward_or_backward','dag_no_intermediate_computation','independent_workload_counts',
                      'graph_base_references','phase_local_value_change_BM_BU','no_prompt_answer_leakage',
                      'graph_disjoint_splits','task_specific_subsets','statistics']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,required=True)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.output and args.output.exists():parser.error('Output exists; choose a new report path')
    report=evaluate(args.data)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
