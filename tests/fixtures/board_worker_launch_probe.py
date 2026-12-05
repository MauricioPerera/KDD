"""Observe Board's spawn arguments and the resulting real process."""
import json
import os
from pathlib import Path
import subprocess
import sys

from tests.fixtures.board_recovery_project import _birth


def observe(destination):
    launch = subprocess.Popen.__init__

    def record(process, argv, *positional, **options):
        launch(process, argv, *positional, **options)
        if (len(argv) != 8 or Path(argv[2]).name != 'board_agent_assignment.py'
                or argv[5] != 'work'):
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


if (Path(sys.argv[0]).name == 'board_agent_assignment.py'
        and len(sys.argv) > 3 and sys.argv[3] in ('submit', 'answer')):
    observe(os.environ['KDD_FIXTURE_BOARD_LAUNCH_LOG'])
