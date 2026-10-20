"""Cumulative half-step cuts on one frozen initial governing ancestry."""
from math import isfinite

CUT_DEPTHS = (0.5, 1.0, 1.5, 2.0)


def materialize_cut(oracle, initial, target, depth):
    if isinstance(depth, bool) or not isinstance(depth, (int, float)) or not isfinite(depth) or depth <= 0 or depth*2 != int(depth*2):
        raise ValueError('Cut must be a positive multiple of 0.5')
    chain, node = [], target
    while True:
        event = next((e for e in initial['histories'][node] if e['id'] == initial['governors'][node]), None)
        if event is None or event['source'] not in oracle.rules:
            break
        rule = oracle.rules[event['source']]
        chain.append(rule)
        node = rule['premise']['node']
    steps = int(depth*2)
    if steps > len(chain)*2:
        raise ValueError('Cut extends beyond the selected initial support ancestry')
    components = []
    for index in range(steps):
        edge = chain[index//2]
        if index % 2 == 0:
            part = {'depth': (index+1)/2, 'kind': 'edge', 'edge_id': edge['id'],
                    'cut_rules': [edge['id']], 'cut_facts': [], 'literal': None}
        else:
            node = edge['premise']['node']
            value = initial['values'][node]
            part = {'depth': (index+1)/2, 'kind': 'literal', 'edge_id': None,
                    'literal': {'node': node, 'value': value},
                    'cut_rules': sorted(r['id'] for r in oracle.incoming[node] if r['head']['value'] == value),
                    'cut_facts': sorted(f['id'] for f in oracle.graph['facts'] if f['node'] == node and f['value'] == value)}
        components.append(part)
    return {'cut_depth': float(depth), 'selection_scope': 'initial_governing_path',
            'policy': 'cumulative_signed_literal', 'components': components,
            'cut_rules': sorted({r for p in components for r in p['cut_rules']}),
            'cut_facts': sorted({f for p in components for f in p['cut_facts']})}
