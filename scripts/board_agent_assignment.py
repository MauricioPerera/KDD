"""Coordinate one local ephemeral agent assignment without making it an approver."""

import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from uuid import UUID, uuid4

import process_tree
import task_git as journal
from task_model import TaskError, task_path, valid_id, valid_sha
from tasks import _owner, _owner_active


MAIN = 'refs/heads/main'
STATES = 'kdd-board-assignments'
REGULAR = {'100644', '100755'}
VISIBLE = ('assignment_id', 'task_id', 'approved_ref', 'branch_base',
           'contract_sha256', 'proposed_commit', 'state')
QUESTION_FILE = '.kdd-board-question.json'
QUESTION_LIMIT = 4096
QUESTION_TEXT_LIMIT = 1024
ANSWER_TEXT_LIMIT = 2048
WORKER_ENV = {
    'APPDATA', 'CODEX_HOME', 'COMSPEC', 'HOME', 'LANG', 'LC_ALL', 'LOCALAPPDATA',
    'PATH', 'PATHEXT', 'PROGRAMDATA', 'SYSTEMDRIVE', 'SYSTEMROOT',
    'TEMP', 'TMP', 'TMPDIR', 'USERPROFILE', 'WINDIR',
}


def _require(condition, code, message):
    if not condition:
        raise TaskError(code + ': ' + message)


def _record_path(root, task_id):
    task_path(task_id)
    common = journal.git_common_directory(root)
    return journal.safe_path(common, f'{STATES}/{task_id}.json')


def _read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None


def _save(path, record):
    path.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                     prefix='.record-', delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(record, stream, ensure_ascii=True, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def _locked(root):
    deadline = time.monotonic() + 10
    with ExitStack() as stack:
        while True:
            try:
                stack.enter_context(journal._lock(root))
                break
            except TaskError as error:
                if not str(error).startswith('TASK_LOCK:') or time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)
        with journal.object_cache():
            yield


def _git_bytes(root, *args, data=None, index=None):
    env = dict(os.environ)
    if index is not None:
        env['GIT_INDEX_FILE'] = str(index)
    result = subprocess.run(['git', '--no-replace-objects', '--literal-pathspecs', '-C', str(root), *args],
                            input=data, capture_output=True, env=env, timeout=60)
    _require(result.returncode == 0, 'TASK_GIT', 'Git could not complete the assignment operation')
    return result.stdout


def _digest(content):
    return hashlib.sha256(content).hexdigest()


def _unique_fields(items):
    result = {}
    for name, value in items:
        if name in result:
            raise ValueError('duplicate field')
        result[name] = value
    return result


def _json_object(raw, code, message):
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_fields)
    except (UnicodeError, ValueError) as error:
        raise TaskError(code + ': ' + message) from error
    _require(isinstance(value, dict), code, message)
    return value


def _bounded_text(value, limit):
    try:
        return (isinstance(value, str) and bool(value.strip()) and '\0' not in value
                and len(value.encode('utf-8')) <= limit)
    except UnicodeError:
        return False


def _private(name):
    components = name.casefold().split('/')
    return '.git' in components or components[0] in {'.kdd-board', '.env.local'}


def _tree(root, revision):
    records = _git_bytes(root, 'ls-tree', '-r', '-z', '--full-tree', revision).decode('utf-8').split('\0')
    for record in filter(None, records):
        header, name = record.split('\t', 1)
        mode, kind, oid = header.split()
        if _private(name):
            continue
        _require(kind == 'blob' and mode in REGULAR, 'TASK_PERIMETER', 'snapshot requires regular Git files')
        yield name, mode, oid


def _snapshot(root, revision, checkout):
    tree = list(_tree(root, revision))
    request = ''.join(oid + '\n' for _, _, oid in tree).encode('ascii')
    snapshot = {}
    with io.BytesIO(_git_bytes(root, 'cat-file', '--batch', data=request)) as blobs:
        for name, mode, oid in tree:
            header = blobs.readline().split()
            _require(len(header) == 3 and header[:2] == [oid.encode('ascii'), b'blob'],
                     'TASK_GIT', 'invalid snapshot object')
            size = int(header[2])
            content = blobs.read(size)
            _require(len(content) == size and blobs.read(1) == b'\n', 'TASK_GIT', 'incomplete snapshot object')
            target = journal.safe_path(checkout, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as stream:
                stream.write(content)
            if mode == '100755' and os.name != 'nt':
                target.chmod(0o755)
            snapshot[name] = (mode, _digest(content))
    return snapshot


def _workspace_paths(directory, snapshot):
    def reject_error(error):
        raise error

    for parent, folders, files in os.walk(directory, onerror=reject_error, followlinks=False):
        for name in folders + files:
            path = Path(parent) / name
            relative = path.relative_to(directory).as_posix()
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                _require(relative not in snapshot and not _private(relative)
                         and not getattr(info, 'st_file_attributes', 0) & 0x400,
                         'TASK_PERIMETER', 'unsupported directory in agent delivery')
                continue
            _require(not _private(relative) and stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                     and not getattr(info, 'st_file_attributes', 0) & 0x400,
                     'TASK_PERIMETER', 'unsupported file in agent delivery')
            yield relative, path, info


def _delivery(directory, snapshot):
    missing = set(snapshot)
    changes = {}
    for name, path, info in _workspace_paths(directory, snapshot):
        original = snapshot.get(name)
        if name == QUESTION_FILE and original is None:
            with path.open('rb') as stream:
                content = stream.read(QUESTION_LIMIT + 1)
            _require(len(content) <= QUESTION_LIMIT, 'TASK_DECISION', 'question file exceeds its size limit')
        else:
            content = path.read_bytes()
        missing.discard(name)
        mode = original[0] if original and os.name == 'nt' else '100644'
        if os.name != 'nt' and info.st_mode & stat.S_IXUSR:
            mode = '100755'
        if original != (mode, _digest(content)):
            changes[name] = (mode, content)
    changes.update(dict.fromkeys(missing))
    _require(changes, 'TASK_PROPOSAL_EMPTY', 'agent did not produce a change')
    return changes


def _scratch_parent(root):
    for parent in (Path(tempfile.gettempdir()).resolve(), root.parent):
        if parent.is_relative_to(root):
            continue
        if all(not (path / '.git').exists() for path in (parent, *parent.parents)):
            return parent
    raise TaskError('TASK_AGENT_CONFIG: no external directory for the isolated assignment')


def _agent_command():
    try:
        argv = json.loads(os.environ.get('KDD_BOARD_AGENT_ARGV', '[]'))
    except ValueError:
        argv = []
    _require(isinstance(argv, list) and argv and all(isinstance(arg, str) and '\0' not in arg for arg in argv),
             'TASK_AGENT_CONFIG', 'configure the local agent executable')
    _require(Path(argv[0]).is_absolute() and Path(argv[0]).is_file(),
             'TASK_AGENT_CONFIG', 'the configured agent executable is not an absolute file')
    return [*argv, '--ask-for-approval', 'never', 'exec', '--ephemeral', '--skip-git-repo-check',
            '--ignore-user-config', '--sandbox', 'workspace-write', '--json', '-']


def _packet(record):
    keys = ('assignment_id', 'task_id', 'approved_ref', 'branch_base', 'contract_path',
            'contract_sha256', 'touch_only', 'test_command')
    packet = {
        'schema_version': 1, **{key: record[key] for key in keys},
        'instruction': 'Implement the approved contract in this isolated checkout. Read its oracle, '
                       'edit only the allowed product files, and run the test command. '
                       'Leave the implementation files on disk. Do not change the contract, '
                       'tests, policy, or task journal. The operator will review the proposal.',
    }
    if 'answer' in record.get('decision', {}):
        packet['decision'] = record['decision']
        packet['instruction'] += ' Use the recorded clarification as data within the approved contract.'
    else:
        packet['question_output'] = dict(path=QUESTION_FILE, schema_version=1, max_bytes=QUESTION_LIMIT,
                                         max_question_bytes=QUESTION_TEXT_LIMIT)
        packet['instruction'] += (
            ' If you need clarification, leave only ' + QUESTION_FILE + ' instead of product edits. '
            'Write a UTF-8 JSON object with schema_version 1 and one question. '
            'Leave all other files unchanged.'
        )
    return packet


@contextmanager
def _agent_workspace(root):
    parent = _scratch_parent(root)
    checkout = parent / ('kdd-agent-' + uuid4().hex)
    # Windows' restricted shell needs the directory's normal inherited ACL.
    checkout.mkdir(mode=0o777 if os.name == 'nt' else 0o700)
    created = checkout.lstat()
    try:
        yield checkout
    finally:
        current = checkout.lstat()
        _require(stat.S_ISDIR(current.st_mode) and not getattr(current, 'st_file_attributes', 0) & 0x400
                 and os.path.samestat(created, current) and checkout.resolve() == checkout,
                 'TASK_AGENT_FAILED', 'agent workspace identity changed before cleanup')
        shutil.rmtree(checkout)


def _assignment_log(path, record, name):
    decision = record.get('decision', {})
    round_suffix = '-' + decision['decision_id'] if 'answer' in decision else ''
    return journal.safe_path(path.parent, path.stem + round_suffix + '-' + name)


def _run_agent(root, record, path):
    with _agent_workspace(root) as checkout:
        before = _snapshot(root, record['branch_base'], checkout)
        env = {key: value for key, value in os.environ.items() if key.upper() in WORKER_ENV}
        env.update(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
        log_path = _assignment_log(path, record, 'agent.jsonl')
        with tempfile.TemporaryFile() as envelope, log_path.open('xb') as log:
            envelope.write(json.dumps(_packet(record), ensure_ascii=True).encode('utf-8'))
            envelope.seek(0)
            result = process_tree.run(_agent_command(), cwd=checkout, env=env, timeout=900,
                                      stdin=envelope, stdout=log, stderr=subprocess.STDOUT)
        _require(result.returncode == 0, 'TASK_AGENT_FAILED', 'agent returned an error')
        changes = _delivery(checkout, before)
        _require(QUESTION_FILE not in changes or QUESTION_FILE not in before,
                 'TASK_DECISION', 'question must be a new file')
        return changes


def _task(root, task_id, revision):
    task = journal.read_tasks(root, revision).get(task_id)
    _require(task is not None, 'TASK_MISSING', 'task not found')
    return task


def _proposal(root, record, changes):
    with tempfile.TemporaryDirectory(prefix='kdd-agent-index-', dir=_scratch_parent(root)) as area:
        index = Path(area) / 'index'
        base = record['branch_base']
        _git_bytes(root, 'read-tree', base, index=index)
        rows = []
        for name, change in sorted(changes.items()):
            if change is None:
                mode, oid = '0', '0' * len(base)
            else:
                mode, content = change
                oid = _git_bytes(root, 'hash-object', '-w', '--stdin', data=content).decode('ascii').strip()
            rows.append(f'{mode} {oid}\t{name}\0')
        _git_bytes(root, 'update-index', '-z', '--index-info', data=''.join(rows).encode('utf-8'), index=index)
        tree = _git_bytes(root, 'write-tree', index=index).decode('ascii').strip()
        return journal.git(root, '-c', 'commit.gpgsign=false', 'commit-tree', tree, '-p', base,
                           '-m', f"feat({record['task_id'].lower()}): agent proposal")


def _branch(task):
    return 'refs/heads/' + task['branch']


def _require_resumable(root, record):
    try:
        head = journal.commit_sha(root, MAIN)
        tip = journal.commit_sha(root, record['branch'])
        task = _task(root, record['task_id'], head)
    except TaskError as error:
        raise TaskError('TASK_RACE: assignment refs or task are unavailable') from error
    _require(head == record['started_main'] and tip == record['branch_base']
             and task['status'] == 'in_progress' and task['approved_ref'] == record['approved_ref']
             and task['branch_base'] == record['branch_base'] and _branch(task) == record['branch'],
             'TASK_RACE', 'assignment refs or task advanced before the clarification')


def _question(record, changes):
    change = changes[QUESTION_FILE]
    _require('decision' not in record and len(changes) == 1 and change and change[0] == '100644',
             'TASK_DECISION', 'deliver only one new question without product edits')
    message = 'invalid question file'
    value = _json_object(change[1], 'TASK_DECISION', message)
    _require(value.keys() == {'schema_version', 'question'} and type(value['schema_version']) is int
             and value['schema_version'] == 1 and _bounded_text(value['question'], QUESTION_TEXT_LIMIT),
             'TASK_DECISION', message)
    return dict(decision_id=str(uuid4()), question=value['question'])


def _publish_question(root, path, record, changes):
    decision = _question(record, changes)
    with _locked(root):
        _require_resumable(root, record)
        record.update(decision=decision, state='waiting_for_answer')
        _save(path, record)


def _publish_proposal(root, path, record, changes):
    with _locked(root):
        head = journal.commit_sha(root, MAIN)
        task = _task(root, record['task_id'], head)
        _require(task['status'] == 'in_progress' and task['approved_ref'] == record['approved_ref']
                 and task['branch_base'] == record['branch_base'],
                 'TASK_RACE', 'canonical task changed during delegation')
        metadata = journal.contract_metadata(root, task, head, committed_only=True)
        plan = journal._acceptance_plan(root, task, metadata, head)
        journal._perimeter_check(metadata, task['contract'], changes)
        _require(set(changes) <= set(json.loads(plan.policy_bytes)['implementation']),
                 'TASK_PERIMETER', 'delivery includes paths not approved for implementation')
        proposal = _proposal(root, record, changes)
        journal.contract_metadata(root, task, proposal, committed_only=True)
        journal.task_perimeter(root, task, proposal, proposal)
        record['proposed_commit'] = proposal
        _save(path, record)
        journal.git(root, 'update-ref', _branch(task), proposal, record['branch_base'])
        record['state'] = 'proposed'
        try:
            _save(path, record)
        except OSError:
            # Git published this SHA. The earlier record is sufficient to recover it.
            pass


def _work(root, path, assignment_id):
    with _locked(root):
        record = _read(path)
        if not record or record['assignment_id'] != assignment_id or record['owner'] != _owner(os.getpid()):
            return
    try:
        changes = _run_agent(root, record, path)
        if QUESTION_FILE in changes:
            _publish_question(root, path, record, changes)
        else:
            _publish_proposal(root, path, record, changes)
    except (TaskError, OSError, ValueError, subprocess.SubprocessError) as error:
        code = str(error).partition(':')[0] if isinstance(error, TaskError) else 'TASK_AGENT_FAILED'
        with _locked(root):
            current = _read(path)
            if (current and current['assignment_id'] == assignment_id
                    and current['state'] == 'working' and current['owner'] == record['owner']):
                current.update(state='failed', error_code=code, proposed_commit=None)
                _save(path, current)


def _confirmed_main(root, record, head):
    confirmation = record.get('confirmation')
    if not confirmation:
        return None
    candidate = record.get('integrated_commit') or head
    tree, parents = journal.git(root, 'show', '-s', '--format=%T%n%P', candidate).splitlines()
    if (tree == record.get('merge_tree')
            and parents.split() == [confirmation['expected_main'], confirmation['proposed_commit']]
            and (candidate == head or journal.ancestor(root, candidate, head))):
        return candidate
    return None


def _observed(path, record):
    if not record or record['state'] != 'working' or _owner_active(record):
        return record, False
    updated = _read(path)
    if updated == record:
        return record, True
    return updated, bool(updated and updated['state'] == 'working' and not _owner_active(updated))


def _pending_fields(record):
    return {name: record['decision'][name] for name in ('decision_id', 'question')}


def _view(root, path, record):
    record, interrupted = _observed(path, record)
    if record is None:
        return None
    result = {key: record[key] for key in VISIBLE}
    state = record['state']
    if state == 'failed':
        result['error_code'] = record['error_code']
        return result
    if record.get('confirmation'):
        integrated = _confirmed_main(root, record, journal.commit_sha(root, MAIN))
        if integrated:
            result.update(state='integrated', integrated_commit=integrated)
        return result
    if state == 'waiting_for_answer':
        result['pending_decision'] = _pending_fields(record)
        return result
    if state == 'starting':
        result['state'] = 'working'
        return result
    if state != 'working':
        return result
    proposal = record['proposed_commit']
    if proposal and journal.commit_sha(root, record['branch']) == proposal:
        result['state'] = 'proposed'
    elif interrupted:
        result.update(state='failed', error_code='TASK_AGENT_INTERRUPTED', proposed_commit=None)
    return result


def _new_record(root, path, task_id, approved):
    head = journal._clean_main(root)
    task = _task(root, task_id, head)
    _require(task['status'] == 'ready' and task['approved_ref'] == approved,
             'TASK_APPROVAL', 'expected the reference already approved for a ready task')
    metadata = journal.contract_metadata(root, task, head)
    _require('acceptance_policy' in metadata, 'TASK_ACCEPTANCE', 'assignment requires task acceptance')
    journal._acceptance_plan(root, task, metadata, head)
    contract = _git_bytes(root, 'cat-file', 'blob', approved + ':' + task['contract'])
    _require(contract == _git_bytes(root, 'cat-file', 'blob', head + ':' + task['contract']),
             'TASK_APPROVAL', 'workspace contract differs from the approved bytes')
    _agent_command()
    _scratch_parent(root)
    record = dict(assignment_id=str(uuid4()), task_id=task_id, approved_ref=approved, branch_base=head,
                  started_main=None, branch=_branch(task), contract_sha256=_digest(contract),
                  contract_path=task['contract'], touch_only=metadata['touch_only'],
                  test_command=metadata['test_command'], state='starting', proposed_commit=None,
                  owner=None)
    _save(path, record)
    return record


def _start_options(record):
    return dict(assignee='codex-ephemeral', reason='Board assignment ' + record['assignment_id'])


def _published_start(root, record):
    head = journal._clean_main(root)
    base = record['branch_base']
    if head == base or journal.git(root, 'show', '-s', '--format=%P', head) != base:
        return None
    task_id = record['task_id']
    if journal.git(root, 'diff', '--name-only', base, head, '--') != task_path(task_id):
        return None
    task = _task(root, task_id, head)
    expected = dict(_start_options(record), status='in_progress',
                    approved_ref=record['approved_ref'], branch_base=base)
    if all(task[key] == value for key, value in expected.items()) and (
            _branch(task) == record['branch'] and journal.commit_sha(root, record['branch']) == base):
        return head
    return None


def _remember_start(path, record, commit):
    record['started_main'] = commit
    try:
        _save(path, record)
    except OSError:
        # Retry the exact commit while still holding the journal lock.
        _save(path, record)


def _record_start(root, path, record):
    journal._clean_main(root, record['branch_base'])
    try:
        result = journal._mutate_locked(root, 'start', record['task_id'], _start_options(record))
    except (TaskError, OSError, ValueError, subprocess.SubprocessError):
        started = _published_start(root, record)
        if started:
            _remember_start(path, record, started)
        raise
    _remember_start(path, record, result['commit'])


def _start_assignment(root, path, record):
    _agent_command()
    _scratch_parent(root)
    if record['started_main'] is None:
        _record_start(root, path, record)
    journal._clean_main(root, record['started_main'])
    _require(journal.commit_sha(root, record['branch']) == record['branch_base'],
             'TASK_RACE', 'task branch advanced before agent dispatch')
    record.update(state='working', owner=_owner(os.getpid()))
    _save(path, record)
    _dispatch(root, path, record)


def _dispatch(root, path, record):
    options = ({'creationflags': subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
               if os.name == 'nt' else {'start_new_session': True})
    executable = sys.executable
    if os.name == 'nt' and sys.prefix != sys.base_prefix:
        # Bypass the venv launcher so the returned PID belongs to the worker.
        executable = sys._base_executable
        options['env'] = dict(os.environ, __PYVENV_LAUNCHER__=sys.executable)
    try:
        log = _assignment_log(path, record, 'worker.log')
        with log.open('xb') as stream:
            worker = subprocess.Popen([executable, '-B', str(Path(__file__).resolve()), '--repo-root',
                                       str(root), 'work', record['task_id'], record['assignment_id']],
                                      cwd=root, stdin=subprocess.DEVNULL, stdout=stream,
                                      stderr=subprocess.STDOUT, **options)
        record['owner'] = _owner(worker.pid)
    except (OSError, TaskError):
        record.update(state='failed', error_code='TASK_AGENT_FAILED')
    _save(path, record)


def _require_assignment_ref(record, approved):
    _require(record['approved_ref'] == approved, 'TASK_APPROVAL', 'assignment approved reference changed')


def _submit(root, path, task_id, approved):
    record = _read(path)
    if record:
        _require_assignment_ref(record, approved)
    if record is None or record['state'] == 'starting':
        with _locked(root):
            record = _read(path) or _new_record(root, path, task_id, approved)
            _require_assignment_ref(record, approved)
            if record['state'] == 'starting':
                _start_assignment(root, path, record)
    return _view(root, path, record)


def _pending_decisions(root):
    common = journal.git_common_directory(root)
    folder = common / STATES
    try:
        info = folder.lstat()
    except FileNotFoundError:
        return []
    _require(stat.S_ISDIR(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400,
             'TASK_PATH', 'assignment storage must be a local directory')
    results = []
    for entry in sorted(folder.glob('TASK-*.json')):
        if not valid_id(entry.stem):
            continue
        record = _read(journal.safe_path(common, f'{STATES}/{entry.name}'))
        if record and record['state'] == 'waiting_for_answer':
            _require(record['task_id'] == entry.stem, 'TASK_PATH', 'assignment record does not match its task')
            keys = ('task_id', 'assignment_id', 'approved_ref', 'branch_base')
            results.append({**{key: record[key] for key in keys}, **_pending_fields(record)})
    return results


def _uuid(value):
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def _answer_request():
    # The bridge writes JSON on stdin so the answer stays out of process arguments.
    limit = 16384
    raw = sys.stdin.buffer.read(limit + 1)
    message = 'invalid clarification response'
    _require(len(raw) <= limit, 'TASK_INPUT', message)
    request = _json_object(raw, 'TASK_INPUT', message)
    _require(request.keys() == {'assignment_id', 'decision_id', 'branch_base', 'answer'}
             and _uuid(request['assignment_id']) and _uuid(request['decision_id'])
             and isinstance(request['branch_base'], str) and valid_sha(request['branch_base'])
             and _bounded_text(request['answer'], ANSWER_TEXT_LIMIT), 'TASK_INPUT', message)
    return request


def _answered(record, request):
    decision = record.get('decision', {}) if record else {}
    _require(record and record['assignment_id'] == request['assignment_id']
             and record['branch_base'] == request['branch_base']
             and decision.get('decision_id') == request['decision_id'],
             'TASK_DECISION', 'respond to the exact pending question')
    if 'answer' in decision:
        _require(decision['answer'] == request['answer'], 'TASK_DECISION', 'a different response is already recorded')
        return True
    _require(record['state'] == 'waiting_for_answer', 'TASK_DECISION', 'assignment is not awaiting a response')
    return False


def _answer(root, path, request):
    record = _read(path)
    if _answered(record, request):
        return _view(root, path, record)
    with _locked(root):
        record = _read(path)
        if not _answered(record, request):
            _require_resumable(root, record)
            _agent_command()
            record['decision']['answer'] = request['answer']
            record.update(state='working', owner=_owner(os.getpid()))
            _save(path, record)
            _dispatch(root, path, record)
    return _view(root, path, record)


def _confirmed_proposal(path, request):
    record = _read(path)
    _require(record and record['assignment_id'] == request[0] and record['proposed_commit'] == request[1],
             'TASK_INTEGRATION', 'confirm the exact proposed commit for this assignment')
    return record


def _merge(root, path, record, head):
    proposal = record['proposed_commit']
    _require(head == record['started_main'], 'TASK_RACE', 'main advanced before confirmation')
    task = _task(root, record['task_id'], head)
    _require(task['status'] == 'in_progress' and task['approved_ref'] == record['approved_ref']
             and task['branch_base'] == record['branch_base']
             and journal.commit_sha(root, _branch(task)) == proposal,
             'TASK_RACE', 'task or proposal advanced before confirmation')
    journal._clean_main(root, head)
    journal.task_perimeter(root, task, proposal, proposal)
    tree = _git_bytes(root, 'merge-tree', '--write-tree', head, proposal).decode('ascii').strip()
    _require(journal._native_oid(root, tree), 'TASK_INTEGRATION', 'merge tree could not be computed')
    record['merge_tree'] = tree
    record['confirmation'] = dict(assignment_id=record['assignment_id'], proposed_commit=proposal,
                                  expected_main=head)
    _save(path, record)
    journal.git(root, 'merge', '--no-ff', '--no-overwrite-ignore', '--no-edit',
                '-m', f"Merge proposal for {record['task_id']}", proposal)
    head = journal._clean_main(root)
    _require(_confirmed_main(root, record, head) == head, 'TASK_RACE', 'published merge differs from confirmation')
    record['integrated_commit'] = head
    _save(path, record)
    return head


def _integrate(root, path, request):
    record = _confirmed_proposal(path, request)
    integrated = _confirmed_main(root, record, journal.commit_sha(root, MAIN))
    if not integrated:
        with _locked(root):
            record = _confirmed_proposal(path, request)
            head = journal.commit_sha(root, MAIN)
            integrated = _confirmed_main(root, record, head) or _merge(root, path, record, head)
    return dict(assignment_id=record['assignment_id'], proposed_commit=record['proposed_commit'],
                integrated_commit=integrated)


def _operation(root, args):
    if args.action == 'pending':
        return _pending_decisions(root)
    path = _record_path(root, args.task_id)
    if args.action == 'status':
        return _view(root, path, _read(path))
    if args.action == 'submit':
        return _submit(root, path, args.task_id, args.values[0])
    if args.action == 'answer':
        return _answer(root, path, _answer_request())
    return _integrate(root, path, args.values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', type=Path, required=True)
    parser.add_argument('action', choices=['status', 'submit', 'integrate', 'work', 'pending', 'answer'])
    parser.add_argument('task_id', nargs='?')
    parser.add_argument('values', nargs='*')
    args = parser.parse_args()
    root = args.repo_root.resolve()
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
                'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
        os.environ.pop(key, None)
    os.environ['GIT_NO_REPLACE_OBJECTS'] = '1'
    try:
        if args.action == 'work':
            path = _record_path(root, args.task_id)
            _work(root, path, args.values[0])
            return 0
        result = _operation(root, args)
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except TaskError as error:
        print(error, file=sys.stderr)
    except (OSError, ValueError, subprocess.SubprocessError):
        print('TASK_UNAVAILABLE: assignment state is unavailable', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
