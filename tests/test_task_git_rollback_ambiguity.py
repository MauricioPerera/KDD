"""Task publication rollback must inspect its direct branch, not a tag alias."""
import unittest
from unittest.mock import patch

from tests import test_board_assignment_start as fixtures


class TaskGitRollbackAmbiguity(unittest.TestCase):
    def setUp(self):
        case = self.case = fixtures.AssignmentStart()
        self.addCleanup(case.doCleanups)
        case.setUp()

    def test_tag_with_branch_name_does_not_strand_failed_start_branch(self):
        project = self.case.project
        root = self.case.root
        head = project.git('rev-parse', 'main')
        tag_target = project.git('commit-tree', 'main^{tree}', '-p', head, '-m', 'tag target')
        project.git('tag', 'task/TASK-001', tag_target)
        journal = fixtures.board.journal
        publish = journal._publish
        real_git = journal.git
        failed = False

        def fail_before_commit(repo, *args):
            nonlocal failed
            if args and args[0] == 'commit' and not failed:
                failed = True
                raise OSError('before-start-commit')
            return real_git(repo, *args)

        changes = {'rollback-probe.txt': b'temporary\n'}
        operation = ('task/TASK-001', 'Synthetic start')
        with patch.object(journal, 'git', side_effect=fail_before_commit):
            with self.assertRaisesRegex(OSError, 'before-start-commit'):
                publish(root, head, changes, operation)

        self.assertTrue(failed)
        self.assertEqual(project.git('rev-parse', 'refs/tags/task/TASK-001'), tag_target)
        self.assertEqual(project.git('for-each-ref', '--format=%(objectname)',
                                     'refs/heads/task/TASK-001'), '')
        self.assertFalse((root / 'rollback-probe.txt').exists())
        self.assertEqual(project.git('rev-parse', 'main'), head)

        published = publish(root, head, changes, operation)
        branch_tip = project.git('rev-parse', 'refs/heads/task/TASK-001')
        self.assertEqual(branch_tip, head)
        self.assertEqual(project.git('rev-parse', 'main'), published)
        self.assertEqual(project.git('rev-parse', 'refs/tags/task/TASK-001'), tag_target)
        self.assertTrue((root / 'rollback-probe.txt').is_file())


if __name__ == '__main__':
    unittest.main()
