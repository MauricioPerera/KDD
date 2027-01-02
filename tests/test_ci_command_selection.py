"""An approved module is not a class filter, even with identical file coverage in validate.yml."""
import copy
import json
from pathlib import Path
import unittest

from tests import test_ci_command_sources as support


class CommandSelection(unittest.TestCase):
    def setUp(self):
        check = self.check = support.CommandSources()
        self.addCleanup(check.doCleanups)
        check.setUp()
        self.case = check.case

    def test_selection_must_not_narrow_a_module_to_one_class_in_the_same_file(self):
        case, p = self.case, self.check.project
        (p.repo / 'tests/second.py').write_text(
            'import unittest\n'
            'class Selected(unittest.TestCase):\n'
            '    def test_one(self): self.assertEqual(1 + 1, 2)\n'
            'class Omitted(unittest.TestCase):\n'
            '    def test_two(self): self.assertEqual(2 + 2, 4)\n', encoding='utf-8')
        case.managed = case.managed.replace("'tests/__init__.py']", "'tests/__init__.py', 'tests/second.py']").replace(
            'unittest tests.test_feature', 'unittest tests.test_feature tests.second')
        full = case.run_commands(True)['results'][0]
        self.assertEqual(full['executed_tests'], 3)
        self.check.verify(True)

        # The frozen fixture still returns BOTH files. Only the argv is truncated.
        with (p.repo / 'scripts/oracle_execution.py').open('a', encoding='utf-8') as stream:
            stream.write('\n_select = _invocation\n'
                         'def _invocation(metadata, root):\n'
                         '    runner, names, files = _select(metadata, root)\n'
                         '    return runner, [names[0], names[1] + ".Selected"], files\n')
        p.base = p.commit('Simulate a runtime with a narrower unittest selector')
        case.report.rename(p.outer / 'full.json')
        Path(case.env['KDD_TRUSTED_BUNDLE']).rename(p.outer / 'full-runtime')
        bundle = p.bundle()
        case.env.update(KDD_TRUSTED_BUNDLE=str(bundle), KDD_TRUSTED_RUNTIME_REF=p.base,
                        KDD_APPROVED_BASELINE_REF=p.base)
        result = p.execute(bundle, mode='commands', report=case.report)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        partial = json.loads(case.report.read_text(encoding='utf-8'))['results'][0]
        self.assertEqual(partial['test_command'], full['test_command'])
        self.assertEqual(partial['executed_tests'], 2)
        self.assertEqual(set(partial['runner_evidence']['files']), set(full['runner_evidence']['files']))
        self.assertTrue(all(item['executed'] == 1 for item in partial['runner_evidence']['files'].values()))
        self.check.verify(False)

    def test_report_integer_fields_do_not_accept_equal_booleans_or_floats(self):
        report = self.case.run_commands(True)
        self.check.verify(True)
        for field, value in [('version', 1), ('contracts', 1), ('exit_code', 0)]:
            for wrong in (bool(value), float(value)):
                with self.subTest(field=field, wrong=wrong):
                    changed = copy.deepcopy(report)
                    row = changed['results'][0] if field == 'exit_code' else changed
                    self.assertEqual(row[field], wrong)
                    row[field] = wrong
                    self.case.report.write_text(json.dumps(changed), encoding='utf-8')
                    self.check.verify(False)


if __name__ == '__main__':
    unittest.main()
