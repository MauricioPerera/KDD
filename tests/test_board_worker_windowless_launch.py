"""Real workers, venv and Git for the platform launch contract."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import venv

from tests.fixtures.board_recovery_project import _birth, _stop_owned, _wait_owned
from tests.test_board_onboarding_audit import outside_directory
from tests.test_generated_task_evidence import isolated_env


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'scripts/board_agent_assignment.py'
FIXTURES = ROOT / 'tests/fixtures'
AGENT = ROOT / 'tools/kdd-board/tests/board-blocking-agent.mjs'
TASK = 'TASK-001'
ANSWER = 'Aclara el texto como dato. Caso ñ y 🧪.'


class BoardWorkerWindowlessTests(unittest.TestCase):
    def setUp(self):
        with outside_directory() as probe:
            parent = Path(probe).resolve().parent
            self.area = Path(tempfile.mkdtemp(prefix='kdd-worker-launch-', dir=parent)).resolve()
        self.area_identity = self.area.lstat()
        self.requested = set()
        self.addCleanup(self.finish_workers)
        self.project = self.area / 'project'
        self.journal = self.project / '.git/kdd-board-assignments' / (TASK + '.json')
        self.log = self.area / 'workers.jsonl'
        self.env = isolated_env()
        for name in ('GIT_CONFIG_COUNT', 'GIT_CONFIG_PARAMETERS', 'GIT_OBJECT_DIRECTORY',
                     'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
            self.env.pop(name, None)
        for name in ('TMP', 'TEMP', 'TMPDIR'):
            self.env[name] = str(self.area)
        fixture = self.invoke([sys.executable, '-B', FIXTURES / 'board_ephemeral_assignment.py', self.project])
        self.approved = json.loads(fixture)['approved_ref']
        self.base = self.git('rev-parse', 'main')
        self.prefix = self.area / 'venv'
        venv.EnvBuilder(with_pip=False).create(self.prefix)
        self.python = self.prefix / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        probe = self.area / 'probe'
        probe.mkdir()
        shutil.copyfile(FIXTURES / 'board_worker_launch_probe.py', probe / 'sitecustomize.py')
        node = shutil.which('node')
        self.assertIsNotNone(node, 'Node is required by the sealed Board agent fixture')
        self.env.update(PYTHONPATH=os.pathsep.join(map(str, (probe, ROOT))),
                        KDD_FIXTURE_BOARD_LAUNCH_LOG=str(self.log),
                        KDD_BOARD_AGENT_ARGV=json.dumps([node, str(AGENT), str(self.area), 'held']))

    def invoke(self, argv, request=None):
        result = subprocess.run(argv, env=self.env, input=request, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def git(self, *argv):
        return self.invoke(['git', '-C', self.project, '--no-replace-objects', *argv]).strip()

    def cli(self, action, *values, request=None):
        argv = [self.python, '-B', CLI, '--repo-root', self.project, action, TASK, *values]
        if action in ('submit', 'answer'):
            self.requested.add(action)
        return json.loads(self.invoke(argv, request))

    def workers(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding='utf-8').splitlines()]

    def finish_workers(self):
        (self.area / 'cancel-workers').touch()
        (self.area / 'release-continuation').touch()
        witnesses = [json.loads(path.read_bytes()) for path in self.area.glob('worker-*.json')]
        workers = list({(row['pid'], row['birth']): row for row in self.workers() + witnesses
                        if row['birth'] is not None}.values())
        self.assertGreaterEqual(len(workers), len(self.requested), 'Unobserved worker; retained ' + str(self.area))
        if not _wait_owned(workers):
            _stop_owned(workers)
            self.fail('Fixture worker exceeded cleanup bound; retained ' + str(self.area))
        self.assertEqual(self.area.resolve(strict=True), self.area)
        self.assertTrue(os.path.samestat(self.area.lstat(), self.area_identity))
        shutil.rmtree(self.area, onerror=self.remove_readonly)

    def remove_readonly(self, remove, name, error):
        path = Path(name)
        info = path.lstat()
        if (os.name != 'nt' or not isinstance(error[1], PermissionError)
                or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or getattr(info, 'st_file_attributes', 0) & 0x400
                or not path.resolve(strict=True).is_relative_to(self.area)):
            raise error[1]
        os.chmod(path, info.st_mode | stat.S_IWUSR)
        remove(name)

    def state(self, expected):
        self.assertTrue(_wait_owned(self.workers()), 'The real worker did not exit')
        current = json.loads(self.journal.read_bytes())
        self.assertEqual(current['state'], expected, current.get('error_code'))
        return current

    def check_launch(self, worker):
        self.assertIsNotNone(worker['birth'], 'Record the live worker created by the coordinator')
        if os.name == 'nt':
            self.assertTrue(Path(worker['executable']).samefile(sys._base_executable))
            self.assertEqual(Path(worker['venv_launcher']), self.python)
            expected = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            self.assertEqual(worker['flags'], expected, 'Windows worker creation flags')
        else:
            self.assertTrue(worker['new_session'])
            self.assertEqual(worker['session'], worker['pid'])

    def check_owner(self, worker, record):
        owner = json.loads(record['owner'])
        self.assertEqual(owner[1], worker['pid'])
        born = str(int(worker['birth'], 16)) if os.name == 'nt' else worker['birth']
        self.assertEqual(owner[2].split(':')[-1], born)

    def check_live_worker(self, worker, assignment):
        marker = self.area / f"worker-{worker['pid']}-{worker['birth']}.json"
        deadline = time.monotonic() + 30
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(0.025)
        self.assertTrue(marker.is_file(), 'The native worker must reach its fixture barrier')
        witness = json.loads(marker.read_bytes())
        self.assertEqual((witness['pid'], witness['birth']), (worker['pid'], worker['birth']))
        self.assertTrue(Path(witness['prefix']).samefile(self.prefix))
        self.assertEqual(_birth(worker['pid']), worker['birth'])
        self.check_owner(worker, json.loads(self.journal.read_bytes()))
        attached = self.cli('status')
        self.assertEqual(attached['assignment_id'], assignment)
        self.assertEqual(attached['state'], 'working')
        self.assertEqual(_birth(worker['pid']), worker['birth'])

    def release(self, worker):
        (self.area / f"release-worker-{worker['pid']}-{worker['birth']}").touch()

    def test_vetted_worker_preserves_identity_after_the_launcher_exits(self):
        started = self.cli('submit', self.approved)
        self.assertEqual(started['state'], 'working')
        worker, = self.workers()
        self.check_launch(worker)
        self.check_live_worker(worker, started['assignment_id'])
        self.release(worker)
        self.check_owner(worker, self.state('waiting_for_answer'))
        paused = self.cli('status')
        self.assertEqual(paused['assignment_id'], started['assignment_id'])
        self.assertEqual(paused['approved_ref'], self.approved)
        self.assertEqual(paused['branch_base'], self.base)
        self.assertIn('question', paused['pending_decision'])

    def test_answer_starts_one_windowless_continuation_of_the_same_assignment(self):
        started = self.cli('submit', self.approved)
        first, = self.workers()
        self.release(first)
        paused = self.state('waiting_for_answer')
        request = json.dumps({'assignment_id': started['assignment_id'], 'branch_base': self.base,
                              'decision_id': paused['decision']['decision_id'], 'answer': ANSWER})
        main = self.git('rev-parse', 'main')
        resumed = self.cli('answer', request=request)
        self.assertEqual(resumed['assignment_id'], started['assignment_id'])
        self.assertEqual(resumed['state'], 'working')
        _, continuation = self.workers()
        self.check_launch(continuation)
        self.check_live_worker(continuation, started['assignment_id'])
        self.release(continuation)
        (self.area / 'release-continuation').touch()
        self.check_owner(continuation, self.state('proposed'))
        before = self.journal.read_bytes()
        proposal = self.cli('status')
        self.assertEqual(self.cli('answer', request=request), proposal)
        self.assertEqual(self.journal.read_bytes(), before)
        self.assertEqual(len(self.workers()), 2)
        self.assertEqual(len((self.area / 'decision-invocations.jsonl').read_bytes().splitlines()), 2)
        self.assertEqual(self.git('rev-parse', 'refs/heads/task/' + TASK), proposal['proposed_commit'])
        self.assertEqual(self.git('rev-parse', 'main'), main)
        self.assertEqual(self.git('diff', '--name-only', self.base, proposal['proposed_commit']), 'src/feature1.py')


if __name__ == '__main__':
    unittest.main()
