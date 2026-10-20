"""Generate standalone SymRev v1 candidates into runs/v1/<run>/data."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import sys
from collections import defaultdict
from collections import Counter
from contextlib import ExitStack

PIPELINE = Path(__file__).resolve().parent
ROOT = PIPELINE.parents[2]
sys.path.insert(0, str(PIPELINE / 'src'))
from dataset import make_record, queries, audit_record, TASKS, QUERY_SCHEMA, STEPS, public_graph, base_record
from oracle import SEMANTICS
from sampling import inventory
from dataset import all_queries


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def generate(config, design, destination):
    rng = random.Random(config['seed'])
    destination.mkdir(parents=True)
    seen, distribution, labels, task_counts = set(), Counter(), Counter(), Counter()
    labels_by_cut = Counter()
    initial_support_counts=Counter()
    selection_inventory=[]
    reverse_steps = {value: key for key, value in STEPS.items()}
    stats = {'rhp_enabled':False,'graphs': 0, 'belief_bases': 0, 'revision_cases': 0, 'queries': 0}
    instructions = json.loads((PIPELINE.parent / 'metadata/instructions.json').read_text())
    write_json(destination / 'instructions.json', instructions)
    contract=json.loads((PIPELINE.parent / 'metadata/rule_contract.json').read_text())
    if contract['id'] != SEMANTICS or contract['assumptions'] != {'rhp_enabled':False,'forward_rhp':False,'backward_rhp':False}:raise ValueError('Rule contract/engine mismatch')
    write_json(destination / 'rule_contract.json', contract)
    for split, default_count in config['graphs_per_cell'].items():
        with ExitStack() as stack:
            handles = {kind: stack.enter_context((destination / f'{split}.{kind}.jsonl').open('w'))
                       for kind in ('graphs','belief_bases','cases','queries')}
            task_files = {task: stack.enter_context((destination / f'{split}.{task}.queries.jsonl').open('w')) for task in TASKS}
            for support in design['support_modes']:
                for difficulty, limits in design['difficulties'].items():
                    count=config.get('graph_counts',{}).get(f'{split}/{support}/{difficulty}',default_count)
                    accepted = attempts = 0
                    while accepted < count:
                        attempts += 1
                        if attempts > max(100, count*50):
                            raise ValueError('Unable to generate unique graph fingerprints')
                        width, depth = rng.randint(*limits['width']), rng.randint(*limits['depth'])
                        record = make_record(rng.randrange(2**63), width, depth, support, difficulty, split,
                                             cut_depths=design['backward_cut_depths'])
                        if record['graph_id'] in seen:continue
                        audit_record(record)
                        initial=next(iter(record['revisions'].values()))['checkpoints']['inference']
                        initial_support_counts.update(str(sum(e['valid'] for e in initial['histories'][n['id']])) for n in record['graph']['nodes'] if n['layer']>0)
                        seen.add(record['graph_id'])
                        handles['cases'].write(json.dumps(record) + '\n')
                        handles['graphs'].write(json.dumps({'graph_id':record['graph_id'], **public_graph(record['graph'])}) + '\n')
                        handles['belief_bases'].write(json.dumps(base_record(record)) + '\n')
                        selected=list(queries(record))
                        selection_inventory.extend(inventory(record,list(all_queries(record)),selected))
                        for query in selected:
                            task = reverse_steps[query['query_step']]
                            handles['queries'].write(json.dumps(query) + '\n')
                            task_files[task].write(json.dumps(query) + '\n')
                            task_counts[task] += 1
                            labels_by_cut[f"{task}/{query['backward_retraction_type'] or 'none'}/{query['query_type']}"] += 1
                            labels[f"{split}/{support}/{difficulty}/{task}/{query['query_type']}"] += 1
                            stats['queries'] += 1
                        distribution[f'{split}/{support}/{difficulty}'] += 1
                        stats['graphs'] += 1; stats['belief_bases'] += 1
                        stats['revision_cases'] += len(record['revisions'])
                        accepted += 1
    stats.update({'initial_support_counts':dict(sorted(initial_support_counts.items())),'cells':dict(sorted(distribution.items())), 'labels':dict(sorted(labels.items())),
                  'tasks':list(TASKS), 'query_schema':QUERY_SCHEMA,
                  'queries_per_task':dict(sorted(task_counts.items())),
                  'labels_by_step_and_cut':dict(sorted(labels_by_cut.items())),
                  'note':'Inference retains all nodes. Forward/backward: on initial governing route only, cap 2 per BM/BU. Recompute: on/off route, cap 2 per BM/BU. Forward is shared across cuts; backward/recompute are per cut. Missing strata are not oversampled.'})
    write_json(destination / 'query-selection.json', {'policy':'initial_governing_route_cap2_v1','strata':selection_inventory})
    stats['selection']={'strata':len(selection_inventory),'selected':sum(s['selected'] for s in selection_inventory),'shortfall':sum(s['shortfall'] for s in selection_inventory),'empty_strata':sum(s['available']==0 for s in selection_inventory)}
    write_json(destination / 'statistics.json', stats)
    files = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(destination.iterdir()) if p.is_file()}
    write_json(destination / 'manifest.json', {'schema_version':2,'version':'v1','semantics':SEMANTICS,
               'query_schema':QUERY_SCHEMA,'rule_contract':SEMANTICS,'rhp_enabled':False,'status':'candidate','config':config,'design':design,'files':files})
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=['smoke', 'paper', 'evaluation'], default='smoke')
    parser.add_argument('--run', required=True)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if not args.run or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in args.run):
        parser.error('--run must contain only ASCII letters, digits, hyphens or underscores')
    config = json.loads((PIPELINE / f'configs/{args.profile}.json').read_text())
    design = json.loads((PIPELINE / 'configs/design.json').read_text())
    run = ROOT / 'runs/v1' / args.run
    if run.exists():
        parser.error('Run already exists; use a new --run name')
    plan = {'version': 'v1', 'profile': args.profile, 'config': config, 'design': design,
            'destination': str(run / 'data'), 'graphs': sum(config.get('graph_counts',{}).get(f'{split}/{support}/{difficulty}',count) for split,count in config['graphs_per_cell'].items() for support in design['support_modes'] for difficulty in design['difficulties'])}
    print(json.dumps(plan, indent=2), flush=True)
    if args.dry_run:
        return
    run.mkdir(parents=True)
    plan['source_sha256'] = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((ROOT / 'versions/v1').rglob('*'))
        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
    plan['status'] = 'running'
    write_json(run / 'run.json', plan)
    try:
        plan['statistics'] = generate(config, design, run / 'data')
        plan['status'] = 'validated'
    except BaseException:
        plan['status'] = 'failed'
        raise
    finally:
        write_json(run / 'run.json', plan)


if __name__ == '__main__':
    main()
