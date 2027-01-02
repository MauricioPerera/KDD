"""Exercise actual argument selection in validate.yml and validate_test_commands.py."""
import copy
import json
from pathlib import Path
import sys
import textwrap
import unittest

from tests import test_ci_command_sources as support


ROOT = Path(__file__).resolve().parents[1]


class InvocationReceipt(unittest.TestCase):
    def setUp(self):
        check = self.check = support.CommandSources()
        self.addCleanup(check.doCleanups)
        check.setUp()
        self.case, self.project = check.case, check.project

    def test_filter_in_command_after_selection_cannot_hide_a_class(self):
        case, p = self.case, self.project
        (p.repo / 'tests/second.py').write_text(
            'import unittest\n'
            'class Selected(unittest.TestCase):\n'
            '    def test_first(self): self.assertEqual(1, 1)\n'
            'class Omitted(unittest.TestCase):\n'
            '    def test_second(self): self.assertEqual(2, 2)\n', encoding='utf-8')
        case.managed = case.managed.replace("'tests/__init__.py']", "'tests/__init__.py', 'tests/second.py']").replace(
            'unittest tests.test_feature', 'unittest tests.test_feature tests.second')
        full = case.run_commands(True)['results'][0]
        self.assertEqual(full['executed_tests'], 3)
        # Freeze a different producer. Its selector, command string and source set
        # are unchanged. Only the arguments built for the subprocess are narrowed.
        with (p.repo / 'scripts/oracle_execution.py').open('a', encoding='utf-8') as stream:
            stream.write('\n_build = _command\n'
                         'def _command(*args, **kwargs):\n'
                         '    argv = _build(*args, **kwargs)\n'
                         '    argv[-1] += ".Selected"\n'
                         '    return argv\n')
        p.base = p.commit('Pinned runtime narrows the launch after selection')
        case.report.rename(p.outer / 'full.json')
        Path(case.env['KDD_TRUSTED_BUNDLE']).rename(p.outer / 'full-bundle')
        bundle = p.bundle()
        case.env.update(KDD_TRUSTED_BUNDLE=str(bundle), KDD_TRUSTED_RUNTIME_REF=p.base,
                        KDD_APPROVED_BASELINE_REF=p.base)
        proc = p.execute(bundle, mode='commands', report=case.report)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        row = json.loads(case.report.read_text(encoding='utf-8'))['results'][0]
        self.assertEqual(row['test_command'], full['test_command'])
        self.assertEqual(row['executed_tests'], 2)
        self.assertEqual(set(row['runner_evidence']['files']), set(full['runner_evidence']['files']))
        self.assertTrue(all(item['executed'] == 1 for item in row['runner_evidence']['files'].values()))
        self.check.verify(False)
        self.assertEqual(row['instrumented_argv'][-1], 'tests.second.Selected')
        self.assertEqual(row['runner_evidence']['suite_args'], ['tests.test_feature', 'tests.second.Selected'])

    def test_no_historical_or_fabricated_recorder_selection(self):
        report = self.case.run_commands(True)
        for value in (None, [], ['tests.test_feature.Feature'], ['--record-ids', 'tests.test_feature']):
            with self.subTest(selection=value):
                data = copy.deepcopy(report)
                evidence = data['results'][0]['runner_evidence']
                if value is None:
                    evidence.pop('suite_args', None)
                else:
                    evidence['suite_args'] = value
                self.case.report.write_text(json.dumps(data), encoding='utf-8')
                self.check.verify(False)

    def test_missing_launch_vector_cannot_be_reconstructed_from_the_contract(self):
        report = self.case.run_commands(True)
        report['results'][0].pop('instrumented_argv', None)
        self.case.report.write_text(json.dumps(report), encoding='utf-8')
        self.check.verify(False)

    def launch_step(self):
        workflow = (ROOT / '.github/workflows/validate.yml').read_text(encoding='utf-8')
        step = '      - name: Verify instrumented oracle launches\n'
        self.assertEqual(workflow.count(step), 1)
        before, after = workflow.split(step)
        self.assertIn('Verify approved oracle execution evidence', before)
        self.assertIn('Report init command duration', after)
        header, body = after.split('\n      - ', 1)[0].split('        run: |\n', 1)
        self.assertIn("if: ${{ matrix.role != 'win_suite' }}", header)
        self.assertIn('shell: python -I {0}', header)
        self.assertNotIn('continue-on-error', header)
        step_file = self.project.outer / 'launch.py'
        step_file.write_text(textwrap.dedent(body), encoding='utf-8')
        return self.project.run_command([sys.executable, '-I', str(step_file)], env=self.case.env)

    def verify_launch(self, success):
        result = self.launch_step()
        message = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, success, message)
        self.assertIn('Verified instrumented oracle launches:' if success else 'ORACLE_RUNTIME:', message)

    def test_launch_must_include_the_whole_instrumented_command(self):
        report = self.case.run_commands(True)
        row = report['results'][0]
        self.assertEqual(row['instrumented_argv'][-1], 'tests.test_feature')
        self.assertEqual(row['runner_evidence']['suite_args'], ['tests.test_feature'])
        self.verify_launch(False)  # no verified source evidence yet
        self.check.verify(True)
        self.verify_launch(True)
        receipt = self.project.outer / 'kdd-oracle-launches.json'
        valid = json.loads(receipt.read_text(encoding='utf-8'))
        argv = row['instrumented_argv']
        self.assertEqual(valid['launches'][0]['argv'], argv)
        for wrong in (None, [], ' '.join(argv), argv[:-1], argv + argv[-1:],
                      argv[:-1] + ['tests.test_feature.Feature'], argv[:5] + ['other.py'] + argv[6:],
                      argv[:1] + ['-v'] + argv[1:]):
            with self.subTest(wrong=wrong):
                altered = copy.deepcopy(valid)
                altered['launches'][0]['argv'] = wrong
                receipt.write_text(json.dumps(altered), encoding='utf-8')
                self.verify_launch(False)

    def test_no_managed_launch_for_an_unmanaged_contract(self):
        self.case.run_commands(False)
        self.check.verify(True)
        self.verify_launch(True)

    def test_node_launch_does_not_accept_a_filter_or_reordered_files(self):
        case, p = self.case, self.project
        names = ['tests/first.mjs', 'tests/second.mjs']
        for name in names:
            (p.repo / name).write_text("import test from 'node:test';\ntest('example', () => {});\n", encoding='utf-8')
        case.managed = case.managed.replace('python -m unittest tests.test_feature',
            'node --test ' + ' '.join(names)).replace('python-unittest', 'node-test').replace(
            'tests/test_feature.py', names[0]).replace("'tests/__init__.py']", "'tests/__init__.py', 'tests/second.mjs']")
        data = case.run_commands(True)
        row = data['results'][0]
        self.assertEqual(row['executed_tests'], 2)
        self.check.verify(True)
        self.verify_launch(True)
        receipt = p.outer / 'kdd-oracle-launches.json'
        prefix = row['instrumented_argv'][:-2]
        for index, args in enumerate((['--test-name-pattern=example', *names], list(reversed(names)), names[:1])):
            with self.subTest(args=args):
                receipt.rename(p.outer / ('previous-%d.json' % index))
                row['instrumented_argv'] = prefix + args
                case.report.write_text(json.dumps(data), encoding='utf-8')
                self.check.verify(True)  # the file counts still match
                self.verify_launch(False)


if __name__ == '__main__':
    unittest.main()
