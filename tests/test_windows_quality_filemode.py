"""Measure a hidden mode difference without relying on POSIX chmod support."""
import stat
import unittest

from tests import test_quality_approval_perimeter as perimeter


class QualityFileMode(unittest.TestCase):
    def test_hidden_executable_index_mode_respects_filemode(self):
        fixture = perimeter.QualityPerimeter()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        project = fixture.project
        git = project.git
        name = fixture.outside.name
        # Reverse the POSIX discrepancy: the approved Git object is executable,
        # while the ordinary worktree file has identical bytes but no execute bit.
        git('config', 'core.filemode', 'false')
        blob = git('rev-parse', 'HEAD:' + name)
        git('update-index', '--cacheinfo', '100755,' + blob + ',' + name)
        git('commit', '-qm', 'Record executable mode in the fixture')
        project.ref = git('rev-parse', 'HEAD')
        self.assertEqual(git('ls-tree', project.ref, '--', name), '100755 blob ' + blob + '\t' + name)
        self.assertEqual(git('hash-object', '--path=' + name, '--', name), blob)
        self.assertFalse(fixture.outside.stat().st_mode & stat.S_IXUSR)
        fixture.flag('assume-unchanged', name)
        index = git('ls-files', '--stage', '--', name)
        self.assertEqual(index, '100755 ' + blob + ' 0\t' + name)
        git('config', 'core.filemode', 'true')
        self.assertEqual(git('status', '--porcelain'), '')
        self.assertIn('Outside approved perimeter: ' + name, fixture.reject(name))
        git('config', 'core.filemode', 'false')
        result = project.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((fixture.root / 'report.txt').read_text(encoding='utf-8'), 'xx')
        self.assertEqual(git('ls-files', '--stage', '--', name), index)
        self.assertEqual(git('ls-files', '-v', '--', name), 'h ' + name)
