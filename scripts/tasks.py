"""Small local CLI for OKF tasks whose official states are committed on main."""
import argparse
from contextlib import closing, contextmanager, suppress
from functools import partial
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import stat
import subprocess
import sys
from uuid import uuid4

import task_git as journal
from task_model import TaskError, render_task, task_path, valid_sha


_BOARD_PHASES = "('claimed', 'running', 'publishing')"
_BOARD_SCHEMA = """
CREATE TABLE IF NOT EXISTS acceptance_attempt (
    task_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    tested_commit TEXT NOT NULL,
    approved_ref TEXT NOT NULL,
    checkout TEXT NOT NULL,
    phase TEXT NOT NULL,
    ticket TEXT NOT NULL UNIQUE,
    owner TEXT NOT NULL,
    oracle_group INTEGER,
    error_code TEXT
)
"""


def _local_state(path):
    """Git metadata for the attempt must be a local regular file."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, 'st_file_attributes', 0) & 0x400):
        raise TaskError('TASK_LOCK: unsafe acceptance state file')
    return True


@contextmanager
def _attempts(root, *, write=False, create=False):
    path = journal.git_common_directory(root) / 'kdd-board-acceptance.sqlite3'
    exists = _local_state(path)
    if not exists and not create:
        yield None
        return
    for suffix in ('-journal', '-wal', '-shm'):
        _local_state(path.with_name(path.name + suffix))
    mode = 'rwc' if create else 'rw' if write else 'ro'
    with closing(sqlite3.connect(path.as_uri() + '?mode=' + mode, uri=True, timeout=30)) as db:
        db.row_factory = sqlite3.Row
        if write:
            db.execute('BEGIN IMMEDIATE')
        with db:
            if create:
                db.execute(_BOARD_SCHEMA)
            available = db.execute("SELECT 1 FROM sqlite_schema WHERE name='acceptance_attempt' "
                                   "AND type='table'").fetchone()
            yield db if available else None


def _linux_process(pid):
    try:
        raw = Path('/proc', str(pid), 'stat').read_text(encoding='utf-8', errors='replace')
    except FileNotFoundError:
        return None
    fields = raw.rpartition(') ')[2].split()
    if fields[0] in ('Z', 'X'):
        return None
    return int(fields[2]), fields[19]


def _windows_process(pid):
    from ctypes import POINTER, WinDLL, WinError, byref, get_last_error
    from ctypes import wintypes as win

    kernel = WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [win.DWORD, win.BOOL, win.DWORD]
    kernel.OpenProcess.restype = win.HANDLE
    kernel.WaitForSingleObject.argtypes = [win.HANDLE, win.DWORD]
    kernel.WaitForSingleObject.restype = win.DWORD
    kernel.GetProcessTimes.argtypes = [win.HANDLE] + [POINTER(win.FILETIME)] * 4
    kernel.GetProcessTimes.restype = win.BOOL
    kernel.CloseHandle.argtypes = [win.HANDLE]
    handle = kernel.OpenProcess(0x1000 | 0x100000, False, pid)
    if not handle:
        if get_last_error() == 87:  # ERROR_INVALID_PARAMETER for a PID no longer in use
            return None
        raise WinError()
    try:
        waiting = kernel.WaitForSingleObject(handle, 0)
        if waiting == 0:
            return None
        times = [win.FILETIME() for _ in range(4)]
        if waiting != 258 or not kernel.GetProcessTimes(handle, *(byref(item) for item in times)):
            raise WinError()
        return str((times[0].dwHighDateTime << 32) | times[0].dwLowDateTime)
    finally:
        kernel.CloseHandle(handle)


def _process_birth(pid):
    if os.name == 'nt':
        return _windows_process(pid)
    if sys.platform == 'linux':
        process = _linux_process(pid)
        if process is None:
            return None
        boot = Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()
        return boot + ':' + process[1]
    result = subprocess.run(['ps', '-o', 'lstart=', '-o', 'stat=', '-p', str(pid)],
                            capture_output=True, text=True, timeout=5)
    if result.returncode != 0 and not result.stdout and not result.stderr:
        return None
    result.check_returncode()
    birth, state = result.stdout.strip().rsplit(maxsplit=1)
    return None if state.startswith('Z') else birth


def _process_host():
    return [sys.platform, socket.gethostname()]


def _owner(pid):
    if not pid or not 0 < pid < 2**31:
        raise TaskError('TASK_INPUT: missing or invalid coordinator PID')
    birth = _process_birth(pid)
    if birth is None:
        raise TaskError('TASK_UNAVAILABLE: the coordinator already stopped')
    return json.dumps([_process_host(), pid, birth])


def _owner_active(row):
    host, pid, birth = json.loads(row['owner'])
    if host != _process_host():
        return True
    try:
        return _process_birth(pid) == birth
    except (OSError, ValueError, subprocess.SubprocessError):
        return True  # Ownership is uncertain, so retain the claim.


def _oracle_group_active(group):
    if not group:
        return False
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    if sys.platform != 'linux':
        return True
    for entry in Path('/proc').iterdir():
        if entry.name.isdecimal():
            process = _linux_process(entry.name)
            if process and process[0] == group:
                return True
    return False


def _row(db, *, task_id=None, ticket=None):
    if db is None:
        return None
    if task_id is not None:
        return db.execute('SELECT * FROM acceptance_attempt WHERE task_id=?', (task_id,)).fetchone()
    if ticket is not None:
        return db.execute('SELECT * FROM acceptance_attempt WHERE ticket=?', (ticket,)).fetchone()
    return db.execute('SELECT * FROM acceptance_attempt WHERE phase IN ' + _BOARD_PHASES).fetchone()


def _view(row):
    if row is None:
        return None
    public = {key: row[key] for key in ('task_id', 'run_id', 'tested_commit', 'approved_ref')}
    phase = row['phase']
    public['state'] = phase if phase in ('done', 'failed') else 'running'
    if public['state'] == 'failed':
        public['error_code'] = row['error_code']
    return public


def _checkpoint(db, ticket, phase, error=None):
    db.execute('UPDATE acceptance_attempt SET phase=?, error_code=? WHERE ticket=?',
               (phase, error, ticket))


def _marker(row):
    return 'board:' + row['run_id'] + ':' + row['ticket']


def _remove_owned_task_lock(root, row):
    path = journal.git_common_directory(root) / 'kdd-tasks.lock'
    if not _local_state(path):
        return
    with path.open('rb') as stream:
        previous = stream.read(128)
    if previous != _marker(row).encode('ascii'):
        raise TaskError('TASK_LOCK: preserving a foreign task lock')
    path.unlink()


def _retired_task_lock(root, db):
    path = journal.git_common_directory(root) / 'kdd-tasks.lock'
    if not _local_state(path):
        return
    with path.open('rb') as stream:
        marker = re.fullmatch(rb'board:[a-f0-9-]{36}:([a-f0-9]{32})', stream.read(128))
    if marker is None:
        return
    row = _row(db, ticket=marker[1].decode('ascii'))
    if (row and row['phase'] in ('failed', 'done') and row['checkout'] == os.path.normcase(str(root))
            and not _owner_active(row) and not _oracle_group_active(row['oracle_group'])):
        _remove_owned_task_lock(root, row)


def _task_context(root, task_id):
    return journal.snapshot(root, task_id, acceptance_context=True)


def _wrong_candidate():
    return TaskError('TASK_RACE: main or the requested task identity changed')


def _claimed(db, record, pid):
    claimed = {**record, 'phase': 'claimed', 'ticket': uuid4().hex, 'owner': _owner(pid),
               'oracle_group': None, 'error_code': None}
    db.execute("""
        INSERT OR REPLACE INTO acceptance_attempt
        (task_id, run_id, tested_commit, approved_ref, checkout, phase, ticket, owner, oracle_group, error_code)
        VALUES (:task_id, :run_id, :tested_commit, :approved_ref, :checkout, :phase,
                :ticket, :owner, :oracle_group, :error_code)
    """, claimed)
    return {'attempt': _view(claimed), 'dispatch_ticket': claimed['ticket']}


def _reuse_active_attempt(active, task_id, tested):
    if active['task_id'] != task_id:
        raise TaskError('TASK_LOCK: another task is verifying acceptance')
    if active['tested_commit'] != tested:
        raise _wrong_candidate()
    return {'attempt': _view(active)}


def _enqueue(root, db, args):
    task_id, tested = args.task_id, args.tested_commit
    if not valid_sha(tested):
        raise TaskError('TASK_INPUT: expected an exact tested commit')
    task_path(task_id)
    active = _row(db)
    if active is not None:
        return _reuse_active_attempt(active, task_id, tested)
    with suppress(TaskError):
        _retired_task_lock(root, db)
    context = _task_context(root, task_id)
    task = context['task']
    previous = _row(db, task_id=task_id)
    if task['status'] == 'done' and context['requires_acceptance']:
        if task['verified_ref'] != tested:
            raise _wrong_candidate()
        return {'attempt': _view(previous), 'closed': True}
    if context['observed_commit'] != tested:
        raise _wrong_candidate()
    if task['status'] != 'in_progress' or not context['requires_acceptance']:
        raise TaskError('TASK_TRANSITION: approved acceptance is required for an in-progress task')
    if previous and previous['tested_commit'] == tested and not args.retry:
        return {'attempt': _view(previous)}

    record = dict(task_id=task_id, run_id=str(uuid4()), tested_commit=tested,
                  approved_ref=task['approved_ref'], checkout=os.path.normcase(str(root)))
    return _claimed(db, record, args.board_pid)


def _code(error):
    result = re.match(r'TASK_[A-Z_]+(?=:)', str(error))
    return result[0] if result else 'TASK_UNAVAILABLE'


def _recovery_status(root, row):
    if _oracle_group_active(row['oracle_group']):
        raise TaskError('TASK_LOCK: preserving an active oracle process group')
    context = _task_context(root, row['task_id'])
    task = context['task']
    if (task['status'] == 'done' and task['verified_ref'] == row['tested_commit']
            and task['approved_ref'] == row['approved_ref']):
        # A foreign lock can coexist with an already published closure.
        with suppress(TaskError):
            _remove_owned_task_lock(root, row)
        return 'done'
    _remove_owned_task_lock(root, row)
    if context['observed_commit'] != row['tested_commit'] or task['approved_ref'] != row['approved_ref']:
        raise _wrong_candidate()
    if task['status'] != 'in_progress' or not context['requires_acceptance']:
        raise TaskError('TASK_TRANSITION: the interrupted task is no longer in progress')
    os.environ['GIT_OPTIONAL_LOCKS'] = '0'
    journal._clean_main(root, row['tested_commit'])
    return 'claimed'


def _adopt(root, db, pid):
    row = _row(db)
    if row is None:
        with suppress(TaskError):
            _retired_task_lock(root, db)
        return None
    if row['checkout'] != os.path.normcase(str(root)) or _owner_active(row):
        return None
    try:
        phase = _recovery_status(root, row)
    except TaskError as error:
        _checkpoint(db, row['ticket'], 'failed', _code(error))
        return None
    if phase == 'done':
        _checkpoint(db, row['ticket'], phase)
        return None
    return _claimed(db, dict(row), pid)


def _board_action(root, args):
    if args.action == 'submit':
        with _attempts(root, write=True, create=True) as db:
            return _enqueue(root, db, args)
    with _attempts(root, write=True) as db:
        if db is None:
            return None
        if args.action == 'recover':
            return _adopt(root, db, args.board_pid)
        db.execute("UPDATE acceptance_attempt SET phase='failed', error_code='TASK_UNAVAILABLE' "
                   "WHERE phase='claimed' AND ticket=?", (args.ticket,))
        return None


def _activate(root, task_id, options):
    ticket = options['board_ticket']
    with _attempts(root, write=True) as db:
        row = _row(db, ticket=ticket)
        if (not row or row['phase'] != 'claimed' or row['task_id'] != task_id
                or row['checkout'] != os.path.normcase(str(root)) or not options['verify_acceptance']
                or row['tested_commit'] != options['expected_head']):
            raise _wrong_candidate()
        db.execute("UPDATE acceptance_attempt SET phase='running', owner=? WHERE ticket=?",
                   (_owner(os.getpid()), ticket))
        return row


class _BoardAttempt:
    def __init__(self, root, row):
        self.root = root
        self.ticket = row['ticket']
        self.marker = _marker(row)
        self.approved_ref = row['approved_ref']

    def finish(self, phase, error=None):
        with _attempts(self.root, write=True) as db:
            _checkpoint(db, self.ticket, phase, error)

    def before_publish(self):
        self.finish('publishing')

    def write_git(self, root, *args):
        journal._output(root, args, run=partial(self.execute, cwd=root))

    def execute(self, argv, **options):
        if os.name == 'nt':
            # The existing Windows containment job terminates its members when the worker exits.
            return journal.proof.subprocess.run(argv, **options)
        # The child records its group before executing product code, under the same claim.
        prefix = [sys.executable, '-B', str(Path(__file__).resolve()), '--repo-root', str(self.root),
                  'board-oracle', self.ticket, '--']
        outcome = journal.proof.subprocess.run(prefix + argv, **options)
        with _attempts(self.root, write=True) as db:
            db.execute('UPDATE acceptance_attempt SET oracle_group=NULL WHERE ticket=?', (self.ticket,))
        return outcome


def _board_oracle(root, args):
    with _attempts(root, write=True) as db:
        row = _row(db, ticket=args.ticket)
        if row is None or row['phase'] not in ('running', 'publishing') or not _owner_active(row):
            raise _wrong_candidate()
        group = os.getpgrp()
        if group != os.getpid():
            raise TaskError('TASK_LOCK: oracle lacks its own process group')
        db.execute('UPDATE acceptance_attempt SET oracle_group=? WHERE ticket=?', (group, args.ticket))
    executable, *tail = args.argv
    os.execvp(executable, [executable, *tail])


def _board_finish(root, task_id, options):
    attempt = _BoardAttempt(root, _activate(root, task_id, options))
    context = journal.BOARD_ACCEPTANCE.set(attempt)
    try:
        result = journal.mutate(root, 'finish', task_id, options)
    except (TaskError, OSError, ValueError, TypeError) as error:
        attempt.finish('failed', _code(error))
        raise
    else:
        attempt.finish('done')
        return result
    finally:
        journal.BOARD_ACCEPTANCE.reset(context)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', default='.')
    subcommands = parser.add_subparsers(dest='command', required=True)
    commands = {}
    for name in ('create', 'ready', 'start', 'block', 'resume', 'finish', 'list', 'show', 'history', 'snapshot'):
        command = subcommands.add_parser(name)
        command.add_argument('--json', action='store_true', help='print structured JSON')
        if name != 'list':
            command.add_argument('task_id')
        commands[name] = command
    for name in ('title', 'description', 'contract'):
        commands['create'].add_argument('--' + name, required=True)
    commands['create'].add_argument('--depends-on', action='append', default=[])
    commands['ready'].add_argument('--approved-ref', required=True)
    commands['start'].add_argument('--assignee', required=True)
    commands['finish'].add_argument('--verify-acceptance', action='store_true',
                                    help='run the acceptance policy named by the approved contract')
    commands['finish'].add_argument('--expected-head', help='require this exact commit under the task lock')
    commands['finish'].add_argument('--board-ticket', help=argparse.SUPPRESS)
    commands['snapshot'].add_argument('--board-state', action='store_true', help=argparse.SUPPRESS)
    board = subcommands.add_parser('board-acceptance')
    board.add_argument('action', choices=('submit', 'recover', 'abandon'))
    board.add_argument('--task-id')
    board.add_argument('--tested-commit')
    board.add_argument('--board-pid', type=int)
    board.add_argument('--ticket')
    board.add_argument('--retry', action='store_true')
    oracle = subcommands.add_parser('board-oracle')
    oracle.add_argument('ticket')
    oracle.add_argument('argv', nargs=argparse.REMAINDER)
    commands['snapshot'].add_argument('--acceptance-context', action='store_true',
                                     help='include the observed commit and approved acceptance policy status')
    for name in ('block', 'resume'):
        commands[name].add_argument('--reason', required=True)
    return parser


def _query(root, args):
    if args.command == 'snapshot':
        record = {}
        if args.board_state:
            with _attempts(root) as db:
                record['board_attempt'] = _view(_row(db, task_id=args.task_id))
        return {**journal.snapshot(root, args.task_id, acceptance_context=args.acceptance_context), **record}
    tasks = journal.read_tasks(root)
    if args.command == 'list':
        return [tasks[key] for key in sorted(tasks)]
    task_path(args.task_id)
    if args.task_id not in tasks:
        raise TaskError('TASK_MISSING: ' + args.task_id)
    if args.command == 'history':
        return journal.history(root, args.task_id)
    return tasks[args.task_id]


def _print(result, args):
    if args.command == 'snapshot':
        print(json.dumps(result, ensure_ascii=True, separators=(',', ':')))
        return
    if args.json:
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return
    for line in _text_lines(result, args):
        print(line)


def _text_lines(result, args):
    if args.command == 'show':
        data, body = journal.read_nodes(Path(args.repo_root).resolve())[args.task_id]
        return [render_task(data, body)]
    if args.command == 'list':
        return ['{}  {:18}  {}  {}'.format(t['task_id'], t['status'], t['assignee'] or '-', t['title']) for t in result]
    if args.command == 'history':
        return ['{}  {:18}  {}'.format(t['commit'][:12], t['status'], t['reason']) for t in result]
    return ['{}: {} ({})'.format(result['task']['task_id'], result['task']['status'], result['commit'])]


def main(argv=None):
    args = _parser().parse_args(argv)
    root = Path(args.repo_root).resolve()
    try:
        if args.command == 'board-oracle':
            _board_oracle(root, args)
        if args.command == 'board-acceptance':
            print(json.dumps(_board_action(root, args), ensure_ascii=True))
            return 0
        if args.command in ('list', 'show', 'history', 'snapshot'):
            result = _query(root, args)
        else:
            options = {key: value for key, value in vars(args).items()
                       if key not in ('command', 'task_id', 'repo_root', 'json')}
            if args.command == 'finish' and options.get('board_ticket'):
                result = _board_finish(root, args.task_id, options)
            else:
                result = journal.mutate(root, args.command, args.task_id, options)
        _print(result, args)
        return 0
    except sqlite3.Error:
        print('ERROR: TASK_UNAVAILABLE: acceptance state is unavailable', file=sys.stderr)
        return 1
    except (TaskError, OSError, ValueError) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
