"""Mixed quality profiles reject every unprotected inventory before receipts."""
import unittest

from tests import test_quality_inventory_protection as protection


class InventoryMembership(unittest.TestCase):
    def setUp(self):
        case = self.case = protection.QualityInventoryProtection()
        self.addCleanup(case.doCleanups)
        case.setUp()
        project = self.project = case.project
        control_contract = project.entry['contract']
        control_text = (project.root / control_contract).read_text(encoding='utf-8')
        inventory_line = "oracle_files: ['tests/test_app.py', 'tests/__init__.py']\n"
        self.assertIn(inventory_line, control_text)
        project.write(control_contract, control_text.replace(inventory_line, ''))
        review_contract = 'knowledge/contracts/inventory-review.md'
        project.write(review_contract, control_text)
        project.policy['protected'].append(review_contract)
        project.policy['oracle_reviews'] = [dict(project.entry, contract=review_contract)]

    def test_unprotected_late_inventory_blocks_earlier_legacy_control(self):
        project = self.project
        project.freeze()
        result = project.run_gate()
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn('ORACLE_POLICY', output)
        self.assertNotIn('REQUIRED_CONTROL ', result.stdout)
        self.assertNotIn('ORACLE_REVIEW ', result.stdout)
        self.assertNotIn('Traceback', result.stderr)
        self.assertFalse((project.root / 'checks.txt').exists())


if __name__ == '__main__':
    unittest.main()
