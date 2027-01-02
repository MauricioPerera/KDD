"""Bind managed test execution to explicit, inventoried test files.

Approved oracle code and the host are trusted; this is not a sandbox. Evidence
comes from controlled runners, never from arbitrary test stdout.
"""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from .oracle_inventory import inventory_paths, local_file
else:
    from oracle_inventory import inventory_paths, local_file


def declared_timeout(metadata, fallback=180):
    value = metadata.get('test_timeout', fallback)
    if isinstance(value, str) and value.isascii() and value.isdigit():
        value = int(value)
    if type(value) is not int or not 0 < value <= 3600:
        raise ValueError('test_timeout must be an integer in 1..3600')
    return value


def _tokens(command):
    if not isinstance(command, str) or not command:
        raise ValueError('test_command is required')
    tokens = shlex.split(command, posix=os.name != 'nt')
    if os.name == 'nt':
        tokens = [token[1:-1] if len(token) > 1 and token[0] == token[-1]
                  and token[0] in "\"'" else token for token in tokens]
    return tokens


def _python_names(tokens):
    if len(tokens) < 4 or tokens[1:3] != ['-m', 'unittest']:
        raise ValueError('Expected python -m unittest with explicit modules/files')
    executable = tokens[0]
    alias = re.fullmatch(r'python(?:(3)(?:\.(\d+))?)?(?:\.exe)?', executable, re.I)
    if alias:
        major, minor = alias.groups()
        if (major and int(major) != sys.version_info.major or
                minor and int(minor) != sys.version_info.minor):
            raise ValueError('Declared Python version does not match the managed runtime')
    else:
        if Path(executable).resolve() != Path(sys.executable).resolve():
            raise ValueError('Unrecognized Python executable')
    names = tokens[3:]
    files = [name if name.endswith('.py') else name.replace('.', '/') + '.py' for name in names]
    return names, files


def _windows_selection(metadata, root, inventory, names, files):
    if __package__:
        from .unittest_oracle_runner import windows_variant
    else:
        from unittest_oracle_runner import windows_variant
    primary = metadata['tests']
    variant = windows_variant(root, primary)
    if metadata['test_runner'] != 'python-unittest' or metadata.get('tests_sha256') != variant.seal:
        raise ValueError('Windows variant does not match the sealed primary')
    native = variant.native
    if metadata['windows_oracle'] != native or native not in inventory or native in files:
        raise ValueError('Expected the inventoried Windows variant exactly once')
    if not local_file(root, native).is_file():
        raise ValueError('Missing Windows oracle: ' + native)
    if sys.platform != 'win32':
        return names, files
    # Keep every declared module. The companion must supply its own file receipt.
    return ['--windows-variant', primary, *names], [*files, native]


def _selections(runner, tokens):
    if runner == 'python-unittest':
        return _python_names(tokens)
    if runner == 'node-test':
        if len(tokens) < 3 or tokens[0] not in ('node', 'node.exe') or tokens[1] != '--test':
            raise ValueError('Expected node --test with explicit files')
        return tokens[2:], tokens[2:]
    raise ValueError('Unsupported or missing test_runner')


def _invocation(metadata, root):
    inventory = inventory_paths(metadata, required=True)
    tokens = _tokens(metadata.get('test_command'))
    runner = metadata.get('test_runner')
    names, files = _selections(runner, tokens)
    if metadata['tests'] not in files or len(set(files)) != len(files):
        raise ValueError('Command must include the declared oracle exactly once')
    for name in files:
        if name.startswith('-'):
            raise ValueError('Runner options are not test file selections')
        if name not in inventory or not local_file(root, name).is_file():
            raise ValueError('Selected test is not an inventoried regular file: ' + name)
    if 'windows_oracle' in metadata:
        names, files = _windows_selection(metadata, root, inventory, names, files)
    return runner, names, files


def _command(runner, names, root, temp, interpreter, *, record_ids=False):
    scripts = Path(__file__).resolve().parent
    if runner == 'python-unittest':
        utf8 = ['-X', 'utf8'] if interpreter is not None else []
        options = ['--record-ids'] if record_ids else []
        return [interpreter or sys.executable, '-I', '-B', *utf8, '-X', 'pycache_prefix=' + str(temp / 'cache'),
                str(scripts / 'unittest_oracle_runner.py'), str(root), str(temp / 'result.json'), *options, *names]
    node = shutil.which('node')
    if not node:
        raise ValueError('Node runtime not found')
    return [node, '--test', '--test-reporter=' + (scripts / 'node_oracle_reporter.mjs').as_uri(), *names]


def _node_summaries(stdout):
    summaries = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    return {item['file']: item for item in summaries}


def _failed_node_counts(stdout, oracle):
    try:
        counts = _node_summaries(stdout)[str(oracle)]['counts']
        totals = {name: counts[name] for name in ('passed', 'failed')}
    except (ValueError, KeyError, TypeError):
        return None
    if all(type(count) is int and count >= 0 for count in totals.values()):
        return totals


def _evidence(runner, completed, temp, *, record_ids=False):
    if runner == 'python-unittest':
        return json.loads((temp / 'result.json').read_text(encoding='utf-8'))
    summaries = _node_summaries(completed.stdout)
    evidence = {'files': {name: {'executed': item['counts']['passed'],
                                 'skipped': item['counts']['skipped'] + item['counts']['todo'],
                                 'ok': item['success']}
                          for name, item in summaries.items()}}
    if record_ids:
        evidence['case_ids'] = {name: item['case_ids'] for name, item in summaries.items()}
    return evidence


def _verified_count(evidence, files, root):
    total = 0
    for name in files:
        item = evidence['files'].get(str((root / name).resolve()))
        if not isinstance(item, dict) or item.get('ok') is not True or item.get('skipped') != 0:
            raise ValueError('Missing, failed or omitted oracle cases: ' + name)
        count = item.get('executed')
        if type(count) is not int or count < 1:
            raise ValueError('Oracle executed zero test cases: ' + name)
        total += count
    return total


def _verified_ids(evidence, files, root):
    expected = {str((root / name).resolve()) for name in files}
    recorded = evidence['files']
    unexpected = sorted(recorded.keys() - expected)
    if unexpected:
        raise ValueError('Unexpected test case source: ' + ', '.join(unexpected))
    case_ids = evidence.get('case_ids')
    if not isinstance(case_ids, dict) or case_ids.keys() != expected:
        raise ValueError('Missing or invalid oracle case IDs')
    ids = []
    for path, identities in case_ids.items():
        if (not isinstance(identities, list) or len(identities) != recorded[path]['executed']
                or any(not isinstance(value, str) or not value.strip() for value in identities)):
            raise ValueError('Invalid oracle case IDs: ' + path)
        ids.extend(identities)
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate oracle case IDs')
    return sorted(ids)


def _result():
    return {'exit_code': None, 'ok': False, 'error': None,
            'stdout': '', 'stderr': '', 'executed_tests': 0}


def _execute(selection, root, timeout, run, result, *, record_ids=False):
    runner, names, files, interpreter = selection
    with tempfile.TemporaryDirectory(prefix='kdd-oracle-') as directory:
        temp = Path(directory)
        env = dict(os.environ)
        env.pop('NODE_OPTIONS', None)
        env.pop('KDD_NODE_ORACLE_RECORD_IDS', None)
        if record_ids and runner == 'node-test':
            env['KDD_NODE_ORACLE_RECORD_IDS'] = '1'
        if interpreter is not None:
            env['PYTHONUTF8'] = '1'
        argv = _command(runner, names, root, temp, interpreter, record_ids=record_ids)
        result['instrumented_argv'] = argv
        completed = run(argv, cwd=root, env=env, capture_output=True, text=True,
                        encoding='utf-8', errors='replace', timeout=timeout)
        result.update(exit_code=completed.returncode, process_exit_code=completed.returncode,
                      stdout=completed.stdout, stderr=completed.stderr)
        if not completed.returncode:
            evidence = _evidence(runner, completed, temp, record_ids=record_ids)
            result['executed_tests'] = _verified_count(evidence, files, root)
            if record_ids:
                result['case_ids'] = _verified_ids(evidence, files, root)
            result.update(ok=True, evidence=evidence)
        elif runner == 'node-test' and len(files) == 1:
            counts = _failed_node_counts(completed.stdout, (root / files[0]).resolve())
            if counts is not None:
                result['diagnostic_counts'] = counts
    return result


def _managed_oracle(metadata, repo_root, timeout, run, id_options):
    record_ids, allow_node_ids = id_options
    result = _result()
    try:
        root = Path(repo_root).resolve(strict=True)
        runner, names, files = _invocation(metadata, root)
        if record_ids and runner != 'python-unittest' and not allow_node_ids:
            raise ValueError('Oracle receipts require python-unittest')
        result['runtime_version'] = sys.version.split()[0] if runner == 'python-unittest' else None
        return _execute((runner, names, files, None), root, timeout, run, result,
                        record_ids=record_ids)
    except subprocess.TimeoutExpired:
        result['error'] = 'timeout'
    except (ValueError, OSError, KeyError, TypeError) as exc:
        result.update(exit_code=1, error=str(exc))
    return result


def execute_oracle(metadata, repo_root, timeout=180, *, record_ids=False, allow_node_ids=False):
    """Return fail-closed execution results and counts from managed runners."""
    return _managed_oracle(metadata, repo_root, timeout, subprocess.run, (record_ids, allow_node_ids))


def execute_acceptance_oracle(metadata, repo_root, timeout, run):
    """Record Python or Node case IDs using the acceptance caller's executor."""
    return _managed_oracle(metadata, repo_root, timeout, run or subprocess.run, (True, True))


def execute_task_oracle(runner, interpreter, oracle, repo_root, timeout, run):
    """Instrument explicit files using the caller's interpreter and process runner."""
    root = Path(repo_root).resolve(strict=True)
    files = [oracle] if isinstance(oracle, str) else oracle
    for name in files:
        if not local_file(root, name).is_file():
            raise ValueError('Task oracle is not a regular file: ' + name)
    return _execute((runner, files, files, interpreter), root, timeout, run, _result())
