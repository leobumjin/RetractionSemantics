"""Slow independent specification interpreter. Does not import the production oracle/cuts."""
from copy import deepcopy


def execute(graph, cf, cut_depth):
    order = [n['id'] for n in graph['nodes']]
    rules = {r['id']: r for r in graph['rules']}
    sources = {f['id']: f for f in graph['facts']}
    records = {n: [] for n in order}
    values = dict.fromkeys(order, 'U')
    disabled_rules, disabled_facts = set(), set()
    clock = 0
    metrics = {}

    def counters(phase):
        return metrics.setdefault(phase, {'visited': [], 'rule_checks': 0, 'belief_checks': 0,
                                         'beliefs_added': 0, 'beliefs_retracted': 0})

    def winner(n):
        usable = [e for e in records[n] if e['valid'] and e['eligible']]
        return usable[-1] if usable else None

    def settle(n):
        selected = winner(n)
        values[n] = selected['value'] if selected else 'U'

    def append(n, value, source, phase):
        nonlocal clock
        clock += 1
        records[n].append({'id': f'e{clock}', 'value': value, 'source': source, 'valid': True, 'eligible': True})
        counters(phase)['beliefs_added'] += 1
        settle(n)

    def invalidate(event, phase):
        if event['valid']:
            counters(phase)['beliefs_retracted'] += 1
            event['valid'] = False

    def visit(n, phase, fresh=False, triggers=None):
        stat = counters(phase)
        stat['visited'].append(n)
        stat['belief_checks'] += sum(e['valid'] for e in records[n])
        incoming = sorted((r for r in graph['rules'] if r['head']['node'] == n), key=lambda r: (0, int(r['id'][1:])) if r['id'].startswith('r') and r['id'][1:].isdigit() else (1, r['id']))
        firing=incoming if triggers is None else [r for r in incoming if r['premise']['node'] in triggers]
        stat['rule_checks'] += len(firing) if fresh else 0
        for event in records[n]:
            source = event['source']
            valid = True
            if source in sources:
                valid = source not in disabled_facts
            elif source in rules:
                rule = rules[source]; p = rule['premise']
                valid = source not in disabled_rules and values[p['node']] == p['value']
            if not valid:
                invalidate(event, phase)
        settle(n)
        if fresh:
            for rule in firing:
                p = rule['premise']
                if rule['id'] not in disabled_rules and values[p['node']] == p['value'] and not any(e['valid'] and e['source'] == rule['id'] for e in records[n]):
                    append(n, rule['head']['value'], rule['id'], phase)

    def region(seeds):
        # Independent fixed-point reachability over the rule table, not oracle children.
        scope = set(seeds)
        while True:
            grown = scope | {r['head']['node'] for r in graph['rules'] if r['premise']['node'] in scope}
            if grown == scope:return scope
            scope = grown

    def snapshot():
        return {'values': dict(values), 'histories': deepcopy(records),
                'governors': {n: winner(n)['id'] if winner(n) else None for n in order},
                'disabled_rules': sorted(disabled_rules), 'disabled_facts': sorted(disabled_facts)}

    for fact in graph['facts']:
        append(fact['node'], fact['value'], fact['id'], 'base')
    for n in order:
        visit(n, 'inference', True)
    checkpoints = {'inference': snapshot()}
    # Freeze the selected initial ancestry and independently enumerate half-steps.
    path, cursor = [], cf['node']
    while True:
        e = winner(cursor)
        if e is None or e['source'] not in rules:
            break
        r = rules[e['source']]
        path.append(r)
        cursor = r['premise']['node']
    half_steps = []
    for r in path:
        half_steps.append({'kind': 'edge', 'rules': {r['id']}, 'facts': set(), 'literal': None})
        n = r['premise']['node']; val = values[n]
        half_steps.append({'kind': 'literal', 'rules': {q['id'] for q in graph['rules'] if q['head'] == {'node': n, 'value': val}},
                           'facts': {f['id'] for f in graph['facts'] if f['node'] == n and f['value'] == val},
                           'literal': {'node': n, 'value': val}})
    if cut_depth*2 != int(cut_depth*2) or not 0 < cut_depth*2 <= len(half_steps):
        raise ValueError('Invalid reference cut')
    selected = half_steps[:int(cut_depth*2)]
    target = cf['node']
    if values[target] not in ('T','F') or cf['value'] == values[target]:
        raise ValueError('Invalid reference CF')
    append(target, cf['value'], 'CF', 'target_assignment')
    checkpoints['target_assignment'] = snapshot()
    forward_scope = region({target}) - {target}
    for n in order:
        if n in forward_scope:visit(n, 'forward_retraction')
    checkpoints['forward_retraction'] = snapshot()
    disabled_rules.update(r for part in selected for r in part['rules'])
    disabled_facts.update(f for part in selected for f in part['facts'])
    seeds = {r['head']['node'] for r in graph['rules'] if r['id'] in disabled_rules}
    seeds |= {f['node'] for f in graph['facts'] if f['id'] in disabled_facts}
    backward_scope = region(seeds)
    for n in order:
        if n in backward_scope:visit(n, 'backward_retraction')
    checkpoints['backward_retraction'] = snapshot()
    # Independent fixed-point causal set, evaluated once in dependency order.
    causal={target}
    for n in order:
        if n==target or not any(r['head']['node']==n and r['premise']['node'] in causal for r in graph['rules']):continue
        prior=values[n]
        visit(n,'recomputation',True,causal)
        if values[n]!=prior:causal.add(n)
    checkpoints['recomputation'] = snapshot()
    return checkpoints, selected, metrics
