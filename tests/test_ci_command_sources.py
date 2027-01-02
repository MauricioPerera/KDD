"""In validate.yml the approved command must determine every oracle source."""
import json
from pathlib import Path
import shutil
import sys
import unittest

from tests import test_ci_oracle_runtime as fixtures


class CommandSources(unittest.TestCase):
    def setUp(self):
        case = self.case = fixtures.WorkflowReceipts()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.project = case.fixture

    def verify(self, accepted):
        result = self.project.run_command([sys.executable, '-I', '-X', 'utf8', str(self.case.verifier)],
                                          env=self.case.env)
        message = result.stdout + result.stderr
        if accepted:
            self.assertEqual(result.returncode, 0, message)
        else:
            self.assertNotEqual(result.returncode, 0, message)
            self.assertIn('ORACLE_RUNTIME:', message)

    def test_real_two_module_command_requires_both_files(self):
        case, p = self.case, self.project
        shutil.copyfile(p.repo / 'tests/test_feature.py', p.repo / 'tests/second.py')
        original = case.managed
        case.managed = original.replace("'tests/__init__.py']", "'tests/__init__.py', 'tests/second.py']").replace(
            'unittest tests.test_feature', 'unittest tests.test_feature tests/second.py')
        row = case.run_commands(True)['results'][0]
        self.assertEqual(len(row['runner_evidence']['files']), 2)
        self.verify(True)

        # Reproduce an old producer that records the full command but runs only the primary.
        with (p.repo / 'scripts/oracle_execution.py').open('a', encoding='utf-8') as stream:
            stream.write("\n_select = _invocation\n"
                         "def _invocation(metadata, root):\n"
                         "    runner, names, files = _select(metadata, root)\n"
                         "    return runner, names[:1], files[:1]\n")
        p.base = p.commit('Synthetic historical selector that omits a module')
        case.report.rename(p.outer / 'complete.json')
        Path(case.env['KDD_TRUSTED_BUNDLE']).rename(p.outer / 'complete-runtime')
        bundle = p.bundle()
        case.env.update(KDD_TRUSTED_BUNDLE=str(bundle), KDD_TRUSTED_RUNTIME_REF=p.base,
                        KDD_APPROVED_BASELINE_REF=p.base)
        result = p.execute(bundle, mode='commands', report=case.report)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        partial = json.loads(case.report.read_text(encoding='utf-8'))['results'][0]
        self.assertEqual(partial['test_command'], row['test_command'])
        self.assertEqual(len(partial['runner_evidence']['files']), 1)
        case.contract.write_text(original, encoding='utf-8')  # do not take the command from the checkout
        self.verify(False)

    def test_node_receipt_needs_every_command_file_but_not_an_inventory_helper(self):
        case, p = self.case, self.project
        # Synthetic Node receipt exercises the verifier, without launching Node.
        data = case.run_commands(True)
        row = data['results'][0]
        paths = ['tests/first.mjs', 'tests/second.mjs']
        for path in paths:
            (p.repo / path).write_text('// fixture\n', encoding='utf-8')
        command = 'node --test ' + ' '.join(paths)
        node = case.managed.replace('python -m unittest tests.test_feature', command)
        node = node.replace('python-unittest', 'node-test').replace('tests/test_feature.py', paths[0])
        node = node.replace("'tests/__init__.py']", "'tests/__init__.py', 'tests/second.mjs']")
        case.contract.write_text(node, encoding='utf-8')
        case.env['KDD_APPROVED_BASELINE_REF'] = p.commit('Explicit Node sources')
        files = {str(p.repo / name): dict(executed=1, skipped=0, ok=True) for name in paths}
        row.update(runner='node-test', test_command=command, executed_tests=2, runner_evidence=dict(files=files))
        case.report.write_text(json.dumps(data), encoding='utf-8')
        self.verify(True)
        files.pop(str(p.repo / paths[1]))
        row['executed_tests'] = 1
        case.report.write_text(json.dumps(data), encoding='utf-8')
        self.verify(False)

    def test_duplicate_source_cannot_hide_a_skipped_result(self):
        report = self.case.run_commands(True)
        self.verify(True)
        files = report['results'][0]['runner_evidence']['files']
        source = next(iter(files))
        earlier = json.dumps(source) + ': {"executed": 0, "skipped": 1, "ok": true}, '
        encoded = json.dumps(report).replace(json.dumps(files), '{' + earlier + json.dumps(files)[1:])
        self.assertIn(earlier, encoded)
        self.assertEqual(json.loads(encoded), report)
        self.case.report.write_text(encoded, encoding='utf-8')
        self.verify(False)


if __name__ == '__main__':
    unittest.main()
