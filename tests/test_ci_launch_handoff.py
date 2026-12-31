"""Check validate.yml report rejection without relying on a stale launch receipt."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest

from tests import test_ci_invocation_receipt as support


class LaunchHandoff(unittest.TestCase):
    def setUp(self):
        check = self.check = support.InvocationReceipt()
        self.addCleanup(check.doCleanups)
        check.setUp()
        self.case = check.case
        self.report = self.case.run_commands(True)
        self.receipt = check.project.outer / 'kdd-oracle-launches.json'
        self.key = 'KDD_ORACLE_LAUNCH_SHA256'

    def verify(self, attempt):
        # Each step gets its own output file, never the enclosing job's output.
        output = self.check.project.outer / ('output-' + attempt)
        self.assertFalse(output.exists())
        output.touch()
        env = dict(self.case.env, GITHUB_OUTPUT=str(output))
        command = [sys.executable, '-I', '-X', 'utf8', str(self.case.verifier)]
        result = self.check.project.run_command(command, env=env)
        return result, output.read_text(encoding='utf-8').splitlines()

    def publish(self, attempt):
        result, outputs = self.verify(attempt)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = self.receipt.read_bytes()
        self.assertEqual(outputs, ['launch_sha256=' + hashlib.sha256(payload).hexdigest()])
        self.case.env[self.key] = outputs[0].split('=', 1)[1]
        self.check.verify_launch(True)
        return payload

    def test_successive_verified_reports_publish_fresh_receipts(self):
        expected = self.publish('first')
        self.receipt.write_bytes(b'not evidence')
        self.assertEqual(self.publish('second'), expected)

    def test_digest_binds_both_steps_even_if_launches_are_removed(self):
        workflow = (Path(__file__).resolve().parents[1] / '.github/workflows/validate.yml').read_text(encoding='utf-8')
        first, second = workflow.split('      - name: Verify instrumented oracle launches\n')
        self.assertIn('Verify approved oracle execution evidence\n        id: oracle-evidence\n', first)
        self.assertIn(self.key + ': ${{ steps.oracle-evidence.outputs.launch_sha256 }}',
                      second.split('        run: |', 1)[0])
        raw = self.publish('valid')
        data = json.loads(raw)
        self.assertEqual(data['managed'], 1)
        self.receipt.write_text(json.dumps(dict(data, managed=0, launches=[])), encoding='utf-8')
        self.assert_digest_rejected()
        self.receipt.write_bytes(raw)
        self.case.env[self.key] = ''
        self.assert_digest_rejected()

    def assert_digest_rejected(self):
        result = self.check.launch_step()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ORACLE_RUNTIME: invalid launch evidence: ', result.stderr)
        self.assertIn('launch receipt changed between steps', result.stderr)

    def test_bad_report_rejected_for_its_own_error_before_any_publication(self):
        self.publish('control')
        self.receipt.rename(self.receipt.with_name('control.json'))
        for error, diagnostic in (
                ('runtime', 'invalid command report'), ('missing', 'missing or duplicate results'),
                ('duplicate', 'missing or duplicate results'), ('wrong-command', 'expected one successful approved command'),
                ('runner', 'review and update KDD_TRUSTED_RUNTIME_REF'), ('files', 'missing, duplicate or unexpected oracle sources'),
                ('skipped', 'failed, omitted or empty oracle'), ('zero', 'inconsistent executed test count'),
                ('count', 'inconsistent executed test count'), ('stale', 'expected exactly one command report')):
            with self.subTest(error=error):
                self.assertFalse(self.receipt.exists())
                self.corrupt(error)
                result, outputs = self.verify(error)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('ORACLE_RUNTIME:', result.stderr)
                self.assertIn(diagnostic, result.stderr)
                self.assertFalse(self.receipt.exists())
                self.assertEqual(outputs, [])

    def corrupt(self, error):
        data = copy.deepcopy(self.report)
        row = data['results'][0]
        if error == 'runtime':
            data['trusted_runtime_ref'] = '0' * 40
        elif error == 'missing':
            data['results'].clear()
        elif error == 'duplicate':
            data['results'].append(row)
        elif error == 'wrong-command':
            row['test_command'] = 'python -m unittest tests.other'
        elif error == 'runner':
            row['runner'] = 'node-test'
        elif error == 'files':
            row['runner_evidence']['files'].clear()
        elif error == 'skipped':
            next(iter(row['runner_evidence']['files'].values()))['skipped'] = 1
        elif error == 'stale':
            self.case.report.with_name('evidence-old.json').write_text(json.dumps(data), encoding='utf-8')
        else:
            row['executed_tests'] = 0 if error == 'zero' else row['executed_tests'] + 1
        self.case.report.write_text(json.dumps(data), encoding='utf-8')


if __name__ == '__main__':
    unittest.main()
