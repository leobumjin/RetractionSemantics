"""Dispatch audits to the dataset version's isolated reference/oracle pipeline."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def evaluate(data):
    data = Path(data).resolve()
    version = json.loads((data / 'manifest.json').read_text()).get('version')
    registry = json.loads((ROOT / 'versions/registry.json').read_text())
    if version not in registry['versions']:
        raise ValueError('Unsupported dataset version')
    # Separate interpreters prevent cached `dataset`/`oracle` modules from mixing
    # v1 and v2 when both are audited in one export or release process.
    script = ROOT / 'versions' / version / 'generation/evaluate.py'
    result = subprocess.run([sys.executable, str(script), '--data', str(data)],
                            capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or 'Version-specific audit failed')
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():parser.error('Output exists; choose a new report path')
    report = evaluate(args.data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':main()
