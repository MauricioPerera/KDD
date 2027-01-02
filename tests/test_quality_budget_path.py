"""Required controls in verify_quality.py must measure exactly the approved contract path."""
import json
import unittest

from tests import test_required_product_controls as fixtures


class BudgetPath(unittest.TestCase):
    def setUp(self):
        case = fixtures.RequiredProductControls()
        self.addCleanup(case.doCleanups)
        case.setUp()
        p = self.project = case.f
        self.text = p.contract.read_text(encoding='utf-8')
        self.contract = 'knowledge/contracts/app.md.md'
        case.entry['contract'] = self.contract
        p.policy['protected'].append(self.contract)
        p.write(self.contract, self.text)

    def test_double_suffix_measures_only_the_requested_contract_twice(self):
        p = self.project
        p.write('knowledge/contracts/app.md', self.text.replace('cyclomatic_max: 4', 'cyclomatic_max: 1'))
        p.freeze()
        result = p.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        rows = [json.loads(line.removeprefix('REQUIRED_CONTROL ')) for line in result.stdout.splitlines()
                if line.startswith('REQUIRED_CONTROL ')]
        self.assertEqual([row['iteration'] for row in rows], [1, 2])
        for row in rows:
            self.assertEqual(row['contracts_checked'], 1)
            self.assertEqual(row['measurements'][0]['contract'], self.contract)
            self.assertEqual(row['measurements'][0]['budget']['cyclomatic_max'], 4)

    def test_strict_contract_does_not_fall_back_to_its_passing_neighbor(self):
        p = self.project
        p.write(self.contract, self.text.replace('cyclomatic_max: 4', 'cyclomatic_max: 1'))
        p.freeze()
        result = p.rejected('BUDGET_CYCLOMATIC')
        self.assertIn(self.contract, result.stdout)

    def test_historical_measurement_api_still_receives_the_stem(self):
        # An old frozen runner appends .md itself. Preserve its finding, never retry a failure.
        p = self.project
        p.write('scripts/validate_budgets.py', '''from pathlib import Path

def measure_required(directory, root, stem):
    name = (Path(directory) / (stem + '.md')).relative_to(root).as_posix()
    assert name == 'knowledge/contracts/app.md.md'
    return {'schema_version': 1, 'status': 'FAIL', 'findings': [{'rule': 'HISTORICAL_BUDGET_LIMIT'}]}
''')
        p.freeze()
        p.rejected('HISTORICAL_BUDGET_LIMIT')


if __name__ == '__main__':
    unittest.main()
