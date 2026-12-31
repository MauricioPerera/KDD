"""verify_quality must reject incomplete mixed profiles before any receipt."""
from pathlib import Path
import tempfile
import unittest

from tests import test_quality_inventory_protection as protection
from tests import test_quality_legacy_inventory as support


class InventoryPrecheck(unittest.TestCase):
    def legacy(self):
        case = support.LegacyInventory()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.project.policy['protected'].remove(support.HELPER)
        return case.project, case.add_inventoried_contract()

    def assert_precheck(self, project, code):
        project.freeze()
        result = project.run_gate()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('REQUIRED_CONTROL ', result.stdout)
        self.assertNotIn('ORACLE_REVIEW ', result.stdout)
        self.assertNotIn('Traceback', result.stderr)
        self.assertIn(code, result.stdout + result.stderr)
        self.assertIn(support.HELPER, result.stdout + result.stderr)
        self.assertFalse((project.root / 'checks.txt').exists())

    def test_unprotected_review_helper_blocks_earlier_legacy_control(self):
        project, name = self.legacy()
        self.assertTrue((project.root / support.HELPER).exists())
        project.policy['oracle_reviews'] = [dict(project.entry, contract=name)]
        self.assert_precheck(project, 'ORACLE_POLICY')

    def test_absent_helper_blocks_every_control_even_if_only_the_last_uses_inventory(self):
        project, name = self.legacy()
        (project.root / support.HELPER).unlink()
        controls = project.policy['required_controls']
        controls.append(dict(controls[0], id='late', contract=name))
        project.policy['oracle_reviews'] = [project.entry]
        self.assert_precheck(project, 'CONTROL_POLICY')

    def test_editable_package_never_runs_before_policy_rejection(self):
        case = protection.QualityInventoryProtection()
        self.addCleanup(case.doCleanups)
        case.setUp()
        project = case.project
        del project.policy['required_controls']
        project.freeze()
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'executed'
            self.assertFalse(marker.resolve().is_relative_to(project.root.resolve()))
            package = 'tests/__init__.py'
            project.write(package, 'from pathlib import Path\nPath(' + repr(str(marker)) +
                          ").write_text('imported', encoding='utf-8')\n")
            project.rejected('ORACLE_POLICY')
            self.assertFalse(marker.exists())
            # Positive control: the same package does leave evidence when approved.
            project.policy['pm'].remove(package)
            project.policy['protected'].append(package)
            project.freeze()
            result = project.run_gate()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(marker.read_text(encoding='utf-8'), 'imported')


if __name__ == '__main__':
    unittest.main()
