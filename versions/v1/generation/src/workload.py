"""Auditable execution counts; these are not claims about minimum reasoning cost."""
PHASES = ('inference','forward_retraction','backward_retraction','recomputation')
BEFORE = {'forward_retraction':'target_assignment',
          'backward_retraction':'forward_retraction','recomputation':'backward_retraction'}
QUERY_BEFORE = BEFORE
QUERY_AFTER = {phase:phase for phase in PHASES}


def base_values(graph):
    values = {n['id']: 'U' for n in graph['nodes']}
    for fact in graph['facts']:
        values[fact['node']] = fact['value']
    return values


def measure(graph, checkpoints):
    result = {}
    for phase in PHASES:
        after = checkpoints[phase]
        before = base_values(graph) if phase == 'inference' else checkpoints[BEFORE[phase]]['values']
        events = [e for e in after['trace'] if e['phase'] == phase]
        visits = [e for e in events if e['operation'] == 'inspect']
        inspected = sorted({e['node'] for e in visits})
        changed = sorted(n for n, value in after['values'].items() if value != before[n])
        result[phase] = {'nodes_evaluated': len(inspected), 'node_evaluations': len(visits),
                         'evaluated_node_ids': inspected, 'rule_checks': sum(e['rule_checks'] for e in visits),
                         'belief_checks': sum(e['support_checks'] for e in visits),
                         'nodes_value_changed': len(changed),
                         'beliefs_retracted': sum(e['operation'] == 'invalidate' for e in events),
                         'beliefs_added': sum(e['operation'] == 'add' for e in events)}
    return result


def query_ancestors(graph, query_node):
    incoming = {n['id']: set() for n in graph['nodes']}
    for rule in graph['rules']:
        incoming[rule['head']['node']].add(rule['premise']['node'])
    seen, pending = set(), [query_node]
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node); pending.extend(incoming[node])
    return sorted(seen)


def step_total(counts, task, before, after):
    phases = {'inference':['inference'], 'forward_retraction':['forward_retraction'],
              'backward_retraction':['backward_retraction'],
              'recomputation':['recomputation']}[task]
    nodes = sorted({node for phase in phases for node in counts[phase]['evaluated_node_ids']})
    return {'operation_phases':phases, 'nodes_evaluated':len(nodes), 'evaluated_node_ids':nodes,
            'node_evaluations':sum(counts[p]['node_evaluations'] for p in phases),
            'rule_checks':sum(counts[p]['rule_checks'] for p in phases),
            'belief_checks':sum(counts[p]['belief_checks'] for p in phases),
            'beliefs_added':sum(counts[p]['beliefs_added'] for p in phases),
            'beliefs_retracted':sum(counts[p]['beliefs_retracted'] for p in phases),
            'nodes_value_changed':sum(before[n] != after[n] for n in after)}
