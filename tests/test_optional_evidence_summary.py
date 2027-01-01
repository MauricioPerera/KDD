from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import optional_evidence as optional  # noqa: E402


class OptionalEvidenceSummaryTests(unittest.TestCase):
    def _row(self, outcome, required=False):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'findings.json').write_text(
                '{"documentType":"kdd-compliance.findings","schemaVersion":"1.0",'
                '"scanId":"example_compliance_sample","findings":[]}', encoding='utf-8')
            env = {'KDD_COMPLIANCE_SCAN_DIR': directory,
                   'KDD_COMPLIANCE_OUTCOME': outcome}
            needed = {'compliance'} if required else set()
            return optional.evaluate_layers(['compliance'], needed, env, summary=True)[0]

    def test_optional_example_is_skip_when_validator_was_skipped(self):
        row = self._row('skipped')
        self.assertEqual(row['status'], 'SKIP')
        self.assertEqual(row['reason'], 'example scan is not project evidence')

    def test_required_example_still_fails_when_validator_was_skipped(self):
        self.assertEqual(self._row('skipped', required=True)['status'], 'FAIL')

    def test_failed_validator_does_not_become_skip_for_example(self):
        self.assertEqual(self._row('failure')['status'], 'FAIL')


if __name__ == '__main__':
    unittest.main()
