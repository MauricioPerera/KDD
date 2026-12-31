"""Independently validate the approved runtime's evidence and Git boundary."""
import json
import os
from pathlib import Path
import shutil
import sys
import unittest

from tests import test_ci_oracle_runtime as fixtures


class EvidencePerimeter(unittest.TestCase):
    def setUp(self):
        case = self.case = fixtures.WorkflowReceipts()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.project = case.fixture

    def verify(self, allowed):
        proc = self.project.run_command([sys.executable, '-I', '-X', 'utf8', str(self.case.verifier)],
                                        env=self.case.env)
        message = proc.stdout + proc.stderr
        if allowed:
            self.assertEqual(proc.returncode, 0, message)
        else:
            self.assertNotEqual(proc.returncode, 0, message)
            self.assertIn('ORACLE_RUNTIME:', message)

    def test_no_unselected_receipt_may_hide_a_skip_or_a_failure(self):
        report = self.case.run_commands(True)
        self.verify(True)
        row = report['results'][0]
        source = str(self.project.repo / 'tests/other.py')
        for executed, skipped, success in [(0, 1, True), (1, 0, False), (1, 0, True)]:
            with self.subTest(executed=executed, skipped=skipped, success=success):
                row['runner_evidence']['files'][source] = dict(executed=executed, skipped=skipped, ok=success)
                self.case.report.write_text(json.dumps(report), encoding='utf-8')
                self.verify(False)

    def test_git_must_come_from_outside_the_checkout(self):
        case = self.case
        case.run_commands(True)
        repo = self.project.repo
        decoy = repo / ('git.exe' if os.name == 'nt' else 'git')
        decoy.write_bytes(b'#!/bin/sh\nexit 91\n')
        decoy.chmod(0o755)
        case.env['PATH'] = str(repo) + os.pathsep + case.env['PATH']
        self.verify(True)
        case.env['PATH'] = str(repo)
        self.verify(False)

    def test_real_report_dir_does_not_reuse_prior_evidence(self):
        case, project = self.case, self.project
        case.run_commands(True)
        directory = case.report.parent
        case.report.rename(project.outer / 'reference.json')
        command = [sys.executable, '-I', str(Path(case.env['KDD_TRUSTED_BUNDLE']) / 'trusted_ci.py'),
                   'commands', '--repo-root', str(project.repo), '--workers', '1',
                   '--contracts-dir', 'knowledge/contracts', '--report-dir', str(directory)]
        for count in (1, 2):
            result = project.run_command(command)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            reports = list(directory.glob('evidence-*.json'))
            self.assertEqual(len(reports), count)
            for report in reports:
                self.assertRegex(report.name, r'^evidence-[0-9a-f]{32}\.json$')
            self.verify(count == 1)

    def test_legacy_selection_missing_the_windows_companion_is_insufficient_on_windows(self):
        case, project = self.case, self.project
        for name in fixtures.trusted_ci.MANAGED_RUNTIME_FILES:
            shutil.copyfile(fixtures.ROOT / 'scripts' / name, project.repo / 'scripts' / name)
        # Synthetic frozen runtime predating support for windows_oracle.
        with (project.repo / 'scripts/oracle_execution.py').open('a', encoding='utf-8') as stream:
            stream.write("\n_select = _invocation\n"
                         "def _invocation(metadata, root):\n"
                         "    metadata = dict(metadata)\n"
                         "    metadata.pop('windows_oracle', None)\n"
                         "    return _select(metadata, root)\n")
        native = 'tests/native.py'
        (project.repo / native).write_text('# companion\n', encoding='utf-8')
        contract = case.managed.replace("'tests/__init__.py']",
                                        "'tests/__init__.py', 'tests/native.py']\nwindows_oracle: tests/native.py")
        self.assertIn('windows_oracle:', contract)
        case.contract.write_text(contract, encoding='utf-8')
        project.base = project.commit('Synthetic historical selector and approved companion')
        bundle = project.bundle()
        case.env = dict(project.env, KDD_TRUSTED_BUNDLE=str(bundle), KDD_TRUSTED_RUNTIME_REF=project.base,
                        KDD_APPROVED_BASELINE_REF=project.base, KDD_CONTRACTS_DIR='knowledge/contracts',
                        RUNNER_TEMP=str(project.outer))
        result = project.execute(bundle, mode='commands', report=case.report)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        row = json.loads(case.report.read_text(encoding='utf-8'))['results'][0]
        self.assertNotIn(str(project.repo / native), row['runner_evidence']['files'])
        case.contract.write_text(case.managed, encoding='utf-8')  # never infer the requirement from here
        self.verify(sys.platform != 'win32')


if __name__ == '__main__':
    unittest.main()
