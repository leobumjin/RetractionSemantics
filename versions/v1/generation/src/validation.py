"""Independent logical, workload and public-label checks, in addition to replay."""
from collections import Counter
from reference import execute


def validate_no_rhp(before, after):
    """RHP-off preserves the entire record inventory; only validity may be lost."""
    if before['histories'].keys() != after['histories'].keys():
        raise ValueError('RHP disabled: retraction changed the node inventory')
    for node, records in before['histories'].items():
        current=after['histories'][node]
        fields=('id','source','value','phase','premise')
        if [{k:e[k] for k in fields} for e in records] != [{k:e[k] for k in fields} for e in current]:
            raise ValueError('RHP disabled: retraction created or replaced support records')
        if any(not old['valid'] and new['valid'] for old,new in zip(records,current)):
            raise ValueError('RHP disabled: retraction revived an invalid record')
    if any(event['operation']=='add' for event in after['trace'][len(before['trace']):]):
        raise ValueError('RHP disabled: retraction activated a new rule')
    return True


def validate_case(case):
    from dataset import fingerprint, digest, canonical
    from oracle import Oracle, SEMANTICS
    from cuts import materialize_cut
    from workload import measure
    graph = case['graph']
    pairs=[(r['premise']['node'],r['head']['node']) for r in graph['rules']]
    if len(pairs)!=len(set(pairs)):
        raise ValueError('Duplicate directed node pair: parallel edges forbidden')
    if case['semantics'] != SEMANTICS or case['schema_version'] != 2 or case.get('rhp_enabled') is not False:
        raise ValueError('Unsupported case semantics/schema')
    if case['graph_id'] != fingerprint(graph) or case['belief_base_id'] != digest({'graph_id': case['graph_id'], 'initial_beliefs': graph['facts']}):
        raise ValueError('Graph or belief-base identity mismatch')
    if case['support_mode'] not in ('single','multi','mixed') or not case['revisions']:
        raise ValueError('Missing support mode/revisions')
    oracle = Oracle(graph)
    width, depth = case['width'], case['depth']
    if type(width) is not int or type(depth) is not int or width < 1 or depth < 3:
        raise ValueError('Invalid dimensions')
    if Counter(n['layer'] for n in graph['nodes']) != Counter({i: width for i in range(depth)}):
        raise ValueError('Layer widths differ from declared dimensions')
    fact_ids = [f['id'] for f in graph['facts']]
    if len(set(fact_ids)) != len(fact_ids) or set(fact_ids) & set(oracle.rules):
        raise ValueError('Fact/rule source IDs must be unique and disjoint')
    base_nodes = {n['id'] for n in graph['nodes'] if n['layer'] == 0}
    if {f['node'] for f in graph['facts']} != base_nodes or len(graph['facts']) != len(base_nodes):
        raise ValueError('Generated versioned cases require exactly one fact per base node')
    for key, revision in case['revisions'].items():
        cut_depth = float(key)
        if key != f'{cut_depth:.1f}':
            raise ValueError('Non-canonical cut key')
        state = revision['checkpoints']
        if set(state) != {'inference','target_assignment','forward_retraction','backward_retraction','recomputation'}:
            raise ValueError('DAG configuration forbids intermediate computation checkpoints')
        replay = oracle.revision(case['cf'], cut_depth)
        if canonical(state) != canonical(replay):
            raise ValueError('Production replay disagrees with stored checkpoints')
        reference, cut_parts, counters = execute(graph, case['cf'], cut_depth)
        expected_cut = materialize_cut(oracle, state['inference'], case['cf']['node'], cut_depth)
        if revision['cut'] != expected_cut:
            raise ValueError('Stored cut plan mismatch')
        if revision['cut']['cut_rules'] != sorted({r for p in cut_parts for r in p['rules']}) or revision['cut']['cut_facts'] != sorted({f for p in cut_parts for f in p['facts']}):
            raise ValueError('Cut differs from independent half-step specification')
        if [p['kind'] for p in revision['cut']['components']] != [p['kind'] for p in cut_parts]:
            raise ValueError('Cut operation sequence is not edge/literal alternating')
        for phase, expected in reference.items():
            actual = state[phase]
            for field in ('values','governors'):
                if actual[field] != expected[field]:
                    raise ValueError(f'Independent reference {field} mismatch at {phase}')
            for field in ('disabled_rules','disabled_facts'):
                if sorted(actual[field]) != expected[field]:
                    raise ValueError('Disabled source mismatch')
            for node, events in actual['histories'].items():
                projected = [{k: e[k] for k in ('id','value','source','valid','eligible')} for e in events]
                if projected != expected['histories'][node]:
                    raise ValueError('Independent support-history mismatch')
                if any(e['valid'] and not e['eligible'] for e in events):
                    raise ValueError('Latest-valid policy cannot exclude surviving support')
                active = [e for e in events if e['valid']]
                winner = active[-1] if active else None
                if actual['values'][node] != (winner['value'] if winner else 'U') or actual['governors'][node] != (winner['id'] if winner else None):
                    raise ValueError('Recency/governor inconsistency')
                if phase != 'target_assignment':
                    for e in events:
                        if not e['valid']:continue
                        if e['source'] in oracle.rules:
                            r = oracle.rules[e['source']]; p = r['premise']
                            if r['id'] in actual['disabled_rules'] or actual['values'][p['node']] != p['value']:
                                raise ValueError('Live belief has invalid support')
                        elif e['source'] in actual['disabled_facts']:
                            raise ValueError('Cut base fact remains live')
        expected_count = 1 if case['support_mode'] == 'single' else 2
        for n in graph['nodes']:
            if n['layer']:
                active = [e for e in state['inference']['histories'][n['id']] if e['valid']]
                count=expected_count
                if case['support_mode']=='mixed':
                    count=sum(r['head']['node']==n['id'] and r.get('kind') in ('primary','alternative') for r in graph['rules'])
                    if count not in (1,2):raise ValueError('Mixed initial support must be 1 or 2 per derived node')
                if len(active) != count:
                    raise ValueError('Initial support multiplicity mismatch')
        for phase, prior in [('forward_retraction','target_assignment'),
                             ('backward_retraction','forward_retraction')]:
            validate_no_rhp(state[prior],state[phase])
            if sum(len(h) for h in state[phase]['histories'].values()) != sum(len(h) for h in state[prior]['histories'].values()):
                raise ValueError('Pure retraction created new belief records')
        # C-1 preserves the complete history prefix and appends exactly one CF record.
        target = case['cf']['node']
        original = state['inference']['histories'][target]
        assigned = state['target_assignment']['histories'][target]
        if assigned[:-1] != original or len(assigned) != len(original) + 1:
            raise ValueError('CF assignment discarded or rewrote existing support')
        cf_event = assigned[-1]
        if cf_event['source'] != 'CF' or cf_event['premise'] is not None:
            raise ValueError('CF must be an external assignment without rule justification')
        for phase in ('target_assignment','forward_retraction','backward_retraction','recomputation'):
            current = state[phase]
            if current['values'][target] != case['cf']['value'] or current['governors'][target] != cf_event['id']:
                raise ValueError('CF protection violated')
        assigned_ids = {e['id'] for events in state['target_assignment']['histories'].values() for e in events}
        initial_ids = {e['id'] for events in state['inference']['histories'].values() for e in events}
        if assigned_ids - initial_ids != {cf_event['id']}:
            raise ValueError('CF assignment created unrelated records')
        before_cf=state['backward_retraction'];final=state['recomputation'];causal={case['cf']['node']}
        for node in oracle.order:
            if node==case['cf']['node']:continue
            affected=any(r['premise']['node'] in causal for r in oracle.incoming[node])
            if not affected:
                if final['histories'][node]!=before_cf['histories'][node] or final['values'][node]!=before_cf['values'][node]:
                    raise ValueError('Recomputation changed a node without a CF-triggered cause')
                continue
            old_ids={e['id'] for e in before_cf['histories'][node]}
            for event in final['histories'][node]:
                if event['id'] not in old_ids and oracle.rules[event['source']]['premise']['node'] not in causal:
                    raise ValueError('Non-CF-triggered rule fired in recomputation')
            if final['values'][node]!=before_cf['values'][node]:causal.add(node)
        measured = measure(graph, state)
        if revision['computation_workload'] != measured:
            raise ValueError('Workload differs from execution trace')
        for phase, counts in measured.items():
            c = counters[phase]
            expected = {'nodes_evaluated':len(set(c['visited'])), 'node_evaluations':len(c['visited']),
                        'evaluated_node_ids':sorted(set(c['visited'])),
                        'rule_checks':c['rule_checks'], 'belief_checks':c['belief_checks'],
                        'beliefs_retracted':c['beliefs_retracted'], 'beliefs_added':c['beliefs_added']}
            for k, v in expected.items():
                if counts[k] != v:
                    raise ValueError(f'Independent workload mismatch: {phase}/{k}')
    return True


def validate_query(query, case):
    """Verify labels against actual values, not against record invalidation flags."""
    steps={'1_base_infer':'inference','2_forward_retract':'forward_retraction',
           '3_backward_retract':'backward_retraction','4_recompute':'recomputation'}
    phase=steps[query['query_step']]
    depth=query['metadata']['cut_depth']
    key=f'{depth:.1f}' if depth is not None else next(iter(case['revisions']))
    checkpoints=case['revisions'][key]['checkpoints']
    node=query['query_node_id']
    if phase=='inference':
        before='U'
        for fact in case['graph']['facts']:
            if fact['node']==node:before=fact['value']
    else:
        previous={'forward_retraction':'target_assignment','backward_retraction':'forward_retraction',
                  'recomputation':'backward_retraction'}[phase]
        before=checkpoints[previous]['values'][node]
    after_phase={'forward_retraction':'forward_retraction','backward_retraction':'backward_retraction'}.get(phase,phase)
    changed=before!=checkpoints[after_phase]['values'][node]
    if type(query['answer']['value_changed']) is not bool or query['answer']['value_changed']!=changed:
        raise ValueError('Value-change answer mismatch')
    if query['query_type']!=('BU' if changed else 'BM'):
        raise ValueError('BM/BU label disagrees with value change')
    return True


def validate_selection(case, actual_queries):
    """Reconstruct route membership independently of the production sampler."""
    from dataset import all_queries
    import hashlib
    initial=next(iter(case['revisions'].values()))['checkpoints']['inference']
    rules={r['id']:r for r in case['graph']['rules']}
    parent={}
    for node,events in initial['histories'].items():
        active=[e for e in events if e['valid']]
        if active and active[-1]['source'] in rules:parent[node]=rules[active[-1]['source']]['premise']['node']
    target=case['cf']['node'];up=set();down=set()
    for node in parent:
        cursor=node
        while cursor in parent:
            cursor=parent[cursor]
            if cursor==target:down.add(node);break
    cursor=target
    while cursor in parent:cursor=parent[cursor];up.add(cursor)
    routes={'2_forward_retract':down,'3_backward_retract':up,'4_recompute':up|{target}|down}
    groups={};expected_ids=set()
    for q in all_queries(case):
        if q['query_step']=='1_base_infer':expected_ids.add(q['query_id']);continue
        position='on_path' if q['query_node_id'] in routes[q['query_step']] else 'off_path'
        if q['query_step']!='4_recompute' and position=='off_path':continue
        key=(q['query_step'],q['backward_retraction_type'],position,q['query_type'])
        groups.setdefault(key,[]).append(q)
    for bucket in groups.values():
        ranked=sorted(bucket,key=lambda q:hashlib.sha256(('initial_governing_route_cap2_v1'+q['query_id']).encode()).hexdigest())
        expected_ids.update(q['query_id'] for q in ranked[:2])
    if len(actual_queries)!=len({q['query_id'] for q in actual_queries}) or {q['query_id'] for q in actual_queries}!=expected_ids:
        raise ValueError('Sampled query strata/coverage/ranking mismatch')
    for q in actual_queries:
        if q['query_step']=='1_base_infer':continue
        expected='on_path' if q['query_node_id'] in routes[q['query_step']] else 'off_path'
        if q['metadata'].get('path_position')!=expected:raise ValueError('Incorrect path membership')
