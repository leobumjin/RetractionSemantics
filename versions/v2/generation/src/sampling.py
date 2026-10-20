"""Frozen initial governing route and deterministic evaluation query strata."""
import hashlib
from collections import defaultdict

POLICY='initial_governing_route_cap2_v1'

def initial_route(record):
    initial=next(iter(record['revisions'].values()))['checkpoints']['inference']
    rules={r['id']:r for r in record['graph']['rules']}
    parents={}
    for node,governor in initial['governors'].items():
        event=next((e for e in initial['histories'][node] if e['id']==governor),None)
        if event and event['source'] in rules:parents[node]=rules[event['source']]['premise']['node']
    target=record['cf']['node']; ancestors=set();cursor=target
    while cursor in parents:
        cursor=parents[cursor];ancestors.add(cursor)
    descendants=set()
    for n in record['graph']['nodes']:
        node=n['id']
        if parents.get(node)==target or parents.get(node) in descendants:descendants.add(node)
    return {'forward_retraction':descendants,
            'backward_retraction':ancestors,
            'recomputation':ancestors|{target}|descendants}


def select(candidates, record):
    routes=initial_route(record);buckets=defaultdict(list)
    for query in candidates:
        task=query['query_step']
        if task=='1_base_infer':
            yield query
            continue
        phase={'2_forward_retract':'forward_retraction','3_backward_retract':'backward_retraction','4_recompute':'recomputation'}[task]
        position='on_path' if query['query_node_id'] in routes[phase] else 'off_path'
        if phase!='recomputation' and position=='off_path':continue
        query['metadata'].update(path_position=position,path_definition='initial_governing_route_through_cf',sampling_policy=POLICY)
        buckets[(task,query['backward_retraction_type'],position,query['query_type'])].append(query)
    for key in sorted(buckets,key=str):
        ranked=sorted(buckets[key],key=lambda q:hashlib.sha256((POLICY+q['query_id']).encode()).hexdigest())
        for query in ranked[:2]:yield query


def inventory(record, candidates, selected):
    routes=initial_route(record);result=[]
    for cut in record['revisions']:
        for phase,step in [('forward_retraction','2_forward_retract'),('backward_retraction','3_backward_retract'),('recomputation','4_recompute')]:
            if phase=='forward_retraction' and cut!=next(iter(record['revisions'])):continue
            cut_type=None if phase=='forward_retraction' else 'cut='+cut
            for position in (['on_path','off_path'] if phase=='recomputation' else ['on_path']):
                for label in ['BM','BU']:
                    def matches(q):
                        return q['query_step']==step and q['backward_retraction_type']==cut_type and q['query_type']==label and (q['query_node_id'] in routes[phase])==(position=='on_path')
                    available=sum(matches(q) for q in candidates);chosen=sum(matches(q) for q in selected)
                    result.append({'graph_id':record['graph_id'],'query_step':step,'backward_retraction_type':cut_type,'path_position':position,'query_type':label,'available':available,'selected':chosen,'limit':2,'shortfall':2-chosen})
    return result
