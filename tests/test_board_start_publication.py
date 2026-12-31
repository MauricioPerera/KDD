"""A Board retry owns an exact published commit, never a similar manual start."""
import unittest
from unittest.mock import patch

from tests import test_board_assignment_start as fixtures


board = fixtures.board


class BoardStartPublication(unittest.TestCase):
    def setUp(self):
        case = self.case = fixtures.AssignmentStart()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.project = case.project

    def test_parent_ref_blocks_the_start_before_persistence(self):
        self.project.create(1)
        self.project.git('branch', 'task')
        self.project.git('pack-refs', '--all')
        self.case.reject_without_writes('TASK_BRANCH')
        self.project.git('branch', '-d', 'task')
        self.project.git('branch', 'task/TASK-0012')
        self.case.submit()
        self.case.dispatch.assert_called_once()

    def test_child_ref_blocks_the_start_before_persistence(self):
        self.project.create(1)
        self.project.git('branch', 'task/TASK-001/topic')
        self.case.reject_without_writes('TASK_BRANCH')

    def lose_writes(self):
        case, save = self.case, board._save
        before = self.project.git('rev-parse', 'main')

        def fail_ack(path, record):
            if path == case.path and record.get('started_main'):
                raise OSError('cannot replace the start acknowledgement')
            save(path, record)

        with patch.object(board, '_save', fail_ack), self.assertRaisesRegex(OSError, 'acknowledgement'):
            case.submit()
        case.dispatch.assert_not_called()
        self.assertEqual(self.project.git('rev-parse', 'main^'), before)
        pending = board._read(case.path)
        self.assertEqual(pending['state'], 'starting')
        self.assertIsNone(pending['started_main'])
        return pending

    def retry_once(self, base):
        pending = self.lose_writes()
        published = self.project.git('rev-parse', 'main')
        result = self.case.submit()
        self.assertEqual(result['assignment_id'], pending['assignment_id'])
        self.assertEqual(self.case.submit(), result)
        self.case.dispatch.assert_called_once()
        self.assertEqual(self.project.git('rev-parse', 'main'), published)
        self.assertEqual(board._read(self.case.path)['started_main'], published)
        self.assertEqual(self.project.git('rev-parse', fixtures.BRANCH), base)

    def test_first_start_recovers_after_both_acknowledgement_writes_fail(self):
        self.project.create(1)
        self.retry_once(self.project.git('rev-parse', 'main'))

    def test_resumed_start_recovers_after_both_acknowledgement_writes_fail(self):
        self.retry_once(self.case.resume())

    def reject_retry(self):
        before = self.project.snapshot(), self.case.path.read_bytes()
        with self.assertRaisesRegex(board.TaskError, 'TASK_RACE'):
            self.case.submit()
        self.assertEqual((self.project.snapshot(), self.case.path.read_bytes()), before)
        self.case.dispatch.assert_not_called()

    def test_different_commit_with_the_published_tree_is_not_the_start(self):
        self.case.resume()
        self.lose_writes()
        git = self.project.git
        other = git('commit-tree', 'main^{tree}', '-p', 'main^', '-m', 'replacement')
        git('update-ref', board.MAIN, other, git('rev-parse', 'main'))
        self.reject_retry()

    def test_manual_start_cannot_claim_even_the_exact_reason_and_assignee(self):
        self.project.create(1)
        with patch.object(board.journal, '_publish', side_effect=OSError('before commit')):
            with self.assertRaisesRegex(OSError, 'before commit'):
                self.case.submit()
        pending = board._read(self.case.path)
        board.journal.mutate(self.case.root, 'start', fixtures.TASK, board._start_options(pending))
        self.reject_retry()


if __name__ == '__main__':
    unittest.main()
