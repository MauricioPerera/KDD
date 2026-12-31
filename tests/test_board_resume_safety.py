"""A resumed assignment must not claim someone else's Git state."""
import unittest

from tests import test_board_assignment_start as support


class ResumeSafety(unittest.TestCase):
    def setUp(self):
        self.start = support.AssignmentStart()
        self.addCleanup(self.start.doCleanups)
        self.start.setUp()
        self.repo = self.start.project

    def alias(self, base):
        self.repo.git('branch', 'other', base)
        self.repo.git('symbolic-ref', support.BRANCH, 'refs/heads/other')

    def test_symbolic_branch_at_the_right_sha_cannot_be_claimed(self):
        base = self.start.resume()
        self.alias(base)
        self.start.reject_without_writes('TASK_RACE')
        self.assertEqual(self.repo.git('rev-parse', 'other'), base)

    def test_branch_checked_out_by_the_previous_assignee_is_not_idle(self):
        base = self.start.resume()
        checkout = self.repo.root.parent / 'manual'
        self.repo.git('worktree', 'add', '-q', str(checkout), 'task/TASK-001')
        pending = checkout / 'src/feature1.py'
        pending.write_text('manual work in progress', encoding='utf-8')
        self.start.reject_without_writes('TASK_RACE')
        self.assertEqual(self.repo.git('rev-parse', support.BRANCH), base)
        self.assertEqual(pending.read_text(encoding='utf-8'), 'manual work in progress')

    def test_alias_created_while_working_cannot_redirect_the_proposal(self):
        base = self.start.resume()
        self.start.submit()
        self.alias(base)
        board = support.board
        path = self.start.path
        with self.assertRaisesRegex(board.TaskError, 'TASK_RACE'):
            board._publish_proposal(self.repo.root, path, board._read(path),
                                    {'src/feature1.py': ('100644', self.repo.implementation(1).encode())})
        self.assertEqual(self.repo.git('rev-parse', 'other'), base)
        self.assertIsNone(board._read(path)['proposed_commit'])

    def test_restoring_policy_on_main_does_not_authorize_a_different_snapshot(self):
        p = self.repo
        p.create(1)
        policy = support.fixture.POLICY
        approved = (p.root / policy).read_text(encoding='utf-8')
        p.write(policy, '{}\n')
        p.commit('Older policy on the original manual start')
        p.act('start', 1, '--assignee', 'manual')
        p.act('block', 1, '--reason', 'needs input')
        p.write(policy, approved)
        p.commit('Restore approved policy on main only')
        p.act('resume', 1, '--reason', 'input received')
        self.start.reject_without_writes('TASK_ACCEPTANCE')
