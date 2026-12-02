"""Create a ready task with the real Git journal and an instrumented acceptance policy."""

import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from board_finish_acceptance import (POLICY, POLICY_ORACLE, POLICY_SOURCE, PRIMARY, PRIMARY_SOURCE,
                                     PROBE, PROBE_SOURCE, PYTHON_COMMAND, put_policy)
from tests.test_generated_task_evidence import TaskProject


def prepare(root):
    project = TaskProject(root)
    for name in ('verify_acceptance.py', 'validation_runtime.py', 'board_test_evidence.py'):
        shutil.copyfile(ROOT / 'scripts' / name, root / 'scripts' / name)
    implementation_test = PRIMARY_SOURCE.replace('f1(3), 3)', 'f1(3), 30)')
    project.write(PRIMARY, implementation_test)
    project.write(POLICY_ORACLE, POLICY_SOURCE)
    project.write(PROBE, PROBE_SOURCE)
    contract = project.contract(1)
    put_policy(project, contract, False)
    metadata = {
        'test_runner': 'python-unittest',
        'test_timeout': 45,
        'oracle_files': repr([PRIMARY, POLICY_ORACLE, PROBE, 'tests/__init__.py', 'src/__init__.py']),
        'acceptance_policy': POLICY,
    }
    header = project.contract_text(1, implementation_test).replace(
        "'python -m unittest ", f"'{PYTHON_COMMAND} -m unittest ", 1)
    marker = '\n---\n## Intent'
    assert header.count(marker) == 1
    header = header.replace(marker, '\n' + '\n'.join(f'{key}: {value}' for key, value in metadata.items()) + marker)
    project.write(contract, header)
    project.ref = project.commit('Freeze the test fixture contract, policy and oracles')
    project.create(1)
    return {'approved_ref': project.ref, 'contract': contract}


if __name__ == '__main__':
    print(json.dumps(prepare(Path(sys.argv[1]))))
