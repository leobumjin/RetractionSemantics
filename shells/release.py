"""Freeze an audited versioned candidate locally, or verify its immutable inventory."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def files(root, version):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for directory in (f'data/{version}', f'versions/{version}/generation', f'versions/{version}/metadata')
            for p in sorted((root / directory).rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}


def verify(version, root=ROOT):
    manifest = json.loads((root / f'versions/{version}/manifest.json').read_text())
    if manifest['status'] != 'frozen':
        raise ValueError('Version is a development candidate, not a frozen release')
    if files(root, version) != manifest['files']:
        raise ValueError('Release inventory or checksum mismatch')
    return manifest


def freeze(version, run, root=ROOT):
    if version not in json.loads((root/'versions/registry.json').read_text())['versions']:
        raise ValueError('Unregistered dataset version')
    if not run or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in run):
        raise ValueError('Run name must be a single ASCII identifier')
    candidate = root / f'runs/{version}/{run}/data'
    target = root / f'data/{version}'
    if target.exists():
        raise ValueError('Release destination already exists; preserve existing data and use a new version')
    spec = importlib.util.spec_from_file_location('release_evaluator', root / 'evaluation/evaluate.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    report = module.evaluate(candidate)
    if report['version'] != version:raise ValueError('Candidate version differs from release destination')
    provenance = json.loads((candidate.parent / 'run.json').read_text())
    for relative, digest in provenance['source_sha256'].items():
        if '/generation/' in relative or '/metadata/' in relative:
            if hashlib.sha256((root / relative).read_bytes()).hexdigest() != digest:
                raise ValueError(f'Candidate source changed after generation: {relative}')
    shutil.copytree(candidate, target)
    manifest = {'schema_version': 1, 'version': version, 'status': 'frozen', 'source_run': run,
                'semantics': report['semantics'], 'query_schema': report['query_schema'], 'graphs': report['graphs'], 'queries': report['queries'],
                'label_source': 'symbolic_oracle', 'files': files(root, version)}
    write(root / f'versions/{version}/manifest.json', manifest)
    shutil.copyfile(candidate / 'statistics.json', root / f'versions/{version}/statistics.json')
    registry = json.loads((root / 'versions/registry.json').read_text())
    registry['versions'][version]['status'] = 'frozen'
    registry['latest'] = version
    write(root / 'versions/registry.json', registry)
    verify(version, root)
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['verify','freeze'])
    parser.add_argument('version',choices=['v1','v2'])
    parser.add_argument('--run')
    args=parser.parse_args()
    try:
        if args.command=='freeze':
            if not args.run:parser.error('freeze requires --run')
            result=freeze(args.version,args.run)
        else:result=verify(args.version)
    except (ValueError,OSError,KeyError) as exc:
        parser.exit(1,f'{exc}\n')
    print(json.dumps({'version':args.version,'status':result['status'],'files':len(result['files'])},indent=2))


if __name__=='__main__':main()
