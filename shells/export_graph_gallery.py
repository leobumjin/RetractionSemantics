"""Export an audited candidate as a compact static graph gallery, not a release."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def export(data, output, preview_per_split=5):
    spec = importlib.util.spec_from_file_location('gallery_audit', ROOT / 'evaluation/evaluate.py')
    evaluator = importlib.util.module_from_spec(spec); spec.loader.exec_module(evaluator)
    report = evaluator.evaluate(data)
    manifest = json.loads((data / 'manifest.json').read_text())
    output.mkdir(parents=True, exist_ok=True)
    entries = []
    selection=json.loads((data/'query-selection.json').read_text())
    graph_selection={}
    for row in selection['strata']:graph_selection.setdefault(row['graph_id'],[]).append(row)
    for split in manifest['config']['graphs_per_cell']:
        selected_count = 0
        for line in (data / f'{split}.cases.jsonl').read_text().splitlines():
            if preview_per_split is not None and selected_count >= preview_per_split:
                break
            case = json.loads(line)
            selected_count += 1
            revisions = {}
            for key, revision in case['revisions'].items():
                states = {}
                for phase, state in revision['checkpoints'].items():
                    states[phase] = {k: state[k] for k in ('values','governors','histories','disabled_rules','disabled_facts')}
                    for node, events in state['histories'].items():
                        states[phase]['histories'][node] = [{k:e[k] for k in ('id','source','value','valid','eligible','premise')} for e in events]
                revisions[key] = {'cut':revision['cut'], 'states':states, 'workload':revision['computation_workload']}
            payload = {'graph_id':case['graph_id'],'belief_base_id':case['belief_base_id'],
                       'split':split,'support_mode':case['support_mode'],'difficulty':case['difficulty'],
                       'width':case['width'],'depth':case['depth'],'graph':case['graph'],'cf':case['cf'],
                       'revisions':revisions,'query_selection':[{k:v for k,v in row.items() if k!='graph_id'} for row in graph_selection.get(case['graph_id'],[])]}
            name = f'preview-{split}-{selected_count:02d}.json' if preview_per_split is not None else case['graph_id'] + '.json'
            encoded = (json.dumps(payload,separators=(',',':'))+'\n').encode()
            (output / name).write_bytes(encoded)
            entries.append({'graph_id':case['graph_id'],'belief_base_id':case['belief_base_id'],
                            'split':split,'support_mode':case['support_mode'],'difficulty':case['difficulty'],
                            'width':case['width'],'depth':case['depth'],'file':name,
                            'sha256':hashlib.sha256(encoded).hexdigest()})
    if (preview_per_split is None and len(entries) != report['graphs']) or len({e['graph_id'] for e in entries}) != len(entries):
        raise ValueError('Gallery graph inventory mismatch')
    index = {'version':report['version'],'source_run':data.parent.name,'status':'validated_candidate',
             'semantics':report['semantics'],'query_schema':report['query_schema'],
             'graph_count':len(entries),'dataset_graph_count':report['graphs'],'preview_only':preview_per_split is not None,'source_files':manifest['files'],'graphs':entries}
    (output / 'index.json').write_text(json.dumps(index,indent=2)+'\n')
    return {'graphs':len(entries),'splits':dict(Counter(e['split'] for e in entries)),
            'output':str(output),'bytes':sum((output/e['file']).stat().st_size for e in entries)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,required=True)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--all-graphs',action='store_true',help='Export the full local gallery instead of the tracked preview.')
    parser.add_argument('--preview-per-split',type=int,default=5,help='Preview graphs per split (default: 5).')
    args=parser.parse_args()
    if args.preview_per_split < 1: parser.error('--preview-per-split must be positive')
    version=json.loads((args.data/'manifest.json').read_text())['version']
    if version not in ('v1','v2'):parser.error('Unsupported version')
    output=args.output or ROOT/f'docs/assets/{version}-graphs'
    print(json.dumps(export(args.data,output,None if args.all_graphs else args.preview_per_split),indent=2))


if __name__=='__main__':main()
