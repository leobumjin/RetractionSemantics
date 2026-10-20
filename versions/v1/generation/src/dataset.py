"""Graph/base/query separation and phase-local BM/BU labels for SymRev v1."""
import hashlib
import json
import random
from collections import Counter
from oracle import Oracle, opposite, SEMANTICS
from cuts import CUT_DEPTHS, materialize_cut
from workload import measure, base_values, query_ancestors, QUERY_BEFORE, QUERY_AFTER, step_total

TASKS = ('inference', 'forward_retraction', 'backward_retraction', 'recomputation')
STEPS = dict(zip(TASKS, ('1_base_infer','2_forward_retract','3_backward_retract','4_recompute')))
QUERY_SCHEMA = 'symrev_v1_rule_statement_queries_v1'


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def public_graph(graph):
    return {key: graph[key] for key in ('nodes', 'rules')}


def fingerprint(graph):
    return digest(public_graph(graph))


def base_record(record):
    return {'belief_base_id': record['belief_base_id'], 'graph_id': record['graph_id'],
            'initial_beliefs': record['graph']['facts']}


def generate_graph(seed, width, depth, support_mode, difficulty):
    rng = random.Random(seed)
    names = [[f'L{layer}N{lane}' for lane in range(width)] for layer in range(depth)]
    values = {n: rng.choice(('T', 'F')) for row in names for n in row}
    nodes = [{'id': n, 'layer': layer, 'lane': lane}
             for layer, row in enumerate(names) for lane, n in enumerate(row)]
    facts = [{'id': f'b{lane}', 'node': n, 'value': values[n]} for lane, n in enumerate(names[0])]
    rules = []
    pairs = set()

    def rule(parent, pv, node, hv, kind):
        pair=(parent,node)
        if pair in pairs:raise ValueError('Duplicate directed node pair')
        pairs.add(pair)
        rules.append({'id': f'r{len(rules):04d}', 'premise': {'node': parent, 'value': pv},
                      'head': {'node': node, 'value': hv}, 'kind': kind})

    for layer in range(1, depth):
        for lane, node in enumerate(names[layer]):
            parent = names[layer-1][lane]
            used_parents={parent}
            if support_mode == 'multi' or (support_mode == 'mixed' and rng.choice((False,True))):
                # Independent premise; its opposite-valued record is older than the primary.
                other_layer = layer-1
                if difficulty == 'hard' and layer >= 2 and rng.random() < 0.4:
                    other_layer = rng.randrange(layer-1)
                alt = names[other_layer][(lane+rng.randrange(1, width)) % width]
                used_parents.add(alt)
                rule(alt, values[alt], node, rng.choice(('T','F')), 'alternative')
            rule(parent, values[parent], node, values[node], 'primary')
            # Dormant CF support has a distinct source, never a parallel edge.
            candidates=[n for n in names[layer-1] if n not in used_parents]
            if not candidates:raise ValueError('Graph width too small for distinct support sources')
            cf_parent=rng.choice(candidates)
            rule(cf_parent, opposite(values[cf_parent]), node, opposite(values[node]), 'counterfactual_support')
    graph = {'nodes': nodes, 'facts': facts, 'rules': rules}
    target_layer = (depth-1)//2
    target = names[target_layer][rng.randrange(width)]
    cf = {'node': target, 'old_value': values[target], 'value': opposite(values[target])}
    return graph, cf


def make_record(seed, width, depth, support_mode, difficulty, split, cut_depths=CUT_DEPTHS):
    graph, cf = generate_graph(seed, width, depth, support_mode, difficulty)
    graph_id = fingerprint(graph)
    belief_base_id = digest({'graph_id': graph_id, 'initial_beliefs': graph['facts']})
    revisions = {}
    oracle = Oracle(graph)
    for depth_value in cut_depths:
        checkpoints = oracle.revision(cf, depth_value)
        cut = materialize_cut(oracle, checkpoints['inference'], cf['node'], depth_value)
        revisions[f'{depth_value:.1f}'] = {'cut': cut, 'checkpoints': checkpoints,
                                        'computation_workload': measure(graph, checkpoints)}
    return {'schema_version': 2, 'version': 'v1', 'semantics': SEMANTICS, 'rhp_enabled': False,
            'graph_id': graph_id, 'belief_base_id': belief_base_id,
            'seed': seed, 'split': split, 'support_mode': support_mode,
            'difficulty': difficulty, 'width': width, 'depth': depth,
            'graph': graph, 'cf': cf, 'revisions': revisions}


def all_queries(record):
    layers = {n['id']: n['layer'] for n in record['graph']['nodes']}
    # Inference/forward are cut-independent: export once, not four duplicates.
    first_cut = next(iter(record['revisions']))
    for cut_key, revision in record['revisions'].items():
        checkpoints = revision['checkpoints']
        for task in TASKS:
            if task in ('inference', 'forward_retraction') and cut_key != first_cut:
                continue
            before = base_values(record['graph']) if task == 'inference' else checkpoints[QUERY_BEFORE[task]]['values']
            after = checkpoints[QUERY_AFTER[task]]['values']
            cut_depth = revision['cut']['cut_depth'] if task in ('backward_retraction', 'recomputation') else None
            for node, value in after.items():
                changed = before[node] != value
                ancestors = query_ancestors(record['graph'], node)
                workload = {phase: dict(counts) for phase, counts in revision['computation_workload'].items()
                            if phase in ('inference','forward_retraction') or cut_depth is not None}
                workload['step_total'] = step_total(revision['computation_workload'],task,before,after)
                workload['query_ancestor_scope'] = {'node_count': len(ancestors), 'node_ids': ancestors,
                                                    'definition': 'structural ancestors including query; not a proven minimum'}
                yield {'query_schema': QUERY_SCHEMA,
                       'query_id': digest([SEMANTICS, QUERY_SCHEMA, record['graph_id'], record['belief_base_id'], record['cf'], STEPS[task], node, cut_depth]),
                       'graph_id': record['graph_id'], 'belief_base_id': record['belief_base_id'],
                       'split': record['split'], 'query_node_id': node, 'query_step': STEPS[task],
                       'query_type': 'BU' if changed else 'BM',
                       'counterfactual_node_id': record['cf']['node'], 'counterfactual_value': record['cf']['value'],
                       'backward_retraction_type': f'cut={cut_depth:.1f}' if cut_depth is not None else None,
                       'answer': {'value_changed': changed},
                       'metadata': {'cf_node_depth': layers[record['cf']['node']], 'query_node_depth': layers[node],
                                    'graph_depth': record['depth'], 'graph_width': record['width'],
                                    'graph_support_type': f"{record['support_mode']}_support",
                                    'difficulty': record['difficulty'], 'aggregation_rule': 'recency', 'rhp_enabled': False,
                                    'cut_depth': cut_depth, 'depth_indexing': 'zero_based'},
                       'computation_workload': workload}


def audit_record(record):
    from validation import validate_case
    validate_case(record)
    return True


def queries(record):
    from sampling import select
    yield from select(list(all_queries(record)),record)
