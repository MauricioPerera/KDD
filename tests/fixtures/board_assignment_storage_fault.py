"""Inject one storage fault in a real assignment coordinator subprocess."""

import atexit
import errno
import json
import os
from pathlib import Path
import subprocess
import sys


def install(area, root, mode, action):
    marker = area / 'storage-fault.json'
    destination = root / '.git' / 'kdd-board-assignments' / 'TASK-001.json'
    replace, run = os.replace, subprocess.run
    if action == 'work':
        atexit.register((area / 'worker-finished').write_text, 'finished', encoding='ascii')

    def git(*args):
        return run(['git', '-C', str(root), *args], check=True,
                   capture_output=True, text=True, encoding='utf-8', timeout=15).stdout.strip()

    def fail(record):
        snapshot = {'coordinator': Path(sys.argv[0]).name, 'mode': mode,
                    'head': git('rev-parse', 'main'),
                    'tip': git('for-each-ref', '--format=%(objectname)', 'refs/heads/task/TASK-001'),
                    'record': record,
                    'persisted': json.loads(destination.read_text(encoding='utf-8'))
                    if destination.is_file() else None}
        marker.write_text(json.dumps(snapshot), encoding='utf-8')
        raise OSError(errno.EIO, 'Controlled assignment storage interruption')

    def replace_record(source, target, *args, **kwargs):
        if Path(target) == destination:
            data = json.loads(Path(source).read_text(encoding='utf-8'))
            if mode == 'first-write' and action == 'submit' and not marker.exists():
                fail(data)
            if mode == 'final-write' and action == 'work' and data.get('state') == 'proposed':
                assert data['proposed_commit'] == git('rev-parse', 'refs/heads/task/TASK-001')
                if not marker.exists():
                    fail(data)
                raise OSError(errno.EIO, 'Proposal finalization remains unavailable to this worker')
        return replace(source, target, *args, **kwargs)

    def run_commit(arguments, *args, **kwargs):
        selected = (action == 'submit' and not marker.exists()
                    and isinstance(arguments, list) and 'commit' in arguments
                    and 'chore(task-001): start' in arguments)
        if selected and mode == 'before-start-commit':
            fail(None)
        result = run(arguments, *args, **kwargs)
        if selected and result.returncode == 0:
            fail(None)
        return result

    if mode in ('lost-start-ack', 'before-start-commit'):
        subprocess.run = run_commit
    else:
        os.replace = replace_record


if (len(sys.argv) > 4 and Path(sys.argv[0]).name == 'board_agent_assignment.py'
        and sys.argv[1] == '--repo-root' and os.environ.get('KDD_ASSIGNMENT_STORAGE_FIXTURE')):
    install(Path(os.environ['KDD_ASSIGNMENT_STORAGE_FIXTURE']), Path(sys.argv[2]).resolve(),
            os.environ['KDD_ASSIGNMENT_STORAGE_FAULT'], sys.argv[3])
