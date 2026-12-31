"""Explicit budget selectors must measure exactly the requested contract."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from tests import test_mutation_control_evidence as fixture
import run_profile
import validate_budgets as budgets

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = 'knowledge/contracts/app.md'


class BudgetSelector(unittest.TestCase):
    def setUp(self):
        self.root, self.contract, _ = fixture.MutationControls.project(self)
        self.directory = self.contract.parent

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / 'scripts/validate_budgets.py'), *args],
                              cwd=self.root, capture_output=True, text=True, encoding='utf-8', timeout=30)

    def strict(self, selector):
        steps = run_profile.build_profile('strict', budget_contract=selector, approved_ref='1' * 40)
        command = dict(steps)['budgets']
        self.assertEqual(command[1], 'scripts/validate_budgets.py')
        result = self.cli(*command[2:])
        self.assertIn('--required', command, result.stdout)
        return result.returncode, json.loads(result.stdout)

    def test_documented_path_and_name_both_detect_an_actual_overrun(self):
        source = self.contract.read_text(encoding='utf-8')
        self.contract.write_text(source.replace('cyclomatic_max: 4', 'cyclomatic_max: 1'), encoding='utf-8')
        for selector in ('app', 'app.md', CONTRACT, CONTRACT.replace('/', '\\'), str(self.contract)):
            with self.subTest(selector=selector):
                findings = budgets.validate_directory(self.directory, self.root, selector)
                self.assertEqual([item.rule for item in findings], ['BUDGET_CYCLOMATIC'])
                report = budgets.measure_required(self.directory, self.root, selector)
                self.assertEqual(report['contracts_checked'], 1)
                self.assertEqual(report['functions_measured'], 1)
                self.assertEqual(report['findings'][0]['rule'], 'BUDGET_CYCLOMATIC')
        result = self.cli('--contract', CONTRACT)
        self.assertEqual(result.returncode, 1)
        self.assertIn('BUDGET_CYCLOMATIC', result.stdout)
        code, report = self.strict(CONTRACT)
        self.assertEqual(code, 1)
        self.assertEqual(report['measurements'][0]['contract'], CONTRACT)

    def test_not_found_or_foreign_path_never_selects_a_same_named_file(self):
        for selector in ('', 'missing', 'other/app.md', 'other/../knowledge/contracts/app.md',
                         'knowledge/contracts/TEMPLATE-app.md'):
            with self.subTest(selector=selector):
                result = self.cli('--contract', selector)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('BUDGET_COVERAGE', result.stdout)
                report = budgets.measure_required(self.directory, self.root, selector)
                self.assertEqual(report['contracts_checked'], 0)
                self.assertEqual(report['status'], 'FAIL')

    def test_strict_pass_requires_positive_coverage_of_one_target(self):
        (self.directory / 'other.md').write_text('not a contract', encoding='utf-8')
        code, report = self.strict(CONTRACT)
        self.assertEqual(code, 0, report)
        self.assertEqual((report['contracts_checked'], report['functions_measured']), (1, 1))
        (self.root / 'src/app.py').write_text('VALUE = 1\n', encoding='utf-8')
        code, report = self.strict(CONTRACT)
        self.assertEqual(code, 1)
        self.assertEqual(report['findings'][0]['rule'], 'BUDGET_COVERAGE')

    def test_validate_specs_is_measured_and_inside_its_declared_budget(self):
        report = budgets.measure_required(ROOT / 'knowledge/contracts', ROOT,
                                          'knowledge/contracts/validate-specs.md')
        self.assertEqual(report['contracts_checked'], 1)
        row = report['measurements'][0]
        self.assertEqual(row['target'], 'scripts/validate_specs.py')
        values = {fn['name']: fn['metrics']['cyclomatic_max'] for fn in row['functions']}
        self.assertLessEqual(values['validate_file'], 10)
        self.assertEqual(report['status'], 'PASS', report['findings'])
