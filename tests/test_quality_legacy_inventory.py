"""verify_quality must not impose a new inventory API on historical profiles."""
import unittest

from tests import test_required_product_controls as fixtures


HELPER = 'scripts/oracle_inventory.py'
LEGACY = 'def inventory_paths(metadata):\n    return metadata["oracle_files"]\n'


class LegacyInventory(unittest.TestCase):
    def setUp(self):
        controls = fixtures.RequiredProductControls()
        self.addCleanup(controls.doCleanups)
        controls.setUp()
        p = self.project = controls.f
        p.policy['protected'].append(HELPER)
        p.write(HELPER, LEGACY)
        self.legacy = p.contract.read_text(encoding='utf-8')
        self.assertNotIn('oracle_files:', self.legacy)

    def assert_profiles(self, *markers):
        p = self.project
        p.freeze()
        result = p.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for marker in markers:
            self.assertEqual(result.stdout.count(marker + ' '), 2, result.stdout)
        self.assertEqual((p.root / 'checks.txt').read_text().splitlines(), ['check'] * 4)

    def test_control_accepts_protected_legacy_helper_without_inventory(self):
        self.assert_profiles('REQUIRED_CONTROL')

    def test_review_does_not_import_unused_helper_or_parse_markdown_as_metadata(self):
        p = self.project
        del p.policy['required_controls']
        p.policy['oracle_reviews'] = [p.entry]
        p.write(HELPER, "raise RuntimeError('unused inventory helper was imported')\n")
        p.write(p.entry['contract'], self.legacy + "\nExample only:\noracle_files: ['not-a-file']\n")
        self.assert_profiles('ORACLE_REVIEW')

    def test_unreferenced_inventoried_contract_is_not_a_profile_requirement(self):
        p = self.project
        p.policy['oracle_reviews'] = [p.entry]
        self.add_inventoried_contract()
        self.assert_profiles('REQUIRED_CONTROL', 'ORACLE_REVIEW')

    def add_inventoried_contract(self):
        p = self.project
        name = 'knowledge/contracts/another.md'
        p.write(name, self.legacy.replace('tests: tests/test_app.py',
            "oracle_files: ['tests/test_app.py', 'tests/__init__.py']\ntests: tests/test_app.py"))
        p.policy['protected'].append(name)
        return name

    def assert_inventory_required(self):
        p = self.project
        p.freeze()
        result = p.rejected('Approved inventory helper cannot determine binary attributes')
        self.assertNotIn('REQUIRED_CONTROL ', result.stdout)
        self.assertNotIn('ORACLE_REVIEW ', result.stdout)

    def test_review_inventory_requires_binary_support_even_with_a_legacy_control(self):
        p = self.project
        p.policy['oracle_reviews'] = [dict(p.entry, contract=self.add_inventoried_contract())]
        self.assert_inventory_required()

    def test_later_inventory_in_controls_requires_binary_support_before_review(self):
        p = self.project
        p.policy['oracle_reviews'] = [p.entry]
        controls = p.policy['required_controls']
        controls.append(dict(controls[0], id='another', contract=self.add_inventoried_contract()))
        self.assert_inventory_required()


if __name__ == '__main__':
    unittest.main()
