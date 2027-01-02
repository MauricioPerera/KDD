"""The task_git journal and the Board worker must keep their canonical Git identities."""
import json
import shutil
import unittest
from unittest.mock import patch

from tests import test_board_assignment_start as support

board = support.board


class CanonicalFinish(unittest.TestCase):
    def setUp(self):
        case = self.case = support.AssignmentStart()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.project = case.project

    def delivery(self):
        return {'src/feature1.py': ('100644', self.project.implementation(1).encode())}

    def test_resumed_proposal_closes_on_the_branch_despite_a_tag_at_its_base(self):
        p = self.project
        for name in ('verify_acceptance.py', 'validation_runtime.py', 'board_test_evidence.py'):
            shutil.copyfile(support.fixture.ROOT / 'scripts' / name, p.root / 'scripts' / name)
        p.ref = p.commit('Include the acceptance verifier in the fixture')
        probes = p.root.parent / 'probes'
        probes.mkdir()
        (probes / 'release').touch()
        p.env['KDD_BOARD_FINISH_PROBES'] = str(probes)
        base = self.case.resume()
        tag = 'task/TASK-001'
        p.git('tag', tag, base)
        result = self.case.submit()
        record = board._read(self.case.path)
        board._publish_proposal(p.root, self.case.path, record, self.delivery())
        tip = p.git('rev-parse', support.BRANCH)
        self.assertNotEqual(base, tip)
        confirmation = board._integrate(p.root, self.case.path, [result['assignment_id'], tip])
        head = confirmation['integrated_commit']
        done = p.act('finish', 1, '--verify-acceptance', '--expected-head', head, check=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        task = json.loads(done.stdout)['task']
        self.assertEqual(task['status'], 'done')
        receipt = json.loads((p.root / task['evidence']).read_text(encoding='utf-8'))
        self.assertEqual((receipt['branch_tip'], receipt['tested_commit']), (tip, head))
        self.assertEqual(receipt['acceptance']['tested_commit'], head)
        self.assertEqual(p.git('rev-parse', 'refs/tags/' + tag), base)

    def tagged_manual_task(self):
        p = self.project
        p.write('src/feature1.py', p.implementation(1))
        p.ref = p.commit('Supply the prerequisite of the manual fixture')
        p.create(2)
        p.act('start', 2, '--assignee', 'manual')
        tip = p.implement(2)
        branch = 'task/TASK-002'
        p.git('tag', branch, tip)
        unmerged = p.git('commit-tree', tip + '^{tree}', '-p', tip, '-m', 'Unmerged work')
        return 'refs/heads/' + branch, tip, unmerged

    def test_tag_at_an_integrated_tip_cannot_hide_an_unmerged_branch(self):
        p = self.project
        ref, tip, unmerged = self.tagged_manual_task()
        p.git('update-ref', ref, unmerged, tip)
        before = p.snapshot()
        rejected = p.act('finish', 2, check=False)
        self.assertNotEqual(rejected.returncode, 0, rejected.stdout + rejected.stderr)
        self.assertIn('TASK_INTEGRATION', rejected.stdout + rejected.stderr)
        self.assertEqual(p.snapshot(), before)

    def test_tag_cannot_hide_a_branch_move_during_verification(self):
        p = self.project
        ref, tip, unmerged = self.tagged_manual_task()
        head = p.git('rev-parse', 'HEAD')
        task = board.journal.read_tasks(p.root, head)['TASK-002']
        verify = board.journal.proof.execute

        def advance(*args):
            result = verify(*args)
            p.git('update-ref', ref, unmerged, tip)
            return result

        with patch.object(board.journal.proof, 'execute', side_effect=advance), self.assertRaisesRegex(
                board.TaskError, 'TASK_RACE'):
            board.journal._finish(p.root, task, {}, head)
        self.assertEqual(p.git('rev-parse', ref), unmerged)
        self.assertEqual(p.git('rev-parse', 'HEAD'), head)

    def test_tag_cannot_supply_a_branch_redirected_to_another_owner(self):
        p = self.project
        ref, tip, _ = self.tagged_manual_task()
        p.git('branch', 'other', tip)
        p.git('symbolic-ref', ref, 'refs/heads/other')
        before = p.snapshot()
        rejected = p.act('finish', 2, check=False)
        self.assertNotEqual(rejected.returncode, 0, rejected.stdout + rejected.stderr)
        self.assertIn('TASK_INTEGRATION', rejected.stdout + rejected.stderr)
        self.assertEqual(p.snapshot(), before)
        self.assertEqual(p.git('symbolic-ref', ref), 'refs/heads/other')

    def test_reassignment_during_work_cannot_leave_a_failure_or_proposal(self):
        p = self.project
        p.create(1)
        assignment = self.case.submit()
        before = self.case.path.read_bytes()
        after_transfer = []

        def transfer(*_):
            p.act('block', 1, '--reason', 'change of owner')
            p.act('resume', 1, '--reason', 'manual work')
            p.act('start', 1, '--assignee', 'manual')
            after_transfer.append(p.snapshot())
            return self.delivery()

        with patch.object(board, '_run_agent', side_effect=transfer) as run:
            board._work(p.root, self.case.path, assignment['assignment_id'])
        run.assert_called_once()
        self.assertEqual(after_transfer, [p.snapshot()])
        self.assertEqual(self.case.path.read_bytes(), before)
        self.case.dispatch.assert_called_once()

    def test_current_worker_still_records_a_real_failure(self):
        p = self.project
        p.create(1)
        assignment = self.case.submit()
        with patch.object(board, '_run_agent', side_effect=board.TaskError('TASK_AGENT_FAILED: no output')):
            board._work(p.root, self.case.path, assignment['assignment_id'])
        saved = board._read(self.case.path)
        self.assertEqual((saved['state'], saved['error_code']), ('failed', 'TASK_AGENT_FAILED'))
        self.assertEqual(p.git('rev-parse', support.BRANCH), assignment['branch_base'])


if __name__ == '__main__':
    unittest.main()
