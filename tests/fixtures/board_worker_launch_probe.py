"""Observe Board's spawn arguments and the resulting real process."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from tests.fixtures.board_recovery_project import _birth


def assignment_worker(argv):
    if not isinstance(argv, (list, tuple)) or '--repo-root' not in argv:
        return False
    root = argv.index('--repo-root')
    return (root > 0 and len(argv) > root + 2 and argv[root + 2] == 'work'
            and Path(argv[root - 1]).name == 'board_agent_assignment.py')


def observe(destination):
    launch = subprocess.Popen.__init__

    def record(process, argv, *positional, **options):
        launch(process, argv, *positional, **options)
        if not assignment_worker(argv):
            return
        env = options.get('env', os.environ)
        row = {
            'pid': process.pid, 'birth': _birth(process.pid),
            'executable': argv[0], 'venv_launcher': env.get('__PYVENV_LAUNCHER__'),
            'flags': options.get('creationflags', 0),
            'new_session': options.get('start_new_session', False),
            'session': None if os.name == 'nt' else os.getsid(process.pid),
        }
        with Path(destination).open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(row) + '\n')

    subprocess.Popen.__init__ = record


def hold_worker(directory):
    pid = os.getpid()
    identity = _birth(pid)
    release = directory / f'release-worker-{pid}-{identity}'
    marker = directory / f'worker-{pid}-{identity}.json'
    pending = marker.with_suffix('.pending')
    try:
        pending.write_text(json.dumps({'pid': pid, 'birth': identity, 'prefix': sys.prefix}), encoding='utf-8')
        pending.replace(marker)
    except OSError:
        os._exit(3)
    deadline = time.monotonic() + 90
    while not release.exists():
        if (directory / 'cancel-workers').exists() or time.monotonic() >= deadline:
            os._exit(3)
        time.sleep(0.025)


if Path(sys.argv[0]).name == 'board_agent_assignment.py' and len(sys.argv) > 3:
    destination = Path(os.environ['KDD_FIXTURE_BOARD_LAUNCH_LOG'])
    if sys.argv[3] in ('submit', 'answer'):
        observe(destination)
    elif sys.argv[3] == 'work':
        hold_worker(destination.parent)
