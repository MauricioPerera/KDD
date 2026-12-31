"""Managed oracle admission and the actual validate.yml receipt check."""
import copy
import json
from pathlib import Path
import shutil
import sys
import textwrap
import unittest

from tests import test_ci_trusted_execution as fixtures

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import oracle_execution
import trusted_ci
from validate_contracts import parse_frontmatter


class ManagedContracts(unittest.TestCase):
    def test_all_migrated_commands_select_whole_inventoried_modules(self):
        names = ('ci-module-order', 'postinit-module-order', 'postinit-fixture-config',
                 'postinit-git-read-semantics', 'postinit-initialized-profile-copy',
                 'postinit-windows-concurrency', 'task-root-identity', 'validation-native-git-path',
                 'task-fixture-snapshot-read', 'task-perimeter-merge-read', 'task-perimeter-stage-batch')
        for name in names:
            with self.subTest(contract=name):
                path = ROOT / 'knowledge/contracts' / (name + '.md')
                meta, _ = parse_frontmatter(path.read_text(encoding='utf-8'))
                self.assertEqual(meta['test_runner'], 'python-unittest')
                self.assertIn('tests/__init__.py', meta.get('oracle_files', []))
                runner, _, files = oracle_execution._invocation(meta, ROOT)
                self.assertEqual(runner, 'python-unittest')
                self.assertIn(meta['tests'], files)
                self.assertTrue(set(files) <= set(meta['oracle_files']))
                if name == 'task-perimeter-stage-batch':
                    self.assertIn('tests/test_task_proof_batches.py', files)


class WorkflowReceipts(unittest.TestCase):
    def setUp(self):
        flow = (ROOT / '.github/workflows/validate.yml').read_text(encoding='utf-8')
        step = '      - name: Verify approved oracle execution evidence\n'
        self.assertTrue(step in flow, 'missing independent check of the pinned runtime')
        before, after = flow.split(step, 1)
        self.assertIn("- name: Run each contract's test_command", before)
        self.assertIn('- name: Report init command duration', after)
        header, body = after.split('\n      - ', 1)[0].split('        run: |\n', 1)
        self.assertIn("if: ${{ matrix.role != 'win_suite' }}", header)
        self.assertIn('shell: python -I {0}', header)
        self.assertNotIn('continue-on-error', header)
        f = self.fixture = fixtures.TrustedExecution('runTest')
        self.addCleanup(f.doCleanups)
        f.workspace()
        f.prepare()
        self.verifier = f.outer / 'verify.py'
        self.verifier.write_text(textwrap.dedent(body), encoding='utf-8')
        self.contract = f.repo / 'knowledge/contracts/feature.md'
        self.plain = self.contract.read_text(encoding='utf-8').replace(
            'python scripts/run_test_suite.py --start-directory tests',
            'python -m unittest tests.test_feature')
        self.managed = self.plain.replace('tests: tests/test_feature.py',
            "test_runner: python-unittest\noracle_files: ['tests/test_feature.py', 'tests/__init__.py']\n"
            "tests: tests/test_feature.py")
        (f.repo / 'tests/__init__.py').touch()
        self.report = f.outer / 'kdd-command-reports/evidence-run.json'

    def run_commands(self, managed):
        f = self.fixture
        if managed:
            for name in trusted_ci.MANAGED_RUNTIME_FILES:
                shutil.copyfile(ROOT / 'scripts' / name, f.repo / 'scripts' / name)
        self.contract.write_text(self.managed if managed else self.plain, encoding='utf-8')
        f.base = f.commit('Synthetic frozen runtime and baseline')
        bundle = f.bundle()
        self.env = dict(f.env, KDD_TRUSTED_BUNDLE=str(bundle), KDD_TRUSTED_RUNTIME_REF=f.base,
                        KDD_APPROVED_BASELINE_REF=f.base, KDD_CONTRACTS_DIR='knowledge/contracts',
                        RUNNER_TEMP=str(f.outer))
        result = f.execute(bundle, mode='commands', report=self.report)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(self.report.read_text(encoding='utf-8'))

    def verify(self):
        return self.fixture.run_command([sys.executable, '-I', str(self.verifier)], env=self.env)

    def test_exit_code_only_works_for_legacy_not_for_approved_managed_contract(self):
        self.run_commands(False)
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.contract.write_text(self.managed, encoding='utf-8')
        self.env['KDD_APPROVED_BASELINE_REF'] = self.fixture.commit('Require instrumented tests')
        self.contract.write_text(self.plain, encoding='utf-8')  # stale candidate must not win
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('feature.md', result.stdout + result.stderr)
        self.assertIn(self.fixture.base, result.stdout + result.stderr)

    def test_real_managed_receipt_and_corrupt_evidence(self):
        report = self.run_commands(True)
        for path in ('validate_contracts.py', 'oracle_execution.py', 'trusted_ci.py'):
            (self.fixture.repo / path).write_text('raise SystemExit(41)\n', encoding='utf-8')
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for change in ('runtime', 'missing', 'duplicate', 'wrong-command', 'runner', 'zero',
                       'files', 'skipped', 'count'):
            with self.subTest(change=change):
                data = copy.deepcopy(report)
                row = data['results'][0]
                if change == 'runtime':
                    data['trusted_runtime_ref'] = '0' * 40
                elif change == 'missing':
                    data['results'].clear()
                elif change == 'duplicate':
                    data['results'].append(row)
                elif change == 'wrong-command':
                    row['test_command'] = 'python -m unittest tests.other'
                elif change == 'runner':
                    row['runner'] = 'node-test'
                elif change == 'zero':
                    row['executed_tests'] = 0
                elif change == 'files':
                    row['runner_evidence']['files'] = {}
                elif change == 'skipped':
                    next(iter(row['runner_evidence']['files'].values()))['skipped'] = 1
                else:
                    row['executed_tests'] += 1
                self.report.write_text(json.dumps(data), encoding='utf-8')
                self.assertNotEqual(self.verify().returncode, 0)
        self.report.write_text(json.dumps(report), encoding='utf-8')
        shutil.copyfile(self.report, self.report.with_name('evidence-old.json'))
        self.assertNotEqual(self.verify().returncode, 0)
