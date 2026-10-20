"""Protect fixed v1 dimensions and isolate version-specific oracle imports."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('version_audit', ROOT/'evaluation/evaluate.py')
evaluator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluator)


class VersionRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.temp.name)
        for version in ('v1', 'v2'):
            # Generation, like auditing, runs in a fresh interpreter per version.
            code = """
import json,runpy,sys
from pathlib import Path
pipeline=Path(sys.argv[1])
runner=runpy.run_path(str(pipeline/'run.py'))
runner['generate']({'seed':42,'graphs_per_cell':{'test':1}},
 json.loads((pipeline/'configs/design.json').read_text()),Path(sys.argv[2]))
"""
            subprocess.run([sys.executable, '-c', code,
                            str(ROOT/f'versions/{version}/generation'), str(cls.base/version)],
                           check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_both_versions_in_one_process(self):
        for version in ('v2', 'v1', 'v2'):
            report = evaluator.evaluate(self.base/version)
            self.assertEqual(report['version'], version)
            self.assertEqual(report['graphs'], 1 if version=='v1' else 6)
            self.assertTrue(report['valid'])
        cases = [json.loads(line) for line in (self.base/'v1/test.cases.jsonl').read_text().splitlines()]
        self.assertTrue(all((c['width'], c['depth'], c['difficulty']) == (5, 6, 'fixed') for c in cases))

    def test_manifest_cannot_redefine_fixed_dimensions(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)/'data'
            shutil.copytree(self.base/'v1', data)
            path = data/'manifest.json'
            manifest = json.loads(path.read_text())
            manifest['design']['difficulties']['fixed']['width'] = [3, 3]
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, 'design differs'):
                evaluator.evaluate(data)

    def test_relabeling_does_not_migrate_a_candidate(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)/'data'
            shutil.copytree(self.base/'v1', data)
            path = data/'manifest.json'
            manifest = json.loads(path.read_text())
            manifest['version'] = 'v2'
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, 'Unsupported schema/semantics'):
                evaluator.evaluate(data)


if __name__ == '__main__':unittest.main()
