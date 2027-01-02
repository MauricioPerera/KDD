"""Approved inventory in both isolated verify_quality runners, with real Git."""
import hashlib
import json
import shutil
import unittest

from tests import test_required_product_controls as fixtures


HELPER = 'scripts/oracle_inventory.py'


class QualityInventoryBundles(unittest.TestCase):
    def setUp(self):
        controls = fixtures.RequiredProductControls()
        self.addCleanup(controls.doCleanups)
        controls.setUp()
        self.project = controls.f
        self.project.policy['oracle_reviews'] = [self.project.entry]
        shutil.copyfile(fixtures.ASSURANCE / HELPER, self.project.root / HELPER)
        text = self.project.contract.read_text(encoding='utf-8')
        self.project.write(self.project.entry['contract'], text.replace(
            'tests: tests/test_app.py',
            "test_runner: python-unittest\n"
            "oracle_files: ['tests/test_app.py', 'tests/__init__.py']\n"
            "tests: tests/test_app.py"))
        self.assertIn('oracle_files:', self.project.contract.read_text(encoding='utf-8'))

    def test_review_can_run_on_its_own_with_approved_inventory(self):
        del self.project.policy['required_controls']
        self.project.policy['protected'].append(HELPER)
        self.project.freeze()
        result = self.project.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.count('ORACLE_REVIEW '), 2)

    def test_both_passes_use_the_approved_module_and_record_its_identity(self):
        self.project.policy['protected'].append(HELPER)
        self.project.freeze()
        expected = hashlib.sha256((self.project.root / HELPER).read_bytes()).hexdigest()
        result = self.project.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for prefix in ('REQUIRED_CONTROL ', 'ORACLE_REVIEW '):
            rows = [json.loads(line[len(prefix):]) for line in result.stdout.splitlines()
                    if line.startswith(prefix)]
            self.assertEqual([row['iteration'] for row in rows], [1, 2])
            for row in rows:
                self.assertEqual(row['status'], 'PASS')
                self.assertEqual(row['approved_ref'], self.project.ref)
                if prefix == 'REQUIRED_CONTROL ':
                    self.assertEqual(row['runner_sha256']['oracle_inventory.py'], expected)
                    self.assertEqual(row['functions_measured'], 1)

    def test_helper_in_checkout_but_not_protected_is_not_a_fallback(self):
        self.project.freeze()
        for profile in ('CONTROL_', 'ORACLE_'):
            with self.subTest(profile=profile):
                if profile == 'ORACLE_':
                    del self.project.policy['required_controls']
                    self.project.freeze()
                self.project.rejected(profile)
