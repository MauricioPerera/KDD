"""The approved inventory cannot delegate any oracle input to an editable path."""
import unittest

from tests import test_quality_inventory_bundles as fixtures


class QualityInventoryProtection(unittest.TestCase):
    def setUp(self):
        case = fixtures.QualityInventoryBundles()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.project = case.project
        self.project.policy['protected'].append(fixtures.HELPER)
        self.project.policy['protected'].remove('tests/__init__.py')
        self.project.policy['pm'].append('tests/__init__.py')

    def test_review_rejects_an_editable_package_before_the_oracle_runs(self):
        p = self.project
        del p.policy['required_controls']
        p.freeze()
        p.write('tests/__init__.py', "print('UNAPPROVED_PACKAGE_RAN')\n")
        rejected = p.rejected('ORACLE_POLICY')
        self.assertNotIn('UNAPPROVED_PACKAGE_RAN', rejected.stdout + rejected.stderr)

    def test_required_control_rejects_an_unprotected_inventory_even_without_drift(self):
        p = self.project
        del p.policy['oracle_reviews']
        p.freeze()
        p.rejected('CONTROL_POLICY')

    def test_non_python_inventory_members_must_be_protected_too(self):
        p = self.project
        p.policy['protected'].append(p.policy['pm'].pop())
        p.write('tests/sample.txt', 'example\n')
        p.policy['pm'].append('tests/sample.txt')
        original = p.contract.read_text(encoding='utf-8')
        p.write(p.entry['contract'], original.replace("'tests/__init__.py']", "'tests/__init__.py', 'tests/sample.txt']"))
        self.assertIn('tests/sample.txt', p.contract.read_text(encoding='utf-8'))
        p.freeze()
        p.rejected('CONTROL_POLICY')


if __name__ == '__main__':
    unittest.main()
