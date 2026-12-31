"""verify_quality must apply approved binary attributes without Task evidence."""
import unittest

from tests import test_quality_inventory_bundles as support


class BinaryOracles(unittest.TestCase):
    def setUp(self):
        case = support.QualityInventoryBundles()
        self.addCleanup(case.doCleanups)
        case.setUp()
        p = self.project = case.project
        self.name = 'tests/fixture.bin'
        p.policy['protected'].extend([support.HELPER, self.name])
        p.policy['pm'].append('.gitattributes')
        p.write('.gitattributes', self.name + ' -text\n')
        text = p.contract.read_text(encoding='utf-8')
        p.write(p.entry['contract'], text.replace("'tests/__init__.py']", "'tests/__init__.py', 'tests/fixture.bin']"))
        self.assertIn(self.name, p.contract.read_text(encoding='utf-8'))
        self.fixture = p.root / self.name
        self.fixture.write_bytes(b'AA\r\n')

    def test_review_uses_approved_attributes_before_running_the_oracle(self):
        p = self.project
        del p.policy['required_controls']
        p.freeze()
        p.write('.gitattributes', self.name + ' text\n')
        self.fixture.write_bytes(b'AA\n')
        result = p.rejected('Protected file changed: ' + self.name)
        self.assertNotIn('ORACLE_REVIEW ', result.stdout)

    def test_control_rejects_an_index_only_binary_change(self):
        p = self.project
        del p.policy['oracle_reviews']
        p.freeze()
        self.fixture.write_bytes(b'AA\n')
        p.git('add', '--', self.name)
        self.fixture.write_bytes(b'AA\r\n')
        result = p.rejected('Protected index changed: ' + self.name)
        self.assertNotIn('REQUIRED_CONTROL ', result.stdout)

    def test_committed_change_cannot_be_hidden_by_restoring_index_and_checkout(self):
        p = self.project
        p.freeze()
        self.fixture.write_bytes(b'AA\n')
        p.git('commit', '-qm', 'Change binary content', '--', self.name)
        p.git('checkout', p.ref, '--', self.name)
        p.rejected('Protected file changed: ' + self.name + ' (committed HEAD)')

    def test_clean_binary_and_equivalent_text_keep_both_profiles(self):
        p = self.project
        p.write('tests/__init__.py', 'x = 1\n')
        p.freeze()
        p.write('tests/__init__.py', 'x = 1\r\n')
        result = p.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for marker in ('ORACLE_REVIEW ', 'REQUIRED_CONTROL '):
            self.assertEqual(result.stdout.count(marker), 2)


if __name__ == '__main__':
    unittest.main()
