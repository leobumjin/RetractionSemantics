from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

PIPELINE=Path(__file__).resolve().parents[1]
ROOT=PIPELINE.parents[2]
sys.path.insert(0,str(PIPELINE/'src'))
from oracle import Oracle, SEMANTICS
from cuts import materialize_cut
from dataset import all_queries, make_record, audit_record, queries, fingerprint, digest, public_graph, base_record
from workload import measure
from validation import validate_query
from prompt import model_input


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


runner=load('v1_runner',PIPELINE/'run.py')
evaluator=load('v1_evaluator',ROOT/'evaluation/evaluate.py')
DESIGN=json.loads((PIPELINE/'configs/design.json').read_text())
INSTRUCTIONS=json.loads((PIPELINE.parent/'metadata/instructions.json').read_text())


def fixture(alternative='F'):
    nodes=[{'id':n,'layer':layer} for n,layer in [('A',0),('B',0),('C',1),('D',2),('E',3),('F',4)]]
    rules=[]
    for p,pv,h,hv in [('B','T','C','F'),('A','T','C','T'),('C','T','D','T'),
                       ('B','T','E',alternative),('D','T','E','T'),('D','F','E','F'),
                       ('E','T','F','T'),('E','F','F','F')]:
        rules.append({'id':f'r{len(rules)}','premise':{'node':p,'value':pv},'head':{'node':h,'value':hv}})
    return {'nodes':nodes,'facts':[{'id':'a','node':'A','value':'T'},{'id':'b','node':'B','value':'T'}],'rules':rules}


def custom_case(graph,depth=0.5):
    cf={'node':'D','value':'F'};oracle=Oracle(graph)
    checkpoints=oracle.revision(cf,depth);graph_id=fingerprint(graph)
    return {'graph':graph,'graph_id':graph_id,
            'belief_base_id':digest({'graph_id':graph_id,'initial_beliefs':graph['facts']}),
            'cf':cf,'split':'test','difficulty':'easy','support_mode':'multi','depth':5,'width':2,
            'revisions':{f'{depth:.1f}':{'checkpoints':checkpoints,'cut':materialize_cut(oracle,checkpoints['inference'],'D',depth),
                                       'computation_workload':measure(graph,checkpoints)}}}


class CutTests(unittest.TestCase):
    def test_half_step_sequence_and_source_preservation(self):
        oracle=Oracle(fixture());initial=oracle.initial()
        plans=[materialize_cut(oracle,initial,'D',d) for d in (0.5,1,1.5,2)]
        self.assertEqual(plans[0]['cut_rules'],['r2'])
        self.assertEqual(plans[0]['components'][0]['kind'],'edge')
        self.assertEqual(plans[1]['cut_rules'],['r1','r2'])
        self.assertNotIn('r0',plans[1]['cut_rules'])
        self.assertEqual(plans[2]['cut_rules'],plans[1]['cut_rules'])
        self.assertEqual([p['kind'] for p in plans[2]['components']],['edge','literal','edge'])
        self.assertEqual(plans[3]['cut_facts'],['a'])
        self.assertEqual([p['kind'] for p in plans[3]['components']],['edge','literal','edge','literal'])
        self.assertEqual(initial,oracle.initial())

    def test_edge_only_does_not_retract_its_source(self):
        state=Oracle(fixture()).revision({'node':'D','value':'F'},0.5)
        self.assertEqual(state['backward_retraction']['values']['C'],'T')
        self.assertEqual(state['backward_retraction']['values']['A'],'T')

    def test_literal_cut_restores_opposite_and_can_reach_base(self):
        oracle=Oracle(fixture())
        one=oracle.revision({'node':'D','value':'F'},1)
        two=oracle.revision({'node':'D','value':'F'},2)
        self.assertEqual(one['backward_retraction']['values']['C'],'F')
        self.assertEqual(two['backward_retraction']['values']['A'],'U')
        self.assertEqual(two['backward_retraction']['values']['B'],'T')
        self.assertEqual(two['backward_retraction']['values']['C'],'F')

    def test_reject_invalid_or_out_of_range_cut(self):
        oracle=Oracle(fixture())
        for depth in (0,-0.5,0.25,True,float('nan'),float('inf'),2.5):
            with self.subTest(depth=depth),self.assertRaises(ValueError):
                materialize_cut(oracle,oracle.initial(),'D',depth)

    def test_cut_variants_share_one_initial_state(self):
        record=make_record(2,3,5,'multi','easy','test')
        states=[r['checkpoints'] for r in record['revisions'].values()]
        for stage in ('inference','target_assignment','forward_retraction'):
            self.assertTrue(all(s[stage]==states[0][stage] for s in states))


class SemanticsTests(unittest.TestCase):
    def test_opposite_restoration_and_no_fresh_retraction(self):
        states=Oracle(fixture()).revision({'node':'D','value':'F'})
        self.assertEqual(states['inference']['values']['E'],'T')
        self.assertEqual(states['target_assignment']['values']['D'],'F')
        self.assertEqual(states['forward_retraction']['values']['E'],'F')
        self.assertEqual(states['forward_retraction']['values']['F'],'U')
        self.assertEqual(states['backward_retraction']['values']['D'],'F')
        self.assertEqual(states['recomputation']['values']['D'],'F')
        self.assertEqual(states['recomputation']['values']['F'],'U')
        births=lambda s:sum(len(h) for h in s['histories'].values())
        for phase,prior in [('forward_retraction','target_assignment'),
                            ('backward_retraction','forward_retraction')]:
            self.assertEqual(births(states[phase]),births(states[prior]))

    def test_same_value_alternative_is_restored(self):
        state=Oracle(fixture('T')).revision({'node':'D','value':'F'})['forward_retraction']
        self.assertEqual(state['values']['E'],'T')
        surviving=[e for e in state['histories']['E'] if e['valid']]
        self.assertEqual(len(surviving),1);self.assertTrue(surviving[0]['eligible'])

    def test_single_support_is_unknown_after_loss(self):
        case=make_record(123,3,5,'single','easy','test')
        checkpoints=case['revisions']['1.0']['checkpoints']
        changed=[v for n,v in checkpoints['forward_retraction']['values'].items()
                 if n!=case['cf']['node'] and v!=checkpoints['inference']['values'][n]]
        self.assertTrue(changed);self.assertEqual(set(changed),{'U'})

    def test_reject_invalid_cf_and_non_dag(self):
        with self.assertRaises(ValueError):Oracle(fixture()).revision({'node':'D','value':'T'})
        graph=fixture();graph['rules'][0]['premise']['node']='F'
        with self.assertRaises(ValueError):Oracle(graph)

    def test_all_shapes_modes_and_cuts_match_independent_reference(self):
        for difficulty,width,depth in [('easy',3,5),('normal',4,5),('normal',5,6),('hard',5,5),('hard',7,7)]:
            for mode in ('single','multi','mixed'):
                for seed in range(4):
                    with self.subTest(difficulty=difficulty,width=width,mode=mode,seed=seed):
                        self.assertTrue(audit_record(make_record(seed,width,depth,mode,difficulty,'test')))

    def test_independent_reference_catches_shared_replay_corruption(self):
        case=make_record(12,3,5,'multi','easy','test',cut_depths=(1.0,))
        bad=case['revisions']['1.0']['checkpoints']
        bad['recomputation']['values']['L0N0']='U'
        with patch.object(Oracle,'revision',return_value=deepcopy(bad)):
            with self.assertRaisesRegex(ValueError,'Independent reference'):
                audit_record(case)

    def test_independent_reference_catches_wrong_maintenance_scope(self):
        case=make_record(12,3,5,'single','easy','test',cut_depths=(1.0,))
        oracle=Oracle(case['graph'])
        with patch.object(Oracle,'reachable',return_value=set()):
            case['revisions']['1.0']['checkpoints']=oracle.revision(case['cf'],1.0)
            with self.assertRaisesRegex(ValueError,'Independent reference'):
                audit_record(case)

    def test_workload_tampering_is_rejected(self):
        case=make_record(1,3,5,'multi','easy','test')
        case['revisions']['1.0']['computation_workload']['backward_retraction']['nodes_evaluated']+=1
        with self.assertRaisesRegex(ValueError,'Workload'):audit_record(case)

    def test_workload_counts_are_real_visits_not_changes(self):
        case=make_record(1,3,5,'multi','easy','test')
        workload=case['revisions']['0.5']['computation_workload']
        self.assertEqual(workload['inference']['nodes_evaluated'],15)
        self.assertGreater(workload['forward_retraction']['nodes_evaluated'],0)
        self.assertLess(workload['forward_retraction']['nodes_evaluated'],15)
        self.assertGreater(workload['backward_retraction']['nodes_evaluated'],0)
        self.assertLess(workload['backward_retraction']['nodes_evaluated'],15)
        self.assertEqual(workload['backward_retraction']['nodes_value_changed'],0)
        self.assertLess(workload['recomputation']['nodes_evaluated'],14)


class DeferredComputationTests(unittest.TestCase):
    def test_restoration_does_not_infer_until_final_recomputation(self):
        states=Oracle(fixture()).revision({'node':'D','value':'F'},1)
        self.assertEqual(set(states),{'inference','target_assignment','forward_retraction','backward_retraction','recomputation'})
        self.assertEqual(states['forward_retraction']['values']['E'],'F')
        self.assertEqual(states['forward_retraction']['values']['F'],'U')
        self.assertEqual(states['recomputation']['values']['F'],'U')
        for phase in ('forward_retraction','backward_retraction'):
            self.assertEqual(measure(fixture(),states)[phase]['beliefs_added'],0)
            self.assertEqual(states[phase]['values']['D'],'F')

    def test_no_intermediate_computation_in_queries_or_workload(self):
        for mode in ('single','multi','mixed'):
            case=make_record(3,5,6,mode,'fixed','test')
            self.assertTrue(audit_record(case))
            for rev in case['revisions'].values():
                self.assertEqual(set(rev['computation_workload']),{'inference','forward_retraction','backward_retraction','recomputation'})
                for phase in ('forward_retraction','backward_retraction'):
                    self.assertEqual(rev['computation_workload'][phase]['beliefs_added'],0)
            for query in queries(case):
                self.assertEqual(len(query['computation_workload']['step_total']['operation_phases']),1)
                self.assertTrue(validate_query(query,case))

    def test_extra_intermediate_checkpoint_is_rejected(self):
        case=make_record(3,5,6,'multi','fixed','test')
        rev=case['revisions']['1.0']
        rev['checkpoints']['forward_flip']=deepcopy(rev['checkpoints']['forward_retraction'])
        with self.assertRaisesRegex(ValueError,'forbids intermediate'):audit_record(case)

    def test_generated_node_pairs_are_unique(self):
        for mode in ('single','multi','mixed'):
            for seed in range(10):
                case=make_record(seed,5,6,mode,'fixed','test')
                pairs=[(r['premise']['node'],r['head']['node']) for r in case['graph']['rules']]
                self.assertEqual(len(pairs),len(set(pairs)))
                self.assertTrue(audit_record(case))

    def test_parallel_edge_with_different_polarity_is_rejected(self):
        case=make_record(3,5,6,'multi','fixed','test')
        rule=deepcopy(case['graph']['rules'][0]);rule['id']='parallel'
        rule['premise']['value']='F' if rule['premise']['value']=='T' else 'T'
        case['graph']['rules'].append(rule)
        with self.assertRaisesRegex(ValueError,'parallel edges forbidden'):audit_record(case)

    def test_graph_rejects_backward_edges_and_cycles(self):
        graph=fixture()
        graph['rules'].append({'id':'cycle','premise':{'node':'F','value':'T'},'head':{'node':'A','value':'T'}})
        with self.assertRaisesRegex(ValueError,'Rules must increase layers'):Oracle(graph)


class NoRHPTests(unittest.TestCase):
    def test_v1_rejects_enabling_rhp(self):
        with self.assertRaisesRegex(ValueError,'RHP disabled'):
            Oracle(fixture(),rhp_enabled=True)

    def test_forward_restores_f_without_activating_its_new_rule(self):
        states=Oracle(fixture()).revision({'node':'D','value':'F'},1.0)
        self.assertEqual(states['forward_retraction']['values']['E'],'F')
        self.assertEqual(states['forward_retraction']['values']['F'],'U')
        self.assertFalse(any(e['source']=='r7' for e in states['forward_retraction']['histories']['F']))
        from validation import validate_no_rhp
        self.assertTrue(validate_no_rhp(states['target_assignment'],states['forward_retraction']))

    def test_backward_restores_f_without_propagating_into_a_new_node(self):
        graph=fixture()
        graph['nodes'].insert(4,{'id':'Y','layer':2})
        graph['rules'].append({'id':'r99','premise':{'node':'C','value':'F'},'head':{'node':'Y','value':'T'}})
        states=Oracle(graph).revision({'node':'D','value':'F'},1.0)
        self.assertEqual(states['backward_retraction']['values']['C'],'F')
        self.assertEqual(states['backward_retraction']['values']['Y'],'U')
        self.assertEqual(states['backward_retraction']['histories']['Y'],[])
        self.assertEqual(states['recomputation']['histories']['Y'],[])
        from reference import execute
        reference,_,_=execute(graph,{'node':'D','value':'F'},1.0)
        self.assertEqual(reference['backward_retraction']['values'],states['backward_retraction']['values'])

    def test_rhp_guard_rejects_replacing_a_record_without_changing_count(self):
        from validation import validate_no_rhp
        states=Oracle(fixture()).revision({'node':'D','value':'F'},1.0)
        corrupted=deepcopy(states['forward_retraction'])
        corrupted['histories']['E'][0]['source']='r7'
        with self.assertRaisesRegex(ValueError,'RHP disabled'):
            validate_no_rhp(states['target_assignment'],corrupted)


class MixedSupportTests(unittest.TestCase):
    def test_counts_are_sampled_per_node_and_seed_is_reproducible(self):
        first=make_record(57,5,6,'mixed','fixed','test')
        self.assertEqual(first,make_record(57,5,6,'mixed','fixed','test'))
        initial=first['revisions']['1.0']['checkpoints']['inference']
        counts={n['id']:sum(e['valid'] for e in initial['histories'][n['id']]) for n in first['graph']['nodes'] if n['layer']}
        self.assertEqual(set(counts.values()),{1,2})
        self.assertTrue(audit_record(first))
        second=make_record(58,5,6,'mixed','fixed','test')
        self.assertNotEqual(first['graph'],second['graph'])

    def test_production_configuration_has_only_support_1_to_2(self):
        self.assertEqual(DESIGN['support_modes'],['mixed'])
        self.assertEqual(DESIGN['initial_support']['scope'],'per_derived_node')


class QueryTests(unittest.TestCase):
    def test_labels_measure_value_not_record_invalidation(self):
        graph=fixture()
        graph['rules'].append({'id':'stable','premise':{'node':'B','value':'T'},'head':{'node':'E','value':'T'}})
        case=custom_case(graph)
        query=next(q for q in all_queries(case) if q['query_step']=='2_forward_retract' and q['query_node_id']=='E')
        self.assertEqual(query['query_type'],'BM');self.assertIs(query['answer']['value_changed'],False)
        states=case['revisions']['0.5']['checkpoints']
        self.assertTrue(any(e['source']=='r4' and not e['valid'] for e in states['forward_retraction']['histories']['E']))
        self.assertTrue(validate_query(query,case))

    def test_phase_local_labels_do_not_count_earlier_changes(self):
        case=custom_case(fixture())
        q={q['query_step']:q for q in all_queries(case) if q['query_node_id']=='E'}
        self.assertEqual(q['2_forward_retract']['query_type'],'BU')
        self.assertEqual(q['3_backward_retract']['query_type'],'BM')
        self.assertEqual(q['4_recompute']['query_type'],'BM')
        for query in q.values():self.assertTrue(validate_query(query,case))

    def test_inference_compares_actual_base_values(self):
        case=make_record(3,3,5,'single','easy','test')
        q=[q for q in all_queries(case) if q['query_step']=='1_base_infer']
        for query in q:
            self.assertEqual(query['query_type'],'BM' if query['metadata']['query_node_depth']==0 else 'BU')

    def test_unique_cut_independent_questions_and_references(self):
        case=make_record(3,3,5,'multi','easy','test');qs=list(all_queries(case))
        self.assertEqual(len(qs),150);self.assertEqual(len({q['query_id'] for q in qs}),150)
        self.assertEqual(sum(q['query_step']=='1_base_infer' for q in qs),15)
        self.assertEqual(sum(q['query_step']=='3_backward_retract' for q in qs),60)
        for q in qs:
            validate_query(q,case)
            self.assertEqual(q['backward_retraction_type'] is None,q['query_step'] in ('1_base_infer','2_forward_retract'))

    def test_prompt_excludes_answer_and_workload(self):
        case=make_record(3,3,5,'multi','easy','test');query=next(all_queries(case))
        prompt=model_input(query,{'graph_id':case['graph_id'],**public_graph(case['graph'])},base_record(case),INSTRUCTIONS)
        self.assertFalse(set(prompt['query']) & {'answer','query_type','metadata','computation_workload'})
        self.assertNotIn('instruction',query)
        bad=deepcopy(query);bad['belief_base_id']='wrong'
        with self.assertRaises(ValueError):model_input(bad,{'graph_id':case['graph_id']},base_record(case),INSTRUCTIONS)

    def test_graph_id_is_independent_of_initial_values(self):
        a=fixture();b=deepcopy(a);b['facts'][0]['value']='F'
        self.assertEqual(fingerprint(a),fingerprint(b))
        self.assertNotEqual(digest(a['facts']),digest(b['facts']))

    def test_edge_only_backward_questions_are_value_maintenance(self):
        case=make_record(5,3,5,'multi','easy','test')
        qs=[q for q in all_queries(case) if q['query_step']=='3_backward_retract' and q['backward_retraction_type']=='cut=0.5']
        self.assertEqual(len(qs),15)
        self.assertEqual({q['query_type'] for q in qs},{'BM'})

    def test_tampered_labels_are_rejected(self):
        case=make_record(3,3,5,'single','easy','test');q=next(all_queries(case))
        q['answer']['value_changed']=not q['answer']['value_changed']
        with self.assertRaises(ValueError):validate_query(q,case)


class CFCausalityTests(unittest.TestCase):
    def test_restored_value_is_not_a_recompute_seed(self):
        states=Oracle(fixture()).revision({'node':'D','value':'F'},1)
        self.assertEqual(states['forward_retraction']['values']['E'],'F')
        self.assertEqual(states['backward_retraction']['values']['F'],'U')
        # CF adds support to E=F but its resolved value stays F: stop there.
        self.assertEqual(states['recomputation']['values']['E'],'F')
        self.assertEqual(states['recomputation']['values']['F'],'U')
        self.assertFalse(any(e['source']=='r7' for e in states['recomputation']['histories']['F']))

    def test_no_recompute_changes_outside_cf_descendants(self):
        for mode in ('single','multi','mixed'):
            case=make_record(7,5,6,mode,'fixed','test');oracle=Oracle(case['graph'])
            outside=set(oracle.order)-oracle.reachable({case['cf']['node']})
            for rev in case['revisions'].values():
                for node in outside:
                    self.assertEqual(rev['checkpoints']['backward_retraction']['histories'][node],rev['checkpoints']['recomputation']['histories'][node])
                self.assertTrue(audit_record(case))


class SelectionTests(unittest.TestCase):
    def test_caps_and_independent_path_membership(self):
        from validation import validate_selection
        for mode in ('single','multi','mixed'):
            for seed in range(3):
                case=make_record(seed,5,6,mode,'fixed','test')
                chosen=list(queries(case))
                self.assertTrue(len(chosen)<len(list(all_queries(case))))
                validate_selection(case,chosen)
                self.assertEqual(chosen,list(queries(case)))
                groups={}
                for q in chosen:
                    if q['query_step']=='1_base_infer':continue
                    if q['query_step']!='4_recompute':self.assertEqual(q['metadata']['path_position'],'on_path')
                    key=(q['query_step'],q['backward_retraction_type'],q['metadata']['path_position'],q['query_type'])
                    groups[key]=groups.get(key,0)+1
                self.assertTrue(all(n<=2 for n in groups.values()))

    def test_missing_or_wrong_path_query_is_rejected(self):
        from validation import validate_selection
        case=make_record(42,5,6,'multi','fixed','test');chosen=list(queries(case))
        with self.assertRaisesRegex(ValueError,'coverage'):validate_selection(case,chosen[:-1])
        q=next(q for q in chosen if q['query_step']!='1_base_infer')
        q['metadata']['path_position']='wrong'
        with self.assertRaisesRegex(ValueError,'path membership'):validate_selection(case,chosen)

    def test_surviving_support_stack_is_not_discarded(self):
        oracle=Oracle({'nodes':[{'id':'X','layer':0}],'facts':[],'rules':[]})
        state=oracle.empty()
        for i,value in enumerate(['T','F','T']):oracle.add(state,'X',value,str(i),'base')
        for expected in ['F','T','U']:
            old=state['values']['X'];governor=state['governors']['X']
            event=next(e for e in state['histories']['X'] if e['id']==governor)
            oracle.invalidate(state,'X',event,'forward_retraction','test')
            oracle.restore(state,'X',old,governor,'forward_retraction')
            self.assertEqual(state['values']['X'],expected)
        self.assertTrue(all(e['eligible'] for e in state['histories']['X']))


class PipelineTests(unittest.TestCase):
    def test_deterministic_generation_full_audit_and_tamper(self):
        config={'seed':42,'graphs_per_cell':{'train':1,'validation':1,'test':1}}
        with tempfile.TemporaryDirectory() as temp:
            a,b=Path(temp)/'a',Path(temp)/'b'
            runner.generate(config,DESIGN,a);runner.generate(config,DESIGN,b)
            self.assertEqual({p.name:p.read_bytes() for p in a.iterdir()},{p.name:p.read_bytes() for p in b.iterdir()})
            report=evaluator.evaluate(a)
            self.assertEqual(report['graphs'],3);self.assertEqual(report['revision_cases'],12)
            self.assertTrue(all(r['width']==5 and r['depth']==6 and r['difficulty']=='fixed' for r in [json.loads(line) for line in (a/'train.cases.jsonl').read_text().splitlines()]))
            self.assertIn('independent_workload_counts',report['checks'])
            # Recompute checksums so the semantic audit, not merely hashing, catches the bad label.
            path=a/'train.queries.jsonl';qs=[json.loads(l) for l in path.read_text().splitlines()]
            qs[0]['query_type']='BU' if qs[0]['query_type']=='BM' else 'BM'
            path.write_text(''.join(json.dumps(q)+'\n' for q in qs))
            manifest=json.loads((a/'manifest.json').read_text());manifest['files'][path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
            (a/'manifest.json').write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,'Public queries'):evaluator.evaluate(a)

    def test_release_freeze_verify_and_tamper_detection(self):
        release=load('v1_release',ROOT/'shells/release.py')
        config={'seed':9,'graphs_per_cell':{'test':1}}
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            shutil.copytree(ROOT/'versions',root/'versions',ignore=shutil.ignore_patterns('__pycache__'))
            shutil.copytree(ROOT/'evaluation',root/'evaluation',ignore=shutil.ignore_patterns('__pycache__'))
            run=root/'runs/v1/example';run.mkdir(parents=True)
            runner.generate(config,DESIGN,run/'data')
            provenance={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
                        for folder in ('generation','metadata') for p in (root/f'versions/v1/{folder}').rglob('*') if p.is_file()}
            (run/'run.json').write_text(json.dumps({'source_sha256':provenance}))
            release.freeze('v1','example',root);self.assertEqual(release.verify('v1',root)['status'],'frozen')
            with self.assertRaises(ValueError):release.freeze('v1','example',root)
            (root/'data/v1/test.queries.jsonl').write_text('{}\n')
            with self.assertRaises(ValueError):release.verify('v1',root)



class RuleStatementContractTests(unittest.TestCase):
    def test_c1_adds_exactly_one_external_record_without_erasing_history(self):
        states=Oracle(fixture()).revision({'node':'D','value':'F'},1)
        original=states['inference']['histories']['D']
        assigned=states['target_assignment']['histories']['D']
        self.assertEqual(assigned[:-1],original)
        self.assertEqual(assigned[-1]['source'],'CF')
        self.assertIsNone(assigned[-1]['premise'])
        self.assertEqual(assigned[-1]['value'],'F')
        self.assertTrue(all(e['valid'] for e in assigned))
        for phase in ('target_assignment','forward_retraction','backward_retraction','recomputation'):
            self.assertEqual(states[phase]['values']['D'],'F')
            self.assertEqual(sum(e['source']=='CF' for e in states[phase]['histories']['D']),1)

    def test_a1_numeric_rule_order_is_independent_of_input_rule_list(self):
        graph={'nodes':[{'id':'S','layer':0},{'id':'H','layer':1}],
               'facts':[{'id':'base','node':'S','value':'T'}],
               'rules':[{'id':key,'premise':{'node':'S','value':'T'},'head':{'node':'H','value':value}}
                        for key,value in [('r10','F'),('r2','T')]]}
        state=Oracle(graph).initial()
        self.assertEqual([e['source'] for e in state['histories']['H']],['r2','r10'])
        self.assertEqual(state['values']['H'],'F')

    def test_r1_ttf_history_restores_t_then_t_then_unknown(self):
        oracle=Oracle({'nodes':[{'id':'N','layer':0}],'facts':[],'rules':[]})
        state=oracle.empty()
        for i,value in enumerate(['T','T','F']):oracle.add(state,'N',value,str(i),'base')
        for expected in ['T','T','U']:
            current=next(e for e in state['histories']['N'] if e['id']==state['governors']['N'])
            oracle.invalidate(state,'N',current,'forward_retraction','source_lost')
            oracle.resolve(state,'N')
            self.assertEqual(state['values']['N'],expected)
        self.assertEqual(len(state['histories']['N']),3)

    def test_c2_same_value_new_support_does_not_seed_the_next_node(self):
        states=Oracle(fixture()).revision({'node':'D','value':'F'},1)
        before=states['backward_retraction'];after=states['recomputation']
        self.assertEqual(before['values']['E'],'F')
        self.assertEqual(after['values']['E'],'F')
        self.assertGreater(len(after['histories']['E']),len(before['histories']['E']))
        self.assertEqual(after['histories']['F'],before['histories']['F'])

    def test_old_semantics_are_rejected_even_with_current_payload(self):
        case=make_record(81,3,5,'single','easy','test')
        case['semantics']='legacy_deferred_cf'
        with self.assertRaisesRegex(ValueError,'Unsupported case semantics'):audit_record(case)

if __name__=='__main__':unittest.main()
