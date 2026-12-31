"""Regression checks for the CI evidence review's small open concerns."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests import test_ci_oracle_runtime as fixtures

ROOT = Path(__file__).resolve().parents[1]

def workflow_step(name):
    lines = (ROOT / '.github/workflows/validate.yml').read_text(encoding='utf-8').splitlines()
    marker = f'      - name: {name}'
    starts = [index for index, line in enumerate(lines) if line == marker]
    if len(starts) != 1:
        raise AssertionError(f'expected one active workflow step named {name!r}')
    start = starts[0]
    end = next((index for index in range(start + 1, len(lines)) if lines[index].startswith('      - ')), len(lines))
    return '\n'.join(lines[start:end])

class CIRuntimeReviewNits(unittest.TestCase):
    def test_active_yaml_binds_the_second_step_to_the_verified_receipt_digest(self):
        producer = workflow_step('Verify approved oracle execution evidence')
        consumer = workflow_step('Verify instrumented oracle launches')
        self.assertIn('id: oracle-evidence', producer)
        self.assertIn('KDD_ORACLE_LAUNCH_SHA256: ${{ steps.oracle-evidence.outputs.launch_sha256 }}', consumer)

    def test_unexpected_source_with_a_coherent_count_is_rejected_for_its_source(self):
        case = fixtures.WorkflowReceipts()
        self.addCleanup(case.doCleanups)
        case.setUp()
        report = case.run_commands(True)
        row = report['results'][0]
        extra = str(case.fixture.repo / 'tests/other.py')
        row['runner_evidence']['files'][extra] = dict(executed=1, skipped=0, ok=True)
        row['executed_tests'] += 1
        case.report.write_text(json.dumps(report), encoding='utf-8')
        result = case.fixture.run_command([sys.executable, '-I', str(case.verifier)], env=case.env)
        message = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, message)
        self.assertIn('missing, duplicate or unexpected oracle sources', message)

    def test_contract_test_step_disables_host_output_file_inherited_by_fixtures(self):
        step = workflow_step("Run each contract's test_command")
        self.assertIn("GITHUB_OUTPUT: ''", step)

    def test_positive_fixture_verification_cannot_append_to_host_output(self):
        with tempfile.TemporaryDirectory() as area:
            host_output = Path(area) / 'GITHUB_OUTPUT'
            host_output.write_text('host-owned\n', encoding='utf-8')
            with patch.dict(os.environ, {'GITHUB_OUTPUT': str(host_output)}):
                case = fixtures.WorkflowReceipts()
                self.addCleanup(case.doCleanups)
                case.setUp()
                case.fixture.env['GITHUB_OUTPUT'] = ''
                case.run_commands(True)
                result = case.verify()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(host_output.read_text(encoding='utf-8'), 'host-owned\n')

if __name__ == '__main__':
    unittest.main()
