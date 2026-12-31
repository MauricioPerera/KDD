"""board_agent_assignment must not claim a reserved ref or a newer start."""
import unittest

from tests import test_board_assignment_start as support


board = support.board


class BranchOwnership(unittest.TestCase):
    def setUp(self):
        self.case = support.AssignmentStart()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.project = self.case.project
        self.project.create(1)

    def reject_dangling(self, ref):
        git = self.project.git
        git('symbolic-ref', ref, 'refs/heads/missing')
        self.case.reject_without_writes('TASK_BRANCH')
        self.assertEqual(git('symbolic-ref', ref), 'refs/heads/missing')
        git('symbolic-ref', '--delete', ref)
        self.case.submit()
        self.case.dispatch.assert_called_once()

    def test_dangling_parent_cannot_be_overwritten(self):
        self.reject_dangling('refs/heads/task')

    def test_dangling_target_cannot_be_overwritten(self):
        self.reject_dangling(support.BRANCH)

    def test_dangling_child_cannot_be_overwritten(self):
        self.reject_dangling(support.BRANCH + '/child')

    def test_orphan_checkout_reserves_the_unborn_task_branch(self):
        git = self.project.git
        other = self.project.root.parent / 'manual checkout'
        git('worktree', 'add', '-q', '--detach', str(other), 'main')
        git('-C', str(other), 'switch', '--orphan', 'task/TASK-001')
        work = other / 'draft.txt'
        work.write_bytes(b'private draft')
        self.case.reject_without_writes('TASK_BRANCH')
        self.assertEqual(git('-C', str(other), 'symbolic-ref', 'HEAD'), support.BRANCH)
        self.assertEqual(work.read_bytes(), b'private draft')
        git('-C', str(other), 'switch', '--orphan', 'task/TASK-0012')
        self.case.submit()
        self.case.dispatch.assert_called_once()

    def test_old_worker_cannot_publish_after_a_new_start(self):
        p = self.project
        self.case.submit()
        record = board._read(self.case.path)
        p.act('block', 1, '--reason', 'change of owner')
        p.act('resume', 1, '--reason', 'manual work')
        p.act('start', 1, '--assignee', 'manual')
        self.assertNotEqual(p.git('rev-parse', 'main'), record['started_main'])
        self.assertEqual(p.git('rev-parse', support.BRANCH), record['branch_base'])
        before = p.snapshot(), self.case.path.read_bytes()
        with self.assertRaisesRegex(board.TaskError, 'TASK_RACE'):
            board._publish_proposal(p.root, self.case.path, record,
                                    {'src/feature1.py': ('100644', p.implementation(1).encode())})
        self.assertEqual((p.snapshot(), self.case.path.read_bytes()), before)
        self.case.dispatch.assert_called_once()


if __name__ == '__main__':
    unittest.main()
