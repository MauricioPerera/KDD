"""A lost proposal acknowledgement must retain the published commit identity."""
import unittest
from unittest.mock import patch

from tests import test_board_assignment_start as fixtures


class BoardProposalAcknowledgement(unittest.TestCase):
    def setUp(self):
        case = self.case = fixtures.AssignmentStart()
        self.addCleanup(case.doCleanups)
        case.setUp()

    def test_lost_update_ref_ack_keeps_proposal_recoverable(self):
        case = self.case
        board = fixtures.board
        case.project.create(1)
        with patch.object(board, '_scratch_parent', return_value=case.root.parent):
            result = case.submit()
            record = board._read(case.path)
            branch = record['branch']
            original_git = board.journal.git
            lost = False

            def publish_then_lose_ack(root, *args):
                nonlocal lost
                outcome = original_git(root, *args)
                if args[:2] == ('update-ref', '--no-deref') and not lost:
                    lost = True
                    raise OSError('lost proposal acknowledgement')
                return outcome

            changes = {'src/feature1.py': ('100644', case.project.implementation(1).encode('utf-8'))}
            with patch.object(board.journal, 'git', side_effect=publish_then_lose_ack):
                with patch.object(board, '_run_agent', return_value=changes):
                    board._work(case.root, case.path, result['assignment_id'])

        self.assertTrue(lost)
        saved = board._read(case.path)
        tip = case.project.git('rev-parse', branch)
        self.assertEqual(saved['state'], 'proposed')
        self.assertEqual(saved['proposed_commit'], tip)
        self.assertEqual(board._view(case.root, saved)['state'], 'proposed')


if __name__ == '__main__':
    unittest.main()
