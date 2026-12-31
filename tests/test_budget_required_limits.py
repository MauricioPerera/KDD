"""Selectors preserve explicit directory identity and required limits are nonempty."""
import json
import unittest

from tests import test_budget_selector as fixtures


class BudgetRequiredLimits(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.BudgetSelector()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_explicit_current_directory_is_not_an_implicit_contract_name(self):
        case = self.case
        for selector in ('./app.md', '.\\app.md', './app'):
            with self.subTest(selector=selector):
                result = case.cli('--contract', selector)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn('BUDGET_COVERAGE', result.stdout)
                code, report = case.strict(selector)
                self.assertEqual((code, report['contracts_checked']), (1, 0))
        for selector in ('app.md', './' + fixtures.CONTRACT):
            code, report = case.strict(selector)
            self.assertEqual((code, report['functions_measured']), (0, 1), report)

    def test_comment_only_limits_cannot_meet_required_coverage(self):
        case = self.case
        content = case.contract.read_text(encoding='utf-8')
        limits = '  cyclomatic_max: 4\n  nesting_max: 3'
        self.assertIn(limits, content)
        case.contract.write_text(content.replace(limits, '  # limits pending'), encoding='utf-8')
        result = case.cli('--required', '--contract', fixtures.CONTRACT)
        report = json.loads(result.stdout)
        self.assertEqual((result.returncode, report['status']), (1, 'FAIL'), report)
        self.assertEqual(report['findings'][0]['rule'], 'BUDGET_CONTRACT')
        self.assertEqual(report['functions_measured'], 0)


if __name__ == '__main__':
    unittest.main()
