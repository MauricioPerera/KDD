"""Board must admit a start before leaving any durable assignment behind."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.fixtures import board_finish_acceptance as fixture
from tests.test_generated_task_evidence import TaskProject

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import board_agent_assignment as board


TASK = 'TASK-001'
BRANCH = 'refs/heads/task/' + TASK


class AssignmentStart(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name).resolve() / 'repo'
        p = self.project = TaskProject(self.root, count=2)
        p.write(fixture.PROBE, fixture.PROBE_SOURCE)
        p.write(fixture.POLICY_ORACLE, fixture.POLICY_SOURCE)
        fixture.put_policy(p, p.contract(1), True)
        inventory = [fixture.PRIMARY, fixture.POLICY_ORACLE, fixture.PROBE, 'tests/__init__.py', 'src/__init__.py']
        header = (f'\ntest_runner: python-unittest\noracle_files: {inventory!r}'
                  f'\nacceptance_policy: {fixture.POLICY}\n---\n## Intent')
        p.write(p.contract(1), p.contract_text(1, p.oracle(1)).replace('\n---\n## Intent', header))
        p.ref = p.commit('Freeze the assignment fixture')
        self.path = board._record_path(self.root, TASK)
        self.enterContext(patch.dict(os.environ, KDD_BOARD_AGENT_ARGV=json.dumps([sys.executable])))
        self.dispatch = self.enterContext(patch.object(board, '_dispatch'))

    def submit(self):
        return board._submit(self.root, self.path, TASK, self.project.ref)

    def resume(self):
        p = self.project
        p.create(1)
        base = p.git('rev-parse', 'main')
        p.act('start', 1, '--assignee', 'manual')
        p.act('block', 1, '--reason', 'needs input')
        p.act('resume', 1, '--reason', 'input received')
        return base

    def reject_without_writes(self, code):
        before = self.project.snapshot()
        with self.assertRaisesRegex(board.TaskError, code):
            self.submit()
        self.assertEqual(self.project.snapshot(), before)
        self.assertFalse(self.path.exists())
        self.assertIsNone(board._view(self.root, board._read(self.path)))
        self.dispatch.assert_not_called()

    def test_resume_keeps_original_branch_base_through_proposal_and_confirmation(self):
        base = self.resume()
        p = self.project
        parent = p.git('rev-parse', 'main')
        result = self.submit()
        self.assertEqual(result['branch_base'], base)
        self.assertEqual(p.git('rev-parse', 'main^'), parent)
        self.assertEqual(self.submit(), result)
        self.dispatch.assert_called_once()
        record = board._read(self.path)
        board._publish_proposal(self.root, self.path, record,
                                {'src/feature1.py': ('100644', p.implementation(1).encode())})
        tip = p.git('rev-parse', BRANCH)
        self.assertEqual(p.git('rev-parse', tip + '^'), base)
        self.assertEqual(self.submit()['proposed_commit'], tip)
        self.dispatch.assert_called_once()
        confirmed = board._integrate(self.root, self.path, [result['assignment_id'], tip])
        self.assertEqual(confirmed['integrated_commit'], p.git('rev-parse', 'main'))

    def test_lost_ack_on_resume_recovers_only_the_published_start(self):
        base = self.resume()
        publish = board.journal._publish

        def lose_ack(*args):
            publish(*args)
            raise OSError('lost acknowledgement')

        with patch.object(board.journal, '_publish', lose_ack), self.assertRaises(OSError):
            self.submit()
        self.dispatch.assert_not_called()
        record = board._read(self.path)
        self.assertEqual(record['started_main'], self.project.git('rev-parse', 'main'))
        result = self.submit()
        self.assertEqual(result['assignment_id'], record['assignment_id'])
        self.assertEqual(result['branch_base'], base)
        self.dispatch.assert_called_once()

    def test_advanced_resume_branch_is_not_overwritten_or_claimed(self):
        base = self.resume()
        p = self.project
        tip = p.git('commit-tree', base + '^{tree}', '-p', base, '-m', 'manual work')
        p.git('update-ref', BRANCH, tip, base)
        self.reject_without_writes('TASK_RACE')

    def test_pending_dependency_leaves_no_record_and_allows_a_later_start(self):
        p = self.project
        p.create(2)
        p.create(1, (2,))
        self.reject_without_writes('TASK_DEPENDENCIES')
        p.act('start', 2, '--assignee', 'prerequisite')
        p.git('switch', '-q', 'task/TASK-002')
        p.write('src/feature2.py', p.implementation(1).replace('f1(', 'f2(').replace('return value', 'return value + 10'))
        p.commit('Complete independent prerequisite')
        p.git('switch', '-q', 'main')
        p.git('merge', '--no-ff', 'task/TASK-002', '-qm', 'Merge prerequisite')
        p.act('finish', 2)
        ready = p.git('rev-parse', 'main')
        self.assertEqual(self.submit()['branch_base'], ready)
        self.dispatch.assert_called_once()
