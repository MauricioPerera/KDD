"""Reject a reparse point at the report entry, not just at its parents."""
import os
import stat
import unittest

from scripts import ci_timings
from tests import test_ci_timing_diagnostics as timing
from tests.test_fixture_preparation import directory_alias


class TimingEntry(unittest.TestCase):
    def test_redirected_evidence_entry_is_rejected(self):
        fixture = timing.TimingDiagnostics()
        self.addCleanup(fixture.doClassCleanups)
        fixture.setUpClass()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.document()  # The same inputs must export before redirection.
        fixture.output.unlink()
        entry = fixture.suite_dir / 'evidence-0.json'
        target = fixture.base / 'redirected'
        target.mkdir()
        entry.rename(target / entry.name)
        directory_alias(entry, target, fixture.base)
        self.addCleanup(entry.rmdir if os.name == 'nt' else entry.unlink)
        self.assertEqual(entry.resolve(strict=True), target.resolve(strict=True))
        if os.name == 'nt':
            info = entry.lstat()
            self.assertTrue(info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            self.assertEqual(info.st_reparse_tag, stat.IO_REPARSE_TAG_MOUNT_POINT)
            self.assertFalse(entry.is_symlink())
        else:
            self.assertTrue(entry.is_symlink())
        # Exit 2 alone could just mean "not a regular file" for a junction.
        with self.assertRaisesRegex(ValueError, '^redirected path$'):
            ci_timings._source(entry, 'suite', fixture.project, fixture.pin)
        result = fixture.export(write=False)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertFalse(fixture.output.exists())
