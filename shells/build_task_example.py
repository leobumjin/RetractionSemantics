"""Build a partial-base web example; independently check every oracle checkpoint."""
from collections import Counter
from copy import deepcopy
import hashlib
from itertools import combinations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / 'versions/v1/generation/src'
sys.path.insert(0, str(PIPELINE))
from oracle import Oracle, opposite, SEMANTICS
from reference import execute
from cuts import materialize_cut, CUT_DEPTHS
from workload import measure


def build():
    gallery = ROOT / 'docs/assets/v1-graphs'
    index = json.loads((gallery / 'index.json').read_text())
    entry = next(row for row in index['graphs'] if row['support_mode'] == 'mixed')
    source_path = gallery / entry['file']
    assert hashlib.sha256(source_path.read_bytes()).hexdigest() == entry['sha256']
    source = json.loads(source_path.read_text())
    candidates = []
    for count in (2,):
        for active in combinations(source['graph']['facts'], count):
            graph = deepcopy(source['graph'])
            graph['facts'] = list(active)
            oracle = Oracle(graph)
            initial = oracle.initial()
            counts = Counter(initial['values'].values())
            target = source['cf']['node']
            if not all(counts[v] for v in ('U','T','F')) or initial['values'][target] == 'U':
                continue
            cf = {'node': target, 'old_value': initial['values'][target], 'value': opposite(initial['values'][target])}
            try:
                cuts = {depth: materialize_cut(oracle, initial, target, depth) for depth in CUT_DEPTHS}
            except ValueError:
                continue
            live = [[e for e in records if e['valid'] and e['eligible']] for records in initial['histories'].values()]
            flips = sum(len(records) >= 2 and records[-1]['value'] != records[-2]['value'] for records in live)
            multi = sum(len(records) >= 2 for records in live)
            if not multi:
                continue
            # Prefer all three labels, multi-support and a visible forward effect.
            trial = oracle.revision(cf, 1.0)
            forward_changes = sum(trial['target_assignment']['values'][n] != trial['forward_retraction']['values'][n] for n in initial['values'])
            score = (min(counts.values()), bool(flips), bool(forward_changes), multi, counts['U'])
            candidates.append((score, graph, cf, cuts))
    if not candidates:
        raise ValueError('No partial-base example with U/T/F and a complete cut ancestry')
    _, graph, cf, cuts = max(candidates, key=lambda row: row[0])
    oracle = Oracle(graph)
    revisions = {}
    for depth, cut in cuts.items():
        checkpoints = oracle.revision(cf, depth)
        expected, parts, metrics = execute(graph, cf, depth)
        for phase, actual in checkpoints.items():
            for field in ('values','governors'):
                assert actual[field] == expected[phase][field], (depth, phase, field)
            for field in ('disabled_rules','disabled_facts'):
                assert sorted(actual[field]) == expected[phase][field]
            for n, records in actual['histories'].items():
                assert [{k:e[k] for k in ('id','value','source','valid','eligible')} for e in records] == expected[phase]['histories'][n]
        assert cut['cut_rules'] == sorted({rule for part in parts for rule in part['rules']})
        assert cut['cut_facts'] == sorted({fact for part in parts for fact in part['facts']})
        workload = measure(graph, checkpoints)
        for phase, measured in workload.items():
            reference = metrics[phase]
            assert measured['node_evaluations'] == len(reference['visited'])
            for actual_key, expected_key in [('beliefs_added','beliefs_added'),('beliefs_retracted','beliefs_retracted'),('rule_checks','rule_checks'),('belief_checks','belief_checks')]:
                assert measured[actual_key] == reference[expected_key]
        revisions[f'{depth:.1f}'] = {'cut':cut,'states':{phase:{k:state[k] for k in ('values','governors','histories','disabled_rules','disabled_facts')} for phase,state in checkpoints.items()},'workload':workload}
    payload = {'kind':'partial_base_illustration','semantics':SEMANTICS,'width':source['width'],'depth':source['depth'],
               'support_mode':'mixed','graph':graph,'cf':cf,'revisions':revisions,
               'source_graph_id':source['graph_id'],'source_gallery_file':entry['file'],
               'source_gallery_sha256':entry['sha256'],
               'source_hashes':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),PIPELINE/'oracle.py',PIPELINE/'reference.py',PIPELINE/'cuts.py',PIPELINE/'workload.py']},
               'base_count':len(source['graph']['facts']),'assigned_base_count':len(graph['facts']),
               'checks':['independent_values_histories','governors','cut_components','independent_workload'],
               'note':'Original v1 graph structure with only a subset of base facts assigned; not a generated evaluation candidate.'}
    # T2: recency belongs to the downstream conclusion C, not the source B.
    examples = {}
    for recency in (False, True):
        rules = [
            {'id':'r1','premise':{'node':'A','value':'T'},'head':{'node':'B','value':'T'}},
            {'id':'r3','premise':{'node':'B','value':'T'},'head':{'node':'C','value':'T'}},
            {'id':'r4','premise':{'node':'C','value':'F'},'head':{'node':'D','value':'T'}}]
        if recency:
            rules.insert(1, {'id':'r2','premise':{'node':'E','value':'T'},'head':{'node':'C','value':'F'}})
        t2_graph = {'nodes':[{'id':n,'layer':layer,'lane':lane} for n,layer,lane in
            [('A',0,0),('E',0,1),('B',1,0),('C',2,0),('D',3,0)]],
            'facts':[{'id':'fA','node':'A','value':'T'}]+([{'id':'fE','node':'E','value':'T'}] if recency else []), 'rules':rules}
        engine = Oracle(t2_graph)
        initial = engine.initial()
        retracted = deepcopy(initial)
        for event in retracted['histories']['B']:
            engine.invalidate(retracted, 'B', event, 'conclusion_retraction', 'signed_belief_cancelled')
        engine.resolve(retracted, 'B')
        engine.maintain(retracted, 'conclusion_retraction', scope={'C','D'})
        recomputed = deepcopy(retracted)
        engine.recompute_cf(recomputed, 'C')
        assert initial['values']['C'] == 'T'
        assert retracted['values']['B'] == 'U'
        assert retracted['values']['C'] == ('F' if recency else 'U')
        assert retracted['values']['D'] == 'U'
        assert recomputed['values']['D'] == ('T' if recency else 'U')
        fields = ('values','governors','histories','disabled_rules','disabled_facts')
        examples['recency' if recency else 'none'] = {'graph':t2_graph,'node':'B','value':'T',
            'before':{k:initial[k] for k in fields},'after':{k:retracted[k] for k in fields},
            'recomputed':{k:recomputed[k] for k in fields}}
    payload['conclusion_retraction'] = examples
    # Exploration keeps the full layered graph, independent of the small chat examples.
    # A separate full-size illustration makes support loss visible across layers.
    graph = {'nodes':deepcopy(graph['nodes']),'facts':deepcopy(graph['facts']),'rules':[]}
    initial_labels = {f['node']:f['value'] for f in graph['facts']}
    def connect(parent, head, premise, value):
        graph['rules'].append({'id':f"r{len(graph['rules']):04d}",
            'premise':{'node':parent,'value':premise},'head':{'node':head,'value':value}})
    source_base, surviving_base = [f['node'] for f in graph['facts']]
    extra_bases = [n['id'] for n in graph['nodes'] if n['layer']==0 and n['id'] not in (source_base,surviving_base)][:2]
    for node_id,value in zip(extra_bases,('T','F')):
        graph['facts'].append({'id':f'illustration_{node_id}','node':node_id,'value':value})
        initial_labels[node_id]=value
    source_value, surviving_value = initial_labels[source_base],initial_labels[surviving_base]
    # An older F survives at the first conclusion after its newer T is lost.
    connect(surviving_base,'L1N0',surviving_value,'F')
    connect(extra_bases[0],'L1N1','T','F')
    connect(extra_bases[1],'L1N2','F','T')
    for lane in range(5):
        parent = source_base if lane<4 else surviving_base
        value = 'T' if lane%2==0 else 'F'
        connect(parent,f'L1N{lane}',initial_labels[parent],value)
        initial_labels[f'L1N{lane}'] = value
    for layer in range(2,6):
        for lane in range(5):
            parent, head = f'L{layer-1}N{lane}',f'L{layer}N{lane}'
            value = 'T' if (layer+lane)%2==0 else 'F'
            if lane==4:
                alternate=f'L{layer-1}N3'
                connect(alternate,head,initial_labels[alternate],opposite(value))
            connect(parent,head,initial_labels[parent],value)
            initial_labels[head]=value
    # This dormant alternative is activated only by the restored F in propagation mode.
    connect('L1N0','L2N0','F','F')
    explorer = Oracle(graph)
    initial = explorer.initial()
    choices = []
    for candidate in graph['nodes']:
        target = candidate['id']
        if initial['values'][target] == 'U' or candidate['layer'] > 1:
            continue
        result = deepcopy(initial)
        for event in result['histories'][target]:
            if event['valid'] and event['value'] == initial['values'][target]:
                explorer.invalidate(result,target,event,'conclusion_retraction','signed_belief_cancelled')
        explorer.resolve(result,target)
        downstream = explorer.reachable([target]) - {target}
        explorer.maintain(result,'conclusion_retraction',scope=downstream)
        restored = [n for n in explorer.order if n in downstream | {target} and result['values'][n] != initial['values'][n] and result['values'][n] != 'U']
        maintained = deepcopy(result)
        rule_ids = set(explorer.rules)
        old_events = {e['id'] for records in maintained['histories'].values() for e in records}
        for seed in restored:
            explorer.recompute_cf(result,seed)
        activated = {e['source'] for records in result['histories'].values() for e in records if e['id'] not in old_events and e['source'] in rule_ids}
        triggers = {explorer.rules[r]['premise']['node'] for r in activated} & set(restored)
        affected = {n for n in downstream if result['values'][n] != maintained['values'][n]}
        effects = {'trigger_nodes':sorted(triggers),'activated_rules':sorted(activated),'affected_nodes':sorted(affected)}
        labels = Counter(result['values'][n] for n in downstream)
        changed = sum(result['values'][n] != initial['values'][n] for n in downstream)
        maintenance_changes = sum(maintained['values'][n] != initial['values'][n] for n in downstream)
        score = (bool(triggers and affected),maintenance_changes,len(downstream),len(labels))
        choices.append((score,target,result,effects,maintained))
    _,target,result,effects,maintained = max(choices,key=lambda item:item[0])
    fields = ('values','governors','histories','disabled_rules','disabled_facts')
    payload['conclusion_explore'] = {'graph':graph,'node':target,'value':initial['values'][target],
        'effects':{'trigger_nodes':[],'activated_rules':[],'affected_nodes':[]},
        'before':{k:initial[k] for k in fields},'after':{k:maintained[k] for k in fields}}
    propagation_graph = deepcopy(graph)
    seed = effects['trigger_nodes'][0]
    seed_layer = next(n['layer'] for n in graph['nodes'] if n['id'] == seed)
    new_id = 'RecencyResult'
    propagation_graph['nodes'].append({'id':new_id,'layer':seed_layer+1,'lane':5})
    propagation_graph['nodes'].sort(key=lambda n:(n['layer'],n['lane']))
    rule = {'id':'r9999','premise':{'node':seed,'value':maintained['values'][seed]},'head':{'node':new_id,'value':'T'}}
    propagation_graph['rules'].append(rule)
    before_added = deepcopy(initial)
    for state in (before_added,result):
        state['values'][new_id]='U';state['histories'][new_id]=[];state['governors'][new_id]=None
    # The new activation fans out into later layers, then propagates normally.
    cascade_rules = []
    parents = [(new_id,'T')]
    for layer, lanes in [(3,(0,2)),(4,(0,2,4)),(5,(0,2,4))]:
        next_parents = []
        for index,lane in enumerate(lanes):
            head = next(n['id'] for n in graph['nodes'] if n['layer']==layer and n['lane']==lane)
            parent,parent_value = parents[index % len(parents)]
            value = opposite(result['values'][head]) if result['values'][head] != 'U' else 'T'
            downstream_rule = {'id':f'r{10000+len(cascade_rules)}',
                'premise':{'node':parent,'value':parent_value},'head':{'node':head,'value':value}}
            cascade_rules.append(downstream_rule)
            next_parents.append((head,value))
        parents = next_parents
    propagation_graph['rules'].extend(cascade_rules)
    extended = Oracle(propagation_graph)
    extended.add(result,new_id,'T','r9999','recency_propagation_last',rule['premise'])
    assert result['trace'][-1]['operation']=='add' and result['histories'][new_id][-1]['source']=='r9999'
    cascade_start = result['clock']
    extended.recompute_cf(result,new_id)
    cascade_activated = {e['source'] for records in result['histories'].values() for e in records
        if int(e['id'][1:]) > cascade_start and e['source'] in extended.rules}
    effects['activated_rules'] = sorted(set(effects['activated_rules']) | cascade_activated | {'r9999'})
    effects['affected_nodes'] = sorted(n for n in result['values']
        if result['values'][n] != maintained['values'].get(n,'U'))
    assert all(any(n['layer']==layer and n['id'] in effects['affected_nodes'] for n in propagation_graph['nodes']) for layer in (3,4,5))
    payload['conclusion_propagation'] = {'graph':propagation_graph,'node':target,'value':initial['values'][target],
        'effects':effects,'added_node':new_id,'added_rule':rule,
        'before':{k:before_added[k] for k in fields},'after':{k:result[k] for k in fields}}

    premise_engine = Oracle(graph)
    premise_initial = premise_engine.initial()
    premise_target = 'L4N4'
    premise_examples = {}
    for depth in CUT_DEPTHS:
        selected_cut = materialize_cut(premise_engine,premise_initial,premise_target,depth)
        state = deepcopy(premise_initial)
        state['disabled_rules'] = selected_cut['cut_rules']
        state['disabled_facts'] = selected_cut['cut_facts']
        seeds = {premise_engine.rules[r]['head']['node'] for r in selected_cut['cut_rules']}
        premise_engine.maintain(state,'premise_retraction',scope=premise_engine.reachable(seeds))
        restored = [n for n in premise_engine.order if state['values'][n] in ('T','F') and state['values'][n] != premise_initial['values'][n]]
        base_effects = {'trigger_nodes':[],'activated_rules':[],'affected_nodes':[]}
        common = {'node':premise_target,'value':premise_initial['values'][premise_target],'cut':selected_cut}
        base_example = dict(common,graph=graph,effects=base_effects,
            before={k:premise_initial[k] for k in fields},after={k:state[k] for k in fields})
        enhanced_graph = deepcopy(graph)
        enhanced_state,enhanced_before = deepcopy(state),deepcopy(premise_initial)
        effects = deepcopy(base_effects)
        if restored:
            seed = restored[0]
            layer = next(n['layer'] for n in graph['nodes'] if n['id']==seed)+1
            added_node = 'PremiseRecencyResult'
            enhanced_graph['nodes'].append({'id':added_node,'layer':layer,'lane':5})
            enhanced_graph['nodes'].sort(key=lambda n:(n['layer'],n['lane']))
            added_rule = {'id':'r9999','premise':{'node':seed,'value':state['values'][seed]},'head':{'node':added_node,'value':'T'}}
            enhanced_graph['rules'].append(added_rule)
            parents = [(added_node,'T')]
            for next_layer in range(layer+1,6):
                next_parents = []
                for lane in (0,2,4):
                    parent,value = parents[lane//2 % len(parents)]
                    head = f'L{next_layer}N{lane}'
                    output = opposite(state['values'][head]) if state['values'][head]!='U' else 'T'
                    enhanced_graph['rules'].append({'id':f'r{10000+len(enhanced_graph["rules"])}','premise':{'node':parent,'value':value},'head':{'node':head,'value':output}})
                    next_parents.append((head,output))
                parents=next_parents
            for snapshot in (enhanced_state,enhanced_before):
                snapshot['values'][added_node]='U';snapshot['histories'][added_node]=[];snapshot['governors'][added_node]=None
            engine=Oracle(enhanced_graph)
            old_clock=enhanced_state['clock']
            for restored_node in restored:engine.recompute_cf(enhanced_state,restored_node)
            effects={'trigger_nodes':restored,'activated_rules':sorted({e['source'] for records in enhanced_state['histories'].values() for e in records if int(e['id'][1:])>old_clock}),
                'affected_nodes':sorted(n for n in enhanced_state['values'] if enhanced_state['values'][n]!=state['values'].get(n,'U'))}
            assert added_node in effects['affected_nodes']
        for snapshot in (state,enhanced_state):
            for node_id,records in snapshot['histories'].items():
                valid=[e for e in records if e['valid'] and e['eligible']]
                assert snapshot['values'][node_id] == (valid[-1]['value'] if valid else 'U')
                assert all(e['source'] not in snapshot['disabled_rules'] for e in valid)
        assert sum(map(len,state['histories'].values())) == sum(map(len,premise_initial['histories'].values()))
        enhanced = dict(common,graph=enhanced_graph,effects=effects,
            before={k:enhanced_before[k] for k in fields},after={k:enhanced_state[k] for k in fields})
        if restored:enhanced['added_node']=added_node
        premise_examples[f'{depth:.1f}']={'base':base_example,'propagation':enhanced}
    payload['premise_explore']=premise_examples

    # T4 measures only changes caused by computation seeded at the external CF.
    cf_graph = deepcopy(graph)
    cf_seed = 'L1N0'
    assigned={f['node'] for f in cf_graph['facts']}
    for node in cf_graph['nodes']:
        if node['layer']==0 and node['id'] not in assigned:
            cf_graph['facts'].append({'id':f"cf_context_{node['id']}",'node':node['id'],'value':'T'})
    base_values = Oracle(cf_graph).initial()['values']
    cf_value = opposite(base_values[cf_seed])
    parents = [(cf_seed,cf_value)]
    for layer in range(2,6):
        next_parents=[]
        for lane in (0,1,2):
            parent,value=parents[lane % len(parents)]
            head=f'L{layer}N{lane}'
            output=opposite(base_values[head])
            cf_graph['rules'].append({'id':f'r{20000+len(cf_graph["rules"])}',
                'premise':{'node':parent,'value':value},'head':{'node':head,'value':output}})
            next_parents.append((head,output))
        parents=next_parents
    cf_engine=Oracle(cf_graph)
    initial_cf=cf_engine.initial()
    assert initial_cf['values']==base_values
    cf_state=deepcopy(initial_cf)
    # Only the CF target is cleared; all other resolved values remain visible.
    for event in cf_state['histories'][cf_seed]:
        cf_engine.invalidate(cf_state,cf_seed,event,'cf_preparation','retract_previous_cf_target_assignment')
    cf_engine.resolve(cf_state,cf_seed)
    prepared=deepcopy(cf_state)
    assert prepared['values'][cf_seed]=='U'
    assert all(prepared['values'][n] in ('T','F') for n in cf_engine.order if n!=cf_seed)
    cf_engine.add(cf_state,cf_seed,cf_value,'CF','cf_assignment')
    cf_clock=cf_state['clock']
    cf_engine.recompute_cf(cf_state,cf_seed)
    cf_affected=[n for n in cf_engine.order if n!=cf_seed and cf_state['values'][n]!=prepared['values'][n]]
    cf_rules=sorted({e['source'] for records in cf_state['histories'].values() for e in records if int(e['id'][1:])>cf_clock})
    assert len(cf_affected)>=9
    assert all(cf_state['values'][n] in ('T','F') for n in cf_affected)
    assert cf_state['values'][cf_seed]==cf_value
    cf_reachable=cf_engine.reachable([cf_seed])
    assert set(cf_affected) <= cf_reachable - {cf_seed}
    assert all(cf_state['values'][n]==prepared['values'][n] for n in cf_engine.order if n not in cf_reachable)
    assert cf_state['histories'][cf_seed][:-1]==prepared['histories'][cf_seed]
    assert cf_state['histories'][cf_seed][-1]['source']=='CF'
    payload['cf_explore']={'graph':cf_graph,'node':cf_seed,'value':cf_value,
        'old_value':initial_cf['values'][cf_seed],'affected_nodes':cf_affected,'activated_rules':cf_rules,
        'before':{k:prepared[k] for k in fields},'after':{k:cf_state[k] for k in fields}}

    payload['v1_rhp_enabled']=False
    payload['rhp_variants_are_illustrations']=True
    payload['conclusion_explore']['rhp_enabled']=False
    payload['conclusion_propagation']['rhp_enabled']=True
    for variants in payload['premise_explore'].values():
        variants['base']['rhp_enabled']=False
        variants['propagation']['rhp_enabled']=True
    counts = Counter(next(iter(revisions.values()))['states']['inference']['values'].values())
    output = ROOT / 'docs/assets/task-partial-base.json'
    output.write_text(json.dumps(payload, separators=(',',':')) + '\n')
    print(json.dumps({'output':str(output),'assigned_base':payload['assigned_base_count'],'base_count':payload['base_count'],'inference_labels':dict(counts),'cuts':len(revisions),'verified':True},indent=2))


if __name__ == '__main__':
    build()
