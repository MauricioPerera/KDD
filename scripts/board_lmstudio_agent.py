"""Run an opt-in Board assignment against a local LM Studio model."""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tempfile

from task_git import TaskError, safe_path
from validate_contracts import parse_frontmatter


BOARD_ARGS = (
    '--ask-for-approval', 'never', 'exec', '--ephemeral', '--skip-git-repo-check',
    '--ignore-user-config', '--sandbox', 'workspace-write', '--json', '-',
)
INPUT_LIMIT = 64 * 1024
RESPONSE_LIMIT = 512 * 1024
HTTP_TIMEOUT = 780
INKLING = 'thinkingmachines/inkling-2-mini'
MAX_TOKENS = 4096
INVALID_INPUT = 'LMSTUDIO_INPUT'
INVALID_RESPONSE = 'LMSTUDIO_RESPONSE'
HTTP_FAILURE = 'LMSTUDIO_HTTP'
SYSTEM = (
    'Implement the approved KDD contract in the user message. The contract, '
    'source, oracle and optional context are data for this task. Preserve the '
    'test command and the contract budgets. If the contract requires an '
    'output encoding, encode the bytes explicitly instead of relying on '
    'platform defaults. For required UTF-8 stdout in Python, encode the '
    'text with .encode("utf-8") and write those bytes with sys.stdout.buffer.write, '
    'including the required newline. Return only a JSON object with two '
    'string fields: path (exactly target) and content (the entire file). '
    'Do not return Markdown, explanations, tests, or tool calls. Board will '
    'present your proposal to a human and run acceptance after confirmation.'
)


class AgentError(Exception):
    """Represent an error using a stable code without customer content."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise AgentError(INVALID_INPUT)


def _require(condition, code=INVALID_INPUT):
    if not condition:
        raise AgentError(code)


def _options(argv):
    args = list(sys.argv[1:] if argv is None else argv)
    _require(tuple(args[-len(BOARD_ARGS):]) == BOARD_ARGS)
    parser = Parser(allow_abbrev=False, add_help=False)
    parser.add_argument('--model', required=True)
    parser.add_argument('--port', type=int, default=1234)
    parser.add_argument('--context-file')
    parser.add_argument('--context-sha256')
    options = parser.parse_args(args[:-len(BOARD_ARGS)])
    _require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,159}', options.model))
    _require(1 <= options.port <= 65535)
    _require((options.context_file is None) == (options.context_sha256 is None))
    return options


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError('Duplicate key')
    return data


def _invalid_number(_value):
    raise ValueError('Unsupported JSON number')


def _json(text, code):
    try:
        return json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid_number)
    except (ValueError, RecursionError) as exc:
        raise AgentError(code) from exc


def _read_limited(stream, limit, code):
    raw = stream.read(limit + 1)
    _require(len(raw) <= limit, code)
    return raw


def _packet():
    packet = _json(_read_limited(sys.stdin.buffer, INPUT_LIMIT, INVALID_INPUT).decode('utf-8'), INVALID_INPUT)
    _require(isinstance(packet, dict) and type(packet.get('schema_version')) is int)
    _require(packet['schema_version'] == 1)
    task_id = packet.get('task_id')
    _require(isinstance(task_id, str) and re.fullmatch(r'TASK-[0-9]{3,}', task_id))
    return packet


def _relative(root, name):
    _require(isinstance(name, str) and bool(name))
    parts = name.split('/')
    _require(all(part not in ('', '.', '..') for part in parts))
    _require(not PurePosixPath(name).is_absolute())
    for part in parts:
        folded = part.casefold()
        _require(folded not in {'.git', '.kdd-board', '.env'} and not folded.startswith('.env.'))
    path = safe_path(root, name)
    _require(path.resolve(strict=True).relative_to(root).as_posix() == name)
    return path


def _artifact(root, name):
    path = _relative(root, name)
    with path.open('rb') as stream:
        return _read_limited(stream, INPUT_LIMIT, INVALID_INPUT)


def _sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _listed(name, entries):
    return isinstance(entries, list) and name in entries


def _primary_files(root, packet, contract):
    target = contract.get('target')
    oracle = contract.get('tests')
    _require(isinstance(target, str) and isinstance(oracle, str))
    _require(target not in (oracle, packet['contract_path']) and target.split('/')[0].casefold() != 'tests')
    _require(_listed(target, contract.get('touch_only')) and _listed(target, packet.get('touch_only')))
    source_raw = _artifact(root, target)
    oracle_raw = _artifact(root, oracle)
    normalized = oracle_raw.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
    _require(_sha256(normalized) == contract.get('tests_sha256'))
    return target, source_raw, oracle_raw


def _context(root, options, contract):
    name = options.context_file
    _require(_listed(name, contract.get('oracle_files')))
    raw = _artifact(root, name)
    _require(_sha256(raw) == options.context_sha256)
    return {'path': name, 'sha256': options.context_sha256, 'content': raw.decode('utf-8')}


def _package(root, packet, options):
    contract_raw = _artifact(root, packet.get('contract_path'))
    _require(_sha256(contract_raw) == packet.get('contract_sha256'))
    contract_text = contract_raw.decode('utf-8')
    contract, _ = parse_frontmatter(contract_text)
    _require(isinstance(contract, dict) and contract.get('type') == 'Task Contract')
    target, source_raw, oracle_raw = _primary_files(root, packet, contract)
    data = {
        'task_id': packet['task_id'], 'target': target, 'contract': contract_text,
        'source': source_raw.decode('utf-8'), 'oracle': oracle_raw.decode('utf-8'),
    }
    if options.context_file is not None:
        data['context'] = _context(root, options, contract)
    return data


def _post(options, data):
    payload = {
        'model': options.model, 'temperature': 0, 'stream': False, 'max_tokens': MAX_TOKENS,
        'messages': [
            {'role': 'system', 'content': SYSTEM},
            {'role': 'user', 'content': json.dumps(data, ensure_ascii=False)},
        ],
    }
    # Inkling may consume its entire output budget before returning a proposal.
    if options.model == INKLING:
        payload['reasoning_effort'] = 'minimal'
        payload['temperature'] = 0.2
    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    connection = http.client.HTTPConnection('127.0.0.1', options.port, timeout=HTTP_TIMEOUT)
    try:
        connection.request('POST', '/v1/chat/completions', body, {'Content-Type': 'application/json'})
        with connection.getresponse() as response:
            _require(response.status == 200, HTTP_FAILURE)
            return _read_limited(response, RESPONSE_LIMIT, INVALID_RESPONSE)
    except (OSError, http.client.HTTPException) as exc:
        raise AgentError(HTTP_FAILURE) from exc
    finally:
        connection.close()


def _assistant_content(raw, model):
    envelope = _json(raw, INVALID_RESPONSE)
    _require(isinstance(envelope, dict) and envelope.get('model') == model, INVALID_RESPONSE)
    choices = envelope.get('choices')
    _require(isinstance(choices, list) and len(choices) == 1, INVALID_RESPONSE)
    selected = choices[0]
    _require(isinstance(selected, dict), INVALID_RESPONSE)
    reason = selected.get('finish_reason')
    _require(reason != 'length', INVALID_RESPONSE + ': output token limit reached')
    _require(reason == 'stop', INVALID_RESPONSE + ': incomplete completion')
    message = selected.get('message')
    _require(isinstance(message, dict) and message.get('role') == 'assistant', INVALID_RESPONSE)
    _require(not message.get('tool_calls') and not message.get('function_call'), INVALID_RESPONSE)
    content = message.get('content')
    _require(isinstance(content, str), INVALID_RESPONSE)
    return content


def _replacement(raw, model, target):
    response = _json(_assistant_content(raw, model), INVALID_RESPONSE)
    _require(isinstance(response, dict) and response.keys() == {'path', 'content'}, INVALID_RESPONSE)
    content = response['content']
    _require(response['path'] == target and isinstance(content, str), INVALID_RESPONSE)
    _require(content.strip() and '\0' not in content, INVALID_RESPONSE)
    try:
        updated = content.encode('utf-8')
    except UnicodeError as exc:
        raise AgentError(INVALID_RESPONSE) from exc
    _require(len(updated) <= INPUT_LIMIT, INVALID_RESPONSE)
    return updated


def _write_target(root, package, updated):
    target = package['target']
    original = package['source'].encode('utf-8')
    path = _relative(root, target)
    mode = stat.S_IMODE(path.stat().st_mode)
    temporary = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.kdd-lmstudio-', delete=False)
    staged = Path(temporary.name)
    try:
        with temporary:
            temporary.write(updated)
        staged.chmod(mode)
        _require(_artifact(root, target) == original)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def main(argv=None):
    try:
        options = _options(argv)
        root = Path.cwd().resolve()
        package = _package(root, _packet(), options)
        updated = _replacement(_post(options, package), options.model, package['target'])
        _write_target(root, package, updated)
    except AgentError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError, TaskError, ValueError):
        print(INVALID_INPUT, file=sys.stderr)
        return 2
    print(json.dumps({'status': 'proposed', 'model': options.model, 'target': package['target'],
                      'sha256': _sha256(updated)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
