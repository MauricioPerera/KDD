"""Official task state is committed on main; task branches contain the work."""
from contextlib import contextmanager
from contextvars import ContextVar
import fnmatch
from functools import partial
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import tempfile
from typing import NamedTuple

import task_evidence as proof
from task_model import TaskError, new_task, parse_task, render_task, task_path, valid_sha, validate_transition
from validate_contracts import parse_frontmatter, validate_file


_OBJECT_CACHE = ContextVar('kdd_git_objects', default=None)
BOARD_ACCEPTANCE = ContextVar('kdd_board_acceptance', default=None)
_JOURNAL_BATCH_SIZE = 32


class _MutationContext(NamedTuple):
    head: str
    options: dict


class _PerimeterContext(NamedTuple):
    base: str
    tip: str
    tested: str


class _AcceptancePlan(NamedTuple):
    identity: dict
    policy_bytes: bytes
    files: tuple
    checks: frozenset


@contextmanager
def object_cache():
    if _OBJECT_CACHE.get() is not None:
        yield
        return
    token = _OBJECT_CACHE.set({})
    try:
        yield
    finally:
        _OBJECT_CACHE.reset(token)


def _key(root, kind, revision, *parts):
    try:
        current = os.stat(root)
    except OSError:
        current = None
    if current is not None and stat.S_ISDIR(current.st_mode) and current.st_dev and current.st_ino:
        identity = ('directory', current.st_dev, current.st_ino, current.st_ctime_ns)
    else:
        identity = str(Path(root).resolve())
    return (identity, kind, revision, *parts)


def _output(root, args, *, run=None):
    try:
        execute = run or subprocess.run
        result = execute(['git', '--literal-pathspecs', '-C', str(root), *args],
                                capture_output=True, text=True, encoding='utf-8', timeout=30)
    except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
        raise TaskError('TASK_GIT: ' + str(exc)) from exc
    if result.returncode:
        raise TaskError('TASK_GIT: ' + result.stderr.strip())
    return result.stdout


def git(root, *args):
    return _output(root, args).strip()


def _native_oid(root, ref):
    if not valid_sha(ref):
        return False
    cache = _OBJECT_CACHE.get()
    key = _key(root, 'object-format', '')
    try:
        if cache is not None and key in cache:
            algorithm = cache[key]
        else:
            algorithm = git(root, 'rev-parse', '--show-object-format')
            if cache is not None:
                cache[key] = algorithm
    except TaskError:
        return False
    return len(ref) == {'sha1': 40, 'sha256': 64}.get(algorithm)


def _commit_with_uninitialized_format(root, ref, cache, key):
    format_key = _key(root, 'object-format', '')
    try:
        fields = git(root, 'rev-parse', '--show-object-format', '--verify',
                     '--end-of-options', ref + '^{commit}').splitlines()
    except TaskError:
        fields = []
    if (len(fields) == 2 and valid_sha(fields[1])
            and len(fields[1]) == {'sha1': 40, 'sha256': 64}.get(fields[0])):
        cache[format_key] = fields[0]
        cache[_key(root, 'commit', fields[1])] = fields[1]
        if valid_sha(ref) and len(ref) == len(fields[1]):
            cache[key] = fields[1]
        return fields[1]
    return git(root, 'rev-parse', '--verify', '--end-of-options', ref + '^{commit}')


def commit_sha(root, ref):
    cache = _OBJECT_CACHE.get()
    if cache is None:
        return git(root, 'rev-parse', '--verify', '--end-of-options', ref + '^{commit}')
    key = _key(root, 'commit', ref)
    if _key(root, 'object-format', '') not in cache:
        return _commit_with_uninitialized_format(root, ref, cache, key)
    immutable = _native_oid(root, ref)
    if cache is not None and immutable and key in cache:
        return cache[key]
    revision = git(root, 'rev-parse', '--verify', '--end-of-options', ref + '^{commit}')
    if cache is not None:
        cache[_key(root, 'commit', revision)] = revision
        if immutable:
            cache[key] = revision
    return revision


def blob(root, ref, path):
    return blobs(root, ref, [path])[path]


def _batch_blobs(root, revision, names):
    specifications = [revision + ':' + name for name in names]
    if any(any(c in spec for c in '\r\n\0') for spec in specifications):
        raise TaskError('TASK_PATH: invalid batch object path')
    try:
        result = subprocess.run(['git', '-C', str(root), 'cat-file', '--batch'],
                                input=('\n'.join(specifications) + '\n').encode('utf-8'),
                                capture_output=True, timeout=30, check=False)
        if result.returncode:
            raise TaskError('TASK_GIT: batch read failed')
        offset, values = 0, {}
        for name in names:
            end = result.stdout.find(b'\n', offset)
            header = result.stdout[offset:end].split() if end >= 0 else []
            if (len(header) != 3 or header[1] != b'blob' or not header[2].isdigit()
                    or not valid_sha(header[0].decode('ascii'))):
                raise TaskError('TASK_GIT: missing or invalid blob: ' + name)
            size, offset = int(header[2]), end + 1
            if result.stdout[offset + size:offset + size + 1] != b'\n':
                raise TaskError('TASK_GIT: truncated batch blob')
            value = result.stdout[offset:offset + size].decode('utf-8')
            values[name] = value.replace('\r\n', '\n').replace('\r', '\n')
            offset += size + 1
        if offset != len(result.stdout):
            raise TaskError('TASK_GIT: unexpected batch output')
        return values
    except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
        raise TaskError('TASK_GIT: ' + str(exc)) from exc


def _reuse_cached_blob_objects(root, revision, names, cache):
    for name in names:
        key = _key(root, 'blob', revision, name)
        oid = (cache.get(_key(root, 'regular-path', revision, name))
               or cache.get(_key(root, 'blob-path', revision, name)))
        content_key = _key(root, 'blob-object', oid)
        if key not in cache and oid and content_key in cache:
            cache[key] = cache[content_key]


def _remember_blob_objects(root, revision, values, cache):
    for name, value in values.items():
        cache[_key(root, 'blob', revision, name)] = value
        oid = (cache.get(_key(root, 'regular-path', revision, name))
               or cache.get(_key(root, 'blob-path', revision, name)))
        if oid:
            cache[_key(root, 'blob-object', oid)] = value


def blobs(root, ref, names):
    if not names:
        return {}
    revision = ref if _native_oid(root, ref) else commit_sha(root, ref)
    cache = _OBJECT_CACHE.get()
    names = list(dict.fromkeys(names))
    if cache is not None:
        _reuse_cached_blob_objects(root, revision, names, cache)
    missing = [name for name in names if cache is None or _key(root, 'blob', revision, name) not in cache]
    values = _batch_blobs(root, revision, missing) if missing else {}
    if cache is not None:
        _remember_blob_objects(root, revision, values, cache)
        return {name: cache[_key(root, 'blob', revision, name)] for name in names}
    return values


def _cacheable_git_path(name):
    try:
        _relative_parts(name)
    except TaskError:
        return False
    return PurePosixPath(name).as_posix() == name and not any(c in name for c in '\r\n')


def _structured_directory(directory):
    return (isinstance(directory, str) and _cacheable_git_path(directory)
            and not directory[0].isspace())


def _object_paths(root, revision, output):
    names, objects = [], {}
    for record in filter(None, output.split('\0')):
        header, separator, name = record.partition('\t')
        fields = header.split()
        if not separator or len(fields) != 3 or not valid_sha(fields[2]):
            raise TaskError('TASK_GIT: invalid tree inventory')
        if not name:
            continue
        names.append(name)
        if name in objects:
            objects[name] = None
        else:
            objects[name] = fields[2] if fields[1] == 'blob' else None
    cache = _OBJECT_CACHE.get()
    # Inventory OIDs identify bytes; they do not certify regular file modes.
    for name, oid in objects.items():
        if oid and _cacheable_git_path(name):
            cache[_key(root, 'blob-path', revision, name)] = oid
    return sorted(names)


def paths(root, ref, directory):
    cache = _OBJECT_CACHE.get()
    key = _key(root, 'paths', ref, directory)
    immutable = cache is not None and _native_oid(root, ref)
    if cache is not None and immutable and key in cache:
        return list(cache[key])
    structured = immutable and _structured_directory(directory)
    options = [] if structured else ['--name-only']
    output = git(root, 'ls-tree', '-r', *options, '-z', ref, '--', directory)
    result = (_object_paths(root, ref, output) if structured else
              sorted(filter(None, output.split('\0'))))
    if cache is not None and immutable:
        cache[key] = tuple(result)
    return result


def _ancestor_key(root, before, after, cache):
    if cache is not None and _native_oid(root, before) and _native_oid(root, after):
        return _key(root, 'ancestor', before, after)
    return None


def _remember_git_commits(root, revisions):
    """Remember only the commit column of successful typed Git walks."""
    cache = _OBJECT_CACHE.get()
    if cache is None:
        return
    width = {'sha1': 40, 'sha256': 64}.get(cache.get(_key(root, 'object-format', '')))
    if width is None:
        return
    # A parent OID in a header does not certify an existing commit object.
    for revision in revisions:
        if valid_sha(revision) and len(revision) == width:
            cache[_key(root, 'commit', revision)] = revision


def _raw_object_record(output, offset, specification):
    end = output.find(b'\n', offset)
    if end < 0:
        raise TaskError('TASK_GIT: truncated object header')
    header = output[offset:end]
    if header == (specification + ' missing').encode('utf-8'):
        return None, end + 1
    fields = header.split()
    if (len(fields) != 3 or not valid_sha(fields[0].decode('ascii'))
            or not fields[2].isdigit()):
        raise TaskError('TASK_GIT: invalid object header')
    start, size = end + 1, int(fields[2])
    if output[start + size:start + size + 1] != b'\n':
        raise TaskError('TASK_GIT: truncated object content')
    record = fields[1], fields[0].decode('ascii'), output[start:start + size]
    return record, start + size + 1


def _raw_objects(root, specifications, *, no_replace=False):
    if not specifications:
        return {}
    options = ['--no-replace-objects'] if no_replace else []
    try:
        result = subprocess.run(['git', *options, '-C', str(root), 'cat-file', '--batch'],
            input=('\n'.join(specifications) + '\n').encode('utf-8'),
            capture_output=True, timeout=30, check=False)
        if result.returncode:
            raise TaskError('TASK_GIT: object batch failed')
        offset, records = 0, {}
        for specification in specifications:
            record, offset = _raw_object_record(result.stdout, offset, specification)
            records[specification] = record
        if offset != len(result.stdout):
            raise TaskError('TASK_GIT: unexpected object batch output')
        return records
    except (OSError, UnicodeError, subprocess.SubprocessError) as error:
        raise TaskError('TASK_GIT: ' + str(error)) from error


def _flat_task_tree(record, width):
    if record is None:
        raise ValueError('task tree unavailable')
    kind, _, content = record
    if kind != b'tree':
        raise ValueError('task inventory is not a tree')
    offset, entries = 0, {}
    while offset < len(content):
        end = content.find(b'\0', offset)
        if end < 0 or end + 1 + width > len(content):
            raise ValueError('truncated tree entry')
        mode, separator, raw_name = content[offset:end].partition(b' ')
        name = raw_name.decode('utf-8')
        if (not separator or mode not in (b'100644', b'100755', b'120000')
                or '/' in name or not _cacheable_git_path(name) or name in entries):
            raise ValueError('unsupported task tree entry')
        entries[name] = content[end + 1:end + 1 + width].hex()
        offset = end + 1 + width
    return {'knowledge/tasks/' + name: oid for name, oid in entries.items()}


def _task_inventory_values(root, inventories, cache):
    wanted = {oid for entries in inventories.values() for name, oid in entries.items()
              if name.endswith('.md') and PurePosixPath(name).name != 'index.md'}
    missing = sorted(oid for oid in wanted if _key(root, 'blob-object', oid) not in cache)
    records = _raw_objects(root, missing)
    values = {}
    for oid in wanted:
        key = _key(root, 'blob-object', oid)
        if key in cache:
            values[oid] = cache[key]
            continue
        record = records[oid]
        if record is None or record[:2] != (b'blob', oid):
            raise ValueError('task entry is not an available blob')
        values[oid] = record[2].decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    return values


def _store_task_inventories(root, inventories, values, cache):
    for oid, value in values.items():
        cache[_key(root, 'blob-object', oid)] = value
    for revision, entries in inventories.items():
        cache[_key(root, 'paths', revision, 'knowledge/tasks')] = tuple(sorted(entries))
        for name, oid in entries.items():
            cache[_key(root, 'blob-path', revision, name)] = oid


def _prefetch_task_nodes(root, revisions):
    cache = _OBJECT_CACHE.get()
    if cache is None:
        return False
    width = {'sha1': 20, 'sha256': 32}.get(cache.get(_key(root, 'object-format', '')))
    if width is None or any(cache.get(_key(root, 'commit', ref)) != ref for ref in revisions):
        return False
    pending = list(dict.fromkeys(ref for ref in revisions
                   if _key(root, 'paths', ref, 'knowledge/tasks') not in cache))
    if not pending:
        return True
    try:
        specifications = [ref + ':knowledge/tasks' for ref in pending]
        records = _raw_objects(root, specifications)
        # A missing path does not prove an empty tree; retain its serial read.
        inventories = {ref: _flat_task_tree(records[spec], width)
                       for ref, spec in zip(pending, specifications) if records[spec] is not None}
        values = _task_inventory_values(root, inventories, cache)
    except (TaskError, ValueError, UnicodeError):
        # Unsupported or invalid batches leave every original serial check intact.
        return False
    _store_task_inventories(root, inventories, values, cache)
    return True


def _history_metadata_groups(root, revisions):
    groups = {}
    for revision in revisions:
        try:
            tasks = read_tasks(root, revision)
        except (TaskError, ValueError, KeyError):
            continue
        for task in tasks.values():
            if task['status'] == 'backlog':
                continue
            tested = task['verified_ref'] if task['status'] == 'done' else revision
            identity = task['approved_ref'], task['contract']
            groups.setdefault(identity, set()).add(tested)
    return groups


def _prefetch_history_contract(root, identity, revisions):
    approved, contract = identity
    references = list(dict.fromkeys([approved, *sorted(revisions)]))
    if not all(_native_oid(root, ref) for ref in references):
        return False
    if any(commit_sha(root, ref) != ref for ref in references):
        return False
    metadata, _ = parse_frontmatter(blob(root, approved, contract))
    names = contract, metadata['tests'], metadata['target']
    return _prefetch_metadata(root, references, names)


def _prefetch_history_metadata(root, revisions):
    for identity, tested in _history_metadata_groups(root, revisions).items():
        try:
            _prefetch_history_contract(root, identity, tested)
        except (TaskError, ValueError, TypeError, KeyError):
            # Fetching bytes never approves a contract or replaces its validation.
            continue


def ancestor(root, before, after):
    cache = _OBJECT_CACHE.get()
    key = _ancestor_key(root, before, after, cache)
    if cache is not None and key is not None and key in cache:
        return True
    try:
        git(root, 'merge-base', '--is-ancestor', before, after)
        if cache is not None and key is not None:
            cache[key] = True
        return True
    except TaskError:
        return False


def _chain_rows(root, refs):
    # This auxiliary DAG walk is separate from the journal's first-parent list.
    output = git(root, 'log', '--max-count=2048', '--boundary', '--format=%H %P',
                 '--no-patch', '--no-show-signature', '--topo-order',
                 refs[1], refs[2], '^' + refs[0])
    rows = {}
    for line in output.splitlines():
        revision, *parents = line.split()
        revision = revision.removeprefix('-')
        if (not valid_sha(revision) or revision in rows
                or any(not valid_sha(parent) for parent in parents)):
            raise ValueError('invalid ancestry proof rows')
        rows[revision] = parents
    return rows


def _chain_reaches(rows, before, after):
    pending, visited = [after], set()
    while pending:
        revision = pending.pop()
        if revision == before:
            return True
        if revision not in visited:
            visited.add(revision)
            pending.extend(rows.get(revision, ()))
    return False


def _serial_chain(root, refs):
    first = ancestor(root, refs[0], refs[1])
    return first, ancestor(root, refs[1], refs[2]) if first else None


def _chain_ancestry(root, before, middle, after):
    refs = before, middle, after
    cache = _OBJECT_CACHE.get()
    if len(set(refs)) != 3 or not all(valid_sha(ref) for ref in refs):
        return _serial_chain(root, refs)
    pairs = list(zip(refs, refs[1:]))
    keys = [_key(root, 'ancestor', first, second) for first, second in pairs]
    if cache is not None and any(key in cache for key in keys):
        return _serial_chain(root, refs)
    try:
        rows = _chain_rows(root, refs)
        complete = (all(ref in rows for ref in refs)
                    and all(_chain_reaches(rows, first, second) for first, second in pairs))
    except (TaskError, ValueError):
        complete = False
    if not complete:
        return _serial_chain(root, refs)
    if cache is not None:
        # Only the three requested endpoints were certified as actual rows.
        _remember_git_commits(root, refs)
        for key in keys:
            cache[key] = True
    return True, True


def _relative_parts(relative):
    parts = PurePosixPath(relative).parts
    if not parts or relative.startswith('/') or any(p in ('.', '..') for p in parts):
        raise TaskError('TASK_PATH: exact relative path required')
    if any(c in relative for c in '\\:\0'):
        raise TaskError('TASK_PATH: invalid path')
    return parts


def safe_path(root, relative):
    parts = _relative_parts(relative)
    path = Path(root).joinpath(*parts)
    component = Path(root)
    for index, part in enumerate(parts):
        component = component / part
        try:
            info = component.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise TaskError('TASK_PATH: symlinks and reparse points are not supported')
        if index < len(parts) - 1:
            if not stat.S_ISDIR(info.st_mode):
                raise TaskError('TASK_PATH: ancestor must be a directory')
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise TaskError('TASK_PATH: expected a regular file with one hardlink')
    if not path.resolve().is_relative_to(Path(root).resolve()):
        raise TaskError('TASK_PATH: path escapes repository')
    return path


def _regular_paths(output):
    records = {}
    for record in filter(None, output.split('\0')):
        header, separator, path = record.partition('\t')
        fields = header.split()
        if (not separator or path in records or len(fields) != 3
                or fields[0] not in ('100644', '100755') or fields[1] != 'blob'
                or not valid_sha(fields[2])):
            raise TaskError('TASK_PATH: expected a regular Git blob: ' + path)
        records[path] = fields[2]
    return records


def _committed_paths(root, revision, names):
    for name in names:
        _relative_parts(name)
    revision = revision if _native_oid(root, revision) else commit_sha(root, revision)
    cache = _OBJECT_CACHE.get()
    missing = [name for name in names
               if cache is None or _key(root, 'regular-path', revision, name) not in cache]
    if not missing:
        return
    records = _regular_paths(git(root, 'ls-tree', '-z', revision, '--', *missing))
    if set(records) != set(missing):
        raise TaskError('TASK_PATH: missing regular Git file')
    if cache is not None:
        for name in missing:
            oid = records[name]
            cache[_key(root, 'regular-path', revision, name)] = oid
            content_key = _key(root, 'blob', revision, name)
            if content_key in cache:
                cache[_key(root, 'blob-object', oid)] = cache[content_key]


def _metadata_requests(root, revisions, names, cache):
    requests = []
    for ref in revisions:
        _reuse_cached_blob_objects(root, ref, names[:2], cache)
        for name in names:
            content = name in names[:2] and _key(root, 'blob', ref, name) not in cache
            regular = _key(root, 'regular-path', ref, name) not in cache
            if regular or content:
                requests.append((ref, name, content))
    return requests


def _metadata_record(output, offset, request):
    end = output.find(b'\n', offset)
    if end < 0:
        raise TaskError('TASK_GIT: truncated metadata header')
    header = output[offset:end]
    if header == (request[0] + ':' + request[1] + ' missing').encode('utf-8'):
        return None, end + 1
    fields = header.split()
    if (len(fields) != 4 or not valid_sha(fields[0].decode('ascii'))
            or not fields[2].isdigit()):
        raise TaskError('TASK_GIT: invalid metadata header')
    if fields[1] != b'blob' or fields[3] not in (b'100644', b'100755'):
        return None, end + 1
    start, size = end + 1, int(fields[2])
    body = None
    if request[2]:
        if output[start + size:start + size + 1] != b'\n':
            raise TaskError('TASK_GIT: truncated metadata content')
        body, start = output[start:start + size], start + size + 1
    return (*request[:2], fields[0].decode('ascii'), body), start


def _metadata_unsupported(stderr):
    first = stderr.splitlines()[0] if stderr.splitlines() else b''
    return (first.endswith(b'unknown format element: objectmode') or
            first == b'fatal: bad cat-file format: %(objectmode)' or
            (b'unknown option' in first and b'batch-command' in first))


def _read_metadata(root, requests, *, no_replace=False):
    commands = [('contents ' if content else 'info ') + ref + ':' + name
                for ref, name, content in requests]
    options = ['--no-replace-objects'] if no_replace else []
    try:
        result = subprocess.run(['git', *options, '-C', str(root), 'cat-file',
            '--batch-command=%(objectname) %(objecttype) %(objectsize) %(objectmode)', '--buffer'],
            input=('\n'.join(commands) + '\nflush\n').encode('utf-8'),
            env=dict(os.environ, LC_ALL='C'), capture_output=True, timeout=30, check=False)
        if result.returncode:
            if _metadata_unsupported(result.stderr):
                return False
            raise TaskError('TASK_GIT: ' + result.stderr.decode('utf-8', errors='replace').strip())
        records, offset = [], 0
        for request in requests:
            record, offset = _metadata_record(result.stdout, offset, request)
            if record is None:
                return None
            records.append(record)
        if offset != len(result.stdout):
            raise TaskError('TASK_GIT: unexpected metadata output')
        return records
    except (OSError, UnicodeError, subprocess.SubprocessError) as error:
        raise TaskError('TASK_GIT: ' + str(error)) from error


def _store_metadata(root, cache, records):
    # Decode everything before extending the cache. Failed/ambiguous batches
    # leave the original serial checks responsible for their first error.
    try:
        values = [(ref, name, oid, None if body is None else
                   body.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n'))
                  for ref, name, oid, body in records]
    except UnicodeError as error:
        raise TaskError('TASK_GIT: ' + str(error)) from error
    for ref, name, oid, content in values:
        cache[_key(root, 'regular-path', ref, name)] = oid
        if content is None:
            content = cache.get(_key(root, 'blob', ref, name))
        if content is not None:
            _remember_blob_objects(root, ref, {name: content}, cache)


def _prefetch_metadata(root, revisions, names):
    cache = _OBJECT_CACHE.get()
    support = _key(root, 'metadata-mode-support', '')
    if cache is None or cache.get(support) is False:
        return False
    if any(PurePosixPath(name).as_posix() != name or
           any(c in name for c in '\r\n\0') for name in names):
        return False
    for name in names:
        _relative_parts(name)
    if not all(_native_oid(root, ref) for ref in revisions):
        return False
    requests = _metadata_requests(root, revisions, names, cache)
    if not requests:
        return True
    records = _read_metadata(root, requests)
    if records is False:
        cache[support] = False
    if records is False or records is None:
        return False
    _store_metadata(root, cache, records)
    return True


def _metadata_paths(root, data, metadata, revision):
    names = (data['contract'], metadata['tests'], metadata['target'])
    revisions = (data['approved_ref'], revision)
    if _prefetch_metadata(root, revisions, names):
        return
    for ref in revisions:
        _committed_paths(root, ref, names)
        if _OBJECT_CACHE.get() is not None:
            blobs(root, ref, names[:2])


def _artifact_path(root, relative, committed_only):
    if not committed_only:
        safe_path(root, relative)


def read_nodes(root, ref='main'):
    with object_cache():
        return _read_nodes(root, ref)


def _read_nodes(root, ref):
    revision = commit_sha(root, ref)
    names = [name for name in paths(root, revision, 'knowledge/tasks')
             if name.endswith('.md') and PurePosixPath(name).name != 'index.md']
    return _task_records(blobs(root, revision, names))


def _task_records(contents):
    records = {}
    for name, text in contents.items():
        data, body = parse_task(text, name)
        if name != task_path(data['task_id']):
            raise TaskError('TASK_PATH: nested task records are unsupported')
        records[data['task_id']] = (data, body)
    return records


def read_tasks(root, ref='main'):
    return {key: pair[0] for key, pair in read_nodes(root, ref).items()}


def history(root, task_id):
    with object_cache():
        return _history(root, task_id)


def _history(root, task_id):
    path = task_path(task_id)
    if task_id not in read_tasks(root):
        raise TaskError('TASK_MISSING: ' + task_id)
    revisions = _journal_revisions(root, 'main', path)
    _remember_git_commits(root, revisions)
    return [_journal_entry(revision, path, blob(root, revision, path)) for revision in revisions]


def _journal_revisions(root, ref, path):
    return git(root, 'log', '--topo-order', '--reverse', '--format=%H', ref, '--', path).splitlines()


def _journal_entry(revision, path, content):
    data, _ = parse_task(content, path)
    return {'commit': revision, 'status': data['status'], 'reason': data['reason']}


def _journal_blob(record, path):
    if record is None or record[0] != b'blob':
        raise TaskError('TASK_GIT: missing or invalid blob: ' + path)
    try:
        return record[2].decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    except UnicodeError as error:
        raise TaskError('TASK_GIT: ' + str(error)) from error


def _snapshot_journal(root, ref, path):
    revisions = _journal_revisions(root, ref, path)
    entries = []
    for offset in range(0, len(revisions), _JOURNAL_BATCH_SIZE):
        batch = revisions[offset:offset + _JOURNAL_BATCH_SIZE]
        specifications = [revision + ':' + path for revision in batch]
        records = _raw_objects(root, specifications)
        entries.extend(_journal_entry(revision, path, _journal_blob(records[name], path))
                       for revision, name in zip(batch, specifications))
    return entries


def snapshot(root, task_id, *, acceptance_context=False):
    """Return a task and its journal from one observed commit of main."""
    with object_cache():
        revision = commit_sha(root, 'refs/heads/main' if acceptance_context else 'main')
        nodes = _read_nodes(root, revision)
        path = task_path(task_id)
        if task_id not in nodes:
            raise TaskError('TASK_MISSING: ' + task_id)
        task = nodes[task_id][0]
        result = {'task': task, 'journal': _snapshot_journal(root, revision, path)}
        if acceptance_context:
            metadata = {}
            if task['approved_ref']:
                text = _approved_contract_text(root, task['approved_ref'], task['contract'])
                metadata, _ = parse_frontmatter(text)
            result.update(observed_commit=revision, requires_acceptance='acceptance_policy' in metadata)
        return result


def _checked_main(root, toplevel, expected):
    if Path(toplevel).resolve() != root:
        raise TaskError('TASK_MAIN: run mutations from the repository root on main')
    records = git(root, 'status', '--porcelain=v2', '--branch', '-z',
                  '--untracked-files=all').split('\0')
    headers = {}
    dirty = False
    for record in filter(None, records):
        if not dirty and record.startswith('# '):
            key, separator, value = record[2:].partition(' ')
            if not separator or key in headers:
                raise TaskError('TASK_MAIN: invalid Git branch metadata')
            headers[key] = value
        else:
            dirty = True
    head = headers.get('branch.oid', '')
    if headers.get('branch.head') != 'main' or not valid_sha(head):
        raise TaskError('TASK_MAIN: run mutations from an existing main commit')
    if dirty:
        raise TaskError('TASK_DIRTY: preserve unrelated changes; commit or stash them first')
    if expected and head != expected:
        raise TaskError('TASK_RACE: HEAD changed during the operation')
    return head


def _clean_main(root, expected=None):
    return _checked_main(root, git(root, 'rev-parse', '--show-toplevel'), expected)


def _initial_head(root):
    cache = _OBJECT_CACHE.get()
    if cache is None:
        return _clean_main(root)
    try:
        toplevel, algorithm, head = _output(
            root, ('rev-parse', '--show-toplevel', '--show-object-format',
                   '--verify', '--end-of-options', 'HEAD^{commit}')).splitlines()
    except (TaskError, ValueError):
        return _clean_main(root)
    if not Path(toplevel).is_absolute() or not valid_sha(head) or (
            len(head) != {'sha1': 40, 'sha256': 64}.get(algorithm)):
        return _clean_main(root)
    _checked_main(root, toplevel.strip(), head)
    # Publish only the typed identity that the subsequent live status confirmed.
    cache[_key(root, 'object-format', '')] = algorithm
    _remember_git_commits(root, (head,))
    return head


def git_common_directory(root):
    directory = Path(git(root, 'rev-parse', '--git-common-dir'))
    return (root / directory).resolve(strict=True)


@contextmanager
def _lock(root):
    lock = git_common_directory(root) / 'kdd-tasks.lock'
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise TaskError('TASK_LOCK: another coordinator owns the task lock') from exc
    try:
        attempt = BOARD_ACCEPTANCE.get()
        marker = attempt.marker if attempt else str(os.getpid())
        os.write(descriptor, marker.encode('ascii'))
        yield
    finally:
        os.close(descriptor)
        lock.unlink()


def _require_approved_ancestor(root, approved, revision):
    if not valid_sha(approved):
        raise TaskError('TASK_APPROVAL: supply an explicit approved ancestor SHA')
    cache = _OBJECT_CACHE.get()
    key = _ancestor_key(root, approved, revision, cache)
    if (key is not None and key in cache
            and cache.get(_key(root, 'commit', approved)) == approved):
        return
    try:
        common = git(root, 'merge-base', '--all', approved, revision).splitlines()
    except TaskError:
        common = []
    # A merge-base is a canonical commit OID. Exact equality rejects peeled
    # tags and mobile hexadecimal names as well as unrelated commits.
    if common != [approved]:
        raise TaskError('TASK_APPROVAL: supply an explicit approved ancestor SHA')
    _remember_git_commits(root, [approved])
    if key is not None:
        cache[key] = True


def _require_valid_contract(root, name):
    findings = validate_file(str(root / name), repo_root=str(root))
    if any(f.level == 'ERROR' for f in findings):
        raise TaskError('TASK_CONTRACT: ' + '; '.join(map(str, findings)))


def _oracle_tree(root, revision, names):
    listing = git(root, '--no-replace-objects', 'ls-tree', '-z', revision, '--', *names)
    entries = _regular_paths(listing)
    if set(entries) != set(names):
        missing = sorted(set(names) - set(entries))
        raise TaskError('TASK_PATH: missing regular Git file: ' + ', '.join(missing))
    return entries


def _portable_oracle_artifacts(root, revisions, names):
    trees = {revision: _oracle_tree(root, revision, names) for revision in revisions}
    ids = sorted({oid for tree in trees.values() for oid in tree.values()})
    records = _raw_objects(root, ids, no_replace=True)
    for oid, record in records.items():
        if record is None or record[:2] != (b'blob', oid):
            raise TaskError('TASK_GIT: invalid oracle blob: ' + oid)
    return {revision: {name: records[oid][2] for name, oid in tree.items()}
            for revision, tree in trees.items()}


def _oracle_snapshots(root, revisions, paths):
    names = tuple(dict.fromkeys(paths))
    if not all(_cacheable_git_path(name) for name in names):
        raise TaskError('TASK_PATH: invalid oracle inventory path')
    if not all(valid_sha(rev) for rev in revisions):
        return _portable_oracle_artifacts(root, revisions, names)
    requests = [(revision, name, True) for revision in revisions for name in names]
    records = _read_metadata(root, requests, no_replace=True)
    if records is False:
        return _portable_oracle_artifacts(root, revisions, names)
    if records is None:
        raise TaskError('TASK_PATH: missing regular Git file in the oracle inventory')
    artifacts = {revision: {} for revision in revisions}
    for revision, name, _, body in records:
        artifacts[revision][name] = body
    return artifacts


def _oracle_artifacts(root, revision, paths):
    return _oracle_snapshots(root, (revision,), paths)[revision]


def _approved_contract_text(root, approved, name):
    if not _cacheable_git_path(name):
        raise TaskError('TASK_PATH: invalid approved contract path')
    cache = _OBJECT_CACHE.get()
    key = _key(root, 'legacy-approved-contract', approved, name)
    if cache is not None and key in cache:
        return cache[key]
    specification = approved + ':' + name
    record = _raw_objects(root, [specification], no_replace=True)[specification]
    if record is None or record[0] != b'blob':
        raise TaskError('TASK_GIT: missing or invalid approved contract: ' + name)
    try:
        return proof.normalized(record[2].decode('utf-8'))
    except UnicodeError as error:
        raise TaskError('TASK_GIT: ' + str(error)) from error


def _oracle_binary_paths(root, revision, files):
    from oracle_inventory import approved_binary_paths
    return approved_binary_paths(
        lambda *args: _output(root, ('--no-replace-objects', *args)).encode('utf-8'),
        revision, files)


def _different_oracle(current, approved, binary):
    from oracle_inventory import oracle_equal
    return next((name for name in approved
                 if not oracle_equal(current[name], approved[name], name in binary)), None)


def _checkout_oracles(root, expected):
    result = {}
    for name in expected:
        try:
            result[name] = safe_path(root, name).read_bytes()
        except OSError as exc:
            raise TaskError('TASK_PATH: required oracle inventory file unavailable: ' + name) from exc
    return result


def _check_inventory(root, revisions, contract_source, files):
    approved, revision = revisions
    contract, original = contract_source
    artifacts = _oracle_snapshots(root, tuple(dict.fromkeys(revisions)), (contract, *files))
    expected = artifacts[approved]
    if proof.normalized(expected[contract].decode('utf-8')) != original:
        raise TaskError('TASK_APPROVAL: contract differs from approved object: ' + contract)
    binary = _oracle_binary_paths(root, approved, files)
    different = _different_oracle(artifacts[revision], expected, binary)
    if different:
        raise TaskError('TASK_APPROVAL: inventory differs from approved reference: ' + different)
    return expected, binary


def _check_live_inventory(root, expected, binary):
    different = _different_oracle(_checkout_oracles(root, expected), expected, binary)
    if different:
        raise TaskError('TASK_APPROVAL: checkout inventory differs from approval: ' + different)


def _approved_contract_schema(root, data, metadata):
    cache = _OBJECT_CACHE.get()
    approved = data['approved_ref']
    key = _key(root, 'contract-schema', approved, data['contract'])
    if cache is not None and key in cache:
        return
    scratch = Path(tempfile.gettempdir()).resolve()
    if scratch.is_relative_to(Path(root).resolve()):
        raise TaskError('TASK_PATH: contract validation requires external scratch space')
    # Target presence/mode was checked against Git. The full validator reads
    # only its presence; preserve the real contract and sealed oracle bytes.
    artifacts = {metadata['target']: '',
                 data['contract']: blob(root, approved, data['contract']),
                 metadata['tests']: blob(root, approved, metadata['tests'])}
    if 'oracle_files' in metadata:
        for name in proof.inventory(metadata):
            artifacts.setdefault(name, '')
    with tempfile.TemporaryDirectory(prefix='kdd-contract-schema-', dir=scratch) as directory:
        destination = Path(directory)
        for name, content in artifacts.items():
            path = destination.joinpath(*_relative_parts(name))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8', newline='\n')
        _require_valid_contract(destination, data['contract'])
    if cache is not None:
        cache[key] = True


def _live_contract(root, data, metadata):
    for name in (data['contract'], metadata['tests']):
        try:
            content = safe_path(root, name).read_text(encoding='utf-8')
        except OSError as error:
            raise TaskError('TASK_CONTRACT: required artifact is unavailable: ' + name) from error
        if proof.normalized(content) != proof.normalized(blob(root, data['approved_ref'], name)):
            raise TaskError('TASK_APPROVAL: checkout contract or oracle differs from approval')
    _require_valid_contract(root, data['contract'])


def _require_runner(metadata, live):
    argv, _ = proof.invocation(metadata)
    if live and shutil.which(argv[0]) is None:
        raise TaskError('TASK_RUNNER: required executable is unavailable: ' + argv[0])


def _remember_legacy_contract(root, approved, name, contents):
    # Only legacy contracts reuse the approved text within the existing audit
    # context. An explicit inventory always starts with a fresh Git read.
    cache = _OBJECT_CACHE.get()
    if cache is not None:
        cache[_key(root, 'legacy-approved-contract', approved, name)] = contents


def contract_metadata(root, data, revision, *, committed_only=False):
    approved = data['approved_ref']
    _require_approved_ancestor(root, approved, revision)
    original = _approved_contract_text(root, approved, data['contract'])
    metadata, _ = parse_frontmatter(original)
    if not isinstance(metadata, dict) or metadata.get('type') != 'Task Contract':
        raise TaskError('TASK_CONTRACT: approved artifact is not a Task Contract')
    required = ('target', 'tests', 'test_command', 'tests_sha256')
    if not all(isinstance(metadata.get(k), str) and metadata[k] for k in required):
        raise TaskError('TASK_CONTRACT: approved contract has invalid oracle metadata')
    _require_runner(metadata, not committed_only)
    _metadata_paths(root, data, metadata, revision)
    if 'oracle_files' in metadata:
        expected, binary = _check_inventory(root, (approved, revision),
                                            (data['contract'], original), proof.inventory(metadata))
        if not committed_only:
            _check_live_inventory(root, expected, binary)
    else:
        _remember_legacy_contract(root, approved, data['contract'], original)
    for path in (data['contract'], metadata['tests']):
        _artifact_path(root, path, committed_only)
        if proof.normalized(blob(root, revision, path)) != proof.normalized(blob(root, approved, path)):
            raise TaskError('TASK_APPROVAL: contract or oracle differs from approved reference')
    if proof.digest(proof.normalized(blob(root, revision, metadata['tests']))) != metadata.get('tests_sha256'):
        raise TaskError('TASK_ORACLE: approved oracle seal is invalid')
    _artifact_path(root, metadata['target'], committed_only)
    _approved_contract_schema(root, data, metadata)
    if not committed_only:
        _live_contract(root, data, metadata)
    return metadata


def _ready(root, task, options, head):
    task['approved_ref'] = options.get('approved_ref', '')
    contract_metadata(root, task, head)


def _branch_collision(ref, other):
    if os.name == 'nt':
        ref, other = ref.casefold(), other.casefold()
    return ref == other or ref.startswith(other + '/') or other.startswith(ref + '/')


def _direct_branch(root, ref):
    # Read one literal ref, never the abbreviated revision search (tags first).
    layout = '--format=%(refname)%00%(objectname)%00%(symref)%00%(worktreepath)'
    fields = git(root, 'for-each-ref', layout, ref).split('\0')
    if len(fields) != 4 or fields[0] != ref or fields[2]:
        return None, None
    return fields[1], fields[3]


def _finish_branch_tip(root, branch):
    reference = 'refs/heads/' + branch
    tip, worktree = _direct_branch(root, reference)
    if tip is None:
        return tip, worktree
    try:
        alias = git(root, 'rev-parse', '--verify', '--end-of-options', branch + '^{commit}')
    except TaskError:
        alias = ''
    # A short name can resolve to a tag; only the literal branch ref is authoritative.
    return (alias if alias == tip else tip), worktree

def _start(root, task, options, head):
    contract_metadata(root, task, head)
    task['assignee'] = options.get('assignee', '')
    branch = task['branch']
    ref = 'refs/heads/' + branch
    heads = git(root, 'for-each-ref', '--format=%(refname)', 'refs/heads/').splitlines()
    if task['branch_base']:
        if ref not in heads or not ancestor(root, task['branch_base'], commit_sha(root, ref)):
            raise TaskError('TASK_BRANCH: original task branch is missing or rewritten')
        return None
    if any(_branch_collision(ref, other) for other in heads):
        raise TaskError('TASK_BRANCH: refusing to replace or overlap an existing branch')
    task['branch_base'] = head
    return branch


def _perimeter_refs(root, references):
    for reference in references:
        if not _native_oid(root, reference) or commit_sha(root, reference) != reference:
            raise TaskError('TASK_PERIMETER: canonical commit identities are required')


def _perimeter_rows(root, bounds, first_parent=False):
    tip, base = bounds
    cache = _OBJECT_CACHE.get()
    key = _key(root, 'perimeter-rows', tip, base, first_parent)
    if cache is not None and key in cache:
        return cache[key]
    # This bounded DAG walk is separate from the journal's first-parent
    # rev-list. Read all parent identities in one call, never per commit.
    args = ['log', '--reverse', '--topo-order', '--format=%H %P']
    if first_parent:
        args.append('--first-parent')
    rows = tuple(tuple(line.split()) for line in git(root, *args, tip, '^' + base).splitlines())
    _remember_git_commits(root, (row[0] for row in rows if row))
    if cache is not None:
        cache[key] = rows
    return rows


def _perimeter_diff(root, parent, revision):
    args = ('diff', '--no-ext-diff', '--no-textconv', '--no-renames',
            '--name-only', '-z', parent, revision, '--')
    return set(filter(None, _output(root, args).split('\0')))


def _perimeter_changes(root, rows):
    changed = set()
    for row in rows:
        if len(row) != 2:
            raise TaskError('TASK_PERIMETER: ambiguous implementation merge ' + row[0])
        changed.update(_perimeter_diff(root, row[1], row[0]))
    return changed


def _perimeter_incoming(root, merge, owned):
    selected = []
    for side in merge[2:]:
        for row in _perimeter_rows(root, (side, merge[1])):
            parents = row[1:]
            if row[0] in owned or (parents and parents[0] in owned):
                if len(row) != 2:
                    raise TaskError('TASK_PERIMETER: ambiguous implementation merge ' + row[0])
                owned.add(row[0])
                selected.append(row)
            elif any(parent in owned for parent in parents[1:]):
                raise TaskError('TASK_PERIMETER: ambiguous integration lineage ' + row[0])
    if selected and len(merge) != 3:
        raise TaskError('TASK_PERIMETER: ambiguous integration merge ' + merge[0])
    return selected


def _scope_header(output, offset, width):
    if output[offset:offset + 1] != '\0':
        raise ValueError('missing scope header boundary')
    end = output.find('\0', offset + 1)
    fields = output[offset + 1:end].split() if end >= 0 else []
    if (not fields or output[end:end + 2] != '\0\0'
            or any(not valid_sha(value) or len(value) != width for value in fields)):
        raise ValueError('invalid scope commit header')
    return fields, end + 2


def _scope_raw_header(header, width):
    fields = header.split()
    if (len(fields) != 5 or not fields[0].startswith(':')
            or fields[4] not in ('A', 'D', 'M', 'T')):
        raise ValueError('invalid scope change header')
    if any(len(value) != width or not valid_sha(value) for value in fields[2:4]):
        raise ValueError('invalid scope object identity')
    if any(len(mode) != 6 or not set(mode) <= set('01234567')
           for mode in (fields[0][1:], fields[1])):
        raise ValueError('invalid scope object mode')


def _scope_change(output, offset, width):
    end = output.find('\0', offset)
    if end < 0:
        raise ValueError('truncated scope change header')
    _scope_raw_header(output[offset:end], width)
    finish = output.find('\0', end + 1)
    if finish <= end + 1:
        raise ValueError('empty or truncated scope path')
    return output[end + 1:finish], finish + 1


def _scope_names(output, offset, width):
    names = []
    if output[offset:offset + 1] == '\n':
        offset += 1
        while offset < len(output) and output[offset] != '\0':
            name, offset = _scope_change(output, offset, width)
            names.append(name)
    if offset < len(output) and output[offset] != '\0':
        raise ValueError('invalid scope path boundary')
    return tuple(names), offset


def _scope_records(root, context):
    args = ('log', '--reverse', '--topo-order', '--format=%x00%H %P%x00',
            '--raw', '--no-abbrev', '-r', '-z', '--no-renames', '--no-ext-diff', '--no-textconv',
            '--diff-merges=first-parent', '--no-show-signature', '--no-notes', '--no-color',
            context.tested, '^' + context.base, '--')
    output, rows, offset = _output(root, args), {}, 0
    while offset < len(output):
        fields, offset = _scope_header(output, offset, len(context.base))
        names, offset = _scope_names(output, offset, len(context.base))
        if fields[0] in rows:
            raise ValueError('duplicate scope commit')
        rows[fields[0]] = (tuple(fields[1:]), names)
    return rows


def _scope_chain(rows, revision, base, max_parents):
    chain, visited = [], set()
    while revision != base:
        if revision not in rows or revision in visited:
            raise ValueError('incomplete scope lineage')
        parents = rows[revision][0]
        if not 1 <= len(parents) <= max_parents:
            raise ValueError('unsupported scope lineage')
        visited.add(revision)
        chain.append(revision)
        revision = parents[0]
    return chain


def _scope_merge(rows, context):
    owned = _scope_chain(rows, context.tip, context.base, 1)
    public = _scope_chain(rows, context.tested, context.base, 2)
    merges = [ref for ref in public if len(rows[ref][0]) == 2]
    if (len(merges) != 1 or set(owned) & set(public)
            or set(rows) != set(owned) | set(public)):
        raise ValueError('unsupported scope graph')
    merge = merges[0]
    if rows[merge][0][1] != context.tip:
        raise ValueError('unrecognized scope integration')
    return owned, merge


def _batched_perimeter_paths(root, context):
    refs = tuple(context)
    if len(set(refs)) != 3 or not all(valid_sha(ref) for ref in refs):
        return None
    cache = _OBJECT_CACHE.get()
    bounds = ((context.tip, context.base, False), (context.tested, context.base, True))
    if cache is not None and any(_key(root, 'perimeter-rows', *bound) in cache for bound in bounds):
        return None
    try:
        rows = _scope_records(root, context)
        owned, merge = _scope_merge(rows, context)
        changed = {name for ref in owned for name in rows[ref][1]}
        changed.update(rows[merge][1])
        return changed
    except (TaskError, ValueError):
        # Unrecognized graphs and incomplete reads retain the original checks.
        return None


def _perimeter_paths(root, context):
    batched = _batched_perimeter_paths(root, context)
    if batched is not None:
        return batched
    rows = _perimeter_rows(root, (context.tip, context.base))
    owned = {row[0] for row in rows}
    if not owned:
        raise TaskError('TASK_PERIMETER: implementation history is empty')
    changed = _perimeter_changes(root, rows)
    for merge in _perimeter_rows(root, (context.tested, context.base), first_parent=True):
        if len(merge) > 2:
            incoming = _perimeter_incoming(root, merge, owned)
            if incoming:
                changed.update(_perimeter_changes(root, incoming))
                changed.update(_perimeter_diff(root, merge[1], merge[0]))
    return changed


def _perimeter_check(metadata, contract, changed):
    patterns = metadata.get('touch_only')
    if (not isinstance(patterns, list) or not patterns
            or any(not isinstance(item, str) or not item for item in patterns)):
        raise TaskError('TASK_PERIMETER: approved touch_only must be a nonempty list')
    protected = {contract}
    if metadata['tests'] != metadata['target']:
        protected.add(metadata['tests'])
    if 'oracle_files' in metadata:
        protected.update(proof.inventory(metadata))
    outside = sorted(path for path in changed
                     if path in protected or not any(fnmatch.fnmatch(path, p) for p in patterns))
    if outside:
        raise TaskError('TASK_PERIMETER: paths outside approved scope: ' + json.dumps(outside))


def task_perimeter(root, task, revision, branch_tip):
    context = _PerimeterContext(task['branch_base'], branch_tip, revision)
    key = _key(root, 'task-perimeter', revision, task['contract'], task['approved_ref'],
               context.base, context.tip)
    cache = _OBJECT_CACHE.get()
    if cache is not None and key in cache:
        changed = cache[key]
    else:
        _perimeter_refs(root, (task['approved_ref'], *context))
        if not ancestor(root, context.base, context.tip) or not ancestor(root, context.tip, revision):
            raise TaskError('TASK_PERIMETER: implementation is not integrated from its base')
        metadata, _ = parse_frontmatter(blob(root, task['approved_ref'], task['contract']))
        changed = tuple(sorted(_perimeter_paths(root, context)))
        _perimeter_check(metadata, task['contract'], changed)
        if cache is not None:
            cache[key] = changed
    return {'schema_version': 1, 'approved_ref': task['approved_ref'],
            'branch_base': context.base, 'branch_tip': context.tip,
            'tested_commit': revision, 'paths': list(changed)}


def _compare_finish_artifacts(root, revision, names, committed=None):
    for name in names:
        content = safe_path(root, name).read_text(encoding='utf-8')
        expected = blob(root, revision, name) if committed is None else committed[name]
        if proof.normalized(content) != proof.normalized(expected):
            raise TaskError('TASK_DIRTY: checkout artifact differs from tested commit: ' + name)


def _finish_artifacts(root, task, metadata, revision):
    artifacts = {task['contract'], metadata['tests'], task_path(task['task_id'])}
    if 'acceptance_policy' not in metadata:
        artifacts.add(metadata['target'])
    names = sorted(artifacts)
    try:
        committed = blobs(root, revision, names)
    except TaskError:
        # Replay in path order so a later missing object does not mask an
        # earlier checkout error. A transient batch failure still fails closed.
        _compare_finish_artifacts(root, revision, names)
        raise
    _compare_finish_artifacts(root, revision, names, committed)


def target_digest(root, revisions, metadata, *, check_checkout=False):
    approved, revision = revisions
    name = metadata['target']
    if 'acceptance_policy' not in metadata:
        return proof.digest(proof.normalized(blob(root, revision, name)))
    expected = _oracle_artifacts(root, revision, (name,))
    binary = _oracle_binary_paths(root, approved, (name,))
    if check_checkout and _different_oracle(_checkout_oracles(root, expected), expected, binary):
        raise TaskError('TASK_ACCEPTANCE: checkout file differs from tested commit: ' + name)
    content = expected[name]
    if name not in binary and b'\0' not in content:
        content = content.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
    return proof.digest(content)


def _acceptance_policy_paths(policy):
    from oracle_inventory import exact_path
    for name in ('implementation', 'pm'):
        paths = policy[name]
        if not isinstance(paths, list) or len(set(map(exact_path, paths))) != len(paths):
            raise ValueError('Invalid or repeated policy path in ' + name)
    if set(policy['implementation']) & set(policy['pm']):
        raise ValueError('Implementation and PM paths must be disjoint')


def _acceptance_entries(policy):
    from oracle_inventory import exact_path
    if (not isinstance(policy, dict) or set(policy) != {'schema_version', 'implementation', 'pm', 'contracts'}
            or type(policy['schema_version']) is not int or policy['schema_version'] != 1):
        raise ValueError('Invalid acceptance policy schema')
    _acceptance_policy_paths(policy)
    entries = {}
    if not isinstance(policy['contracts'], list):
        raise ValueError('Expected a list of acceptance contracts')
    for item in policy['contracts']:
        if not isinstance(item, dict) or set(item) != {'path', 'checks'} or not isinstance(item['checks'], list):
            raise ValueError('Invalid acceptance contract')
        path = exact_path(item['path'])
        if path in entries:
            raise ValueError('Repeated acceptance contract: ' + path)
        entries[path] = item['checks']
    return entries


def _acceptance_required(data):
    extra = data.get('acceptance_obligations', [])
    if not isinstance(extra, list) or not all(
            isinstance(name, str) and name.strip() and '\x00' not in name for name in extra):
        raise ValueError('Invalid additional acceptance obligations')
    required = proof.ACCEPTANCE_CHECKS | set(extra)
    if required & proof.ACCEPTANCE_INTERNAL:
        raise ValueError('Internal obligations cannot be overridden')
    return required


def _acceptance_obligations(path, data, checks):
    from oracle_inventory import inventory_paths
    inventory = inventory_paths(data, required=True)
    names = set()
    for check in checks:
        if not isinstance(check, dict) or set(check) != {'obligation', 'tests', 'test_runner', 'test_command', 'timeout'}:
            raise ValueError('Invalid obligation in ' + path)
        name = check['obligation']
        if not isinstance(name, str) or name in names or check['tests'] not in inventory:
            raise ValueError('Invalid, repeated or unprotected obligation in ' + path)
        if check['test_runner'] not in ('python-unittest', 'node-test'):
            raise ValueError('Unsupported obligation runner in ' + path)
        timeout = check['timeout']
        if type(timeout) is not int or not 0 < timeout <= 3600:
            raise ValueError('Invalid obligation timeout in ' + path)
        names.add(name)
    if names != _acceptance_required(data):
        raise ValueError('Incomplete obligation inventory in ' + path)
    return {(path, name) for name in names | {'oracle-execution'}}


def _acceptance_scope(root, revisions, policy, entries):
    from oracle_inventory import exact_path
    approved, tested = revisions
    snapshots = _oracle_snapshots(root, tuple(dict.fromkeys(revisions)), entries)
    files, rows = set(policy['implementation']), set()
    for path, source in snapshots[approved].items():
        if source != snapshots[tested][path]:
            raise ValueError('Contract differs from approval: ' + path)
        data, _ = parse_frontmatter(source.decode('utf-8'))
        if not isinstance(data, dict) or data.get('type') != 'Task Contract':
            raise ValueError('Invalid acceptance contract: ' + path)
        if data.get('test_runner') not in ('python-unittest', 'node-test'):
            raise ValueError('Acceptance requires a managed contract runner: ' + path)
        files.add(exact_path(data.get('target')))
        rows.update(_acceptance_obligations(path, data, entries[path]))
    return tuple(sorted(files)), frozenset(rows)


def _acceptance_plan(root, task, metadata, revision):
    """Load the checkout-independent part of task acceptance from original Git objects."""
    from oracle_inventory import exact_path
    name = metadata['acceptance_policy']
    approved = task['approved_ref']
    revisions = approved, revision
    try:
        path = exact_path(name)
        snapshots = _oracle_snapshots(root, tuple(dict.fromkeys(revisions)), [path])
        raw = snapshots[approved][path]
        if raw != snapshots[revision][path]:
            raise ValueError('Policy differs from approval')
        policy = json.loads(raw.decode('utf-8'), object_pairs_hook=proof.json_object)
        entries = _acceptance_entries(policy)
        if task['contract'] not in entries:
            raise ValueError('Policy must include ' + task['contract'])
        files, rows = _acceptance_scope(root, revisions, policy, entries)
    except (TaskError, OSError, ValueError, TypeError, KeyError) as error:
        raise TaskError('TASK_ACCEPTANCE: {}: {}'.format(name, error)) from error
    identity = {'policy': path, 'policy_sha256': proof.digest(raw), 'approved_ref': approved,
                'tested_commit': revision}
    return _AcceptancePlan(identity, raw, files, rows)


def _acceptance_snapshot(root, plan):
    path = plan.identity['policy']
    if proof.normalized(safe_path(root, path).read_text(encoding='utf-8')) != proof.normalized(
            plan.policy_bytes.decode('utf-8')):
        raise TaskError('TASK_ACCEPTANCE: checkout policy differs from approval: ' + path)
    expected = _oracle_artifacts(root, plan.identity['tested_commit'], plan.files)
    binary = _oracle_binary_paths(root, plan.identity['approved_ref'], plan.files)
    current = _checkout_oracles(root, expected)
    changed = _different_oracle(current, expected, binary)
    if changed:
        raise TaskError('TASK_ACCEPTANCE: checkout file differs from tested commit: ' + changed)
    return {name: proof.digest(raw) for name, raw in current.items()}


def _acceptance_failure(result):
    if result.get('error'):
        return result['error']
    for contract in result['contracts']:
        for row in contract['obligations']:
            if row['status'] == 'FAIL':
                detail = row['evidence'][-1]
                reason = detail.get('error') or 'oracle exited with code ' + str(detail.get('exit_code'))
                return ' / '.join((contract['path'], row['obligation'], reason))
    return 'acceptance did not complete'


def _finish_acceptance(root, task, metadata, plan):
    from verify_acceptance import _verify_acceptance
    snapshot = _acceptance_snapshot(root, plan)
    identity = plan.identity
    attempt = BOARD_ACCEPTANCE.get()
    if attempt and attempt.approved_ref != identity['approved_ref']:
        raise TaskError('TASK_RACE: the approved reference changed during dispatch')
    execute = attempt.execute if attempt else proof.subprocess.run
    run = partial(execute, stdin=proof.subprocess.DEVNULL)
    result = _verify_acceptance(root, identity['policy'], identity['approved_ref'], run)
    if result['state'] != 'acceptance_approved' or result['ok'] is not True:
        raise TaskError('TASK_ACCEPTANCE: ' + _acceptance_failure(result))
    if (result['approved_ref'] != identity['approved_ref'] or result['policy_sha256'] != identity['policy_sha256']
            or result['implementation_hashes'] != snapshot or _acceptance_snapshot(root, plan) != snapshot):
        raise TaskError('TASK_ACCEPTANCE: policy or tested checkout changed during acceptance')
    report = proof.acceptance_receipt(metadata, root, result, identity, task['contract'])
    proof.check_acceptance_receipt(report, identity, plan.checks, task['contract'])
    return report


def _finish(root, task, options, head):
    evidence = 'docs/task-evidence/{}-{}.json'.format(task['task_id'], head)
    if safe_path(root, evidence).exists():
        raise TaskError('TASK_EVIDENCE: refusing to overwrite an existing artifact')
    tip, _ = _finish_branch_tip(root, task['branch'])
    if tip is None or tip == task['branch_base']:
        raise TaskError('TASK_INTEGRATION: task branch has no preserved implementation')
    first, second = _chain_ancestry(root, task['branch_base'], tip, head)
    if not first:
        raise TaskError('TASK_INTEGRATION: task branch has no preserved implementation')
    if not second:
        raise TaskError('TASK_INTEGRATION: integrate the task branch into main first')
    metadata = contract_metadata(root, task, head)
    perimeter = task_perimeter(root, task, head, tip)
    _finish_artifacts(root, task, metadata, head)
    if 'acceptance_policy' in metadata:
        if not options.get('verify_acceptance'):
            raise TaskError('TASK_ACCEPTANCE: finish this task with --verify-acceptance')
        plan = _acceptance_plan(root, task, metadata, head)
        report = _finish_acceptance(root, task, metadata, plan)
    else:
        if options.get('verify_acceptance'):
            raise TaskError('TASK_ACCEPTANCE: approved contract does not declare acceptance_policy')
        report = proof.execute(metadata, root, options.get('timeout', 120))
    _clean_main(root, head)
    if _finish_branch_tip(root, task['branch'])[0] != tip:
        raise TaskError('TASK_RACE: implementation tip changed during verification')
    contract_metadata(root, task, head)
    _finish_artifacts(root, task, metadata, head)
    report.update(task_id=task['task_id'], tested_commit=head,
                  branch_tip=tip, approved_ref=task['approved_ref'], perimeter=perimeter,
                  contract_sha256=proof.digest(proof.normalized(blob(root, head, task['contract']))),
                  target_sha256=target_digest(root, (task['approved_ref'], head), metadata,
                                              check_checkout=True),
                  oracle_sha256=proof.digest(proof.normalized(blob(root, head, metadata['tests']))))
    content = json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2) + '\n'
    task.update(verified_ref=head, evidence=evidence,
                evidence_sha256=proof.digest(content))
    return {task['evidence']: content.encode('utf-8')}


def _prepare(root, operation, task_id, options):
    from validate_tasks import validate_snapshot
    head = _initial_head(root) if operation in ('ready', 'finish') else _clean_main(root)
    expected_head = options.get('expected_head')
    if operation == 'finish' and expected_head is not None:
        if not valid_sha(expected_head) or not options.get('verify_acceptance'):
            raise TaskError('TASK_INPUT: --expected-head requires a full SHA and --verify-acceptance')
        if expected_head != head:
            raise TaskError('TASK_RACE: main differs from --expected-head')
    findings = validate_snapshot(root, head)
    if findings:
        raise TaskError('; '.join(findings))
    nodes = read_nodes(root, head)
    if operation == 'create':
        if task_id in nodes:
            raise TaskError('TASK_EXISTS: ' + task_id)
        task = new_task(task_id, options['title'], options['description'],
                        options['contract'], options.get('depends_on', []))
        blob(root, head, task['contract'])
        return head, nodes, None, task, None
    if task_id not in nodes:
        raise TaskError('TASK_MISSING: ' + task_id)
    before, body = nodes[task_id]
    return head, nodes, before, dict(before), body


def _changes(root, operation, task, context):
    options, head = context.options, context.head
    statuses = {'ready': 'ready', 'start': 'in_progress', 'block': 'needs_human_input',
                'resume': 'ready', 'finish': 'done'}
    task['status'] = statuses.get(operation, 'backlog')
    task['reason'] = options.get('reason') or {'create': 'Created', 'ready': 'Contract approved',
                                            'start': 'Implementation started', 'finish': 'Oracle verified'}.get(operation, '')
    extra, branch = {}, None
    if operation == 'ready':
        _ready(root, task, options, head)
    if operation == 'start':
        branch = _start(root, task, options, head)
    if operation == 'finish':
        extra = _finish(root, task, options, head)
    return extra, branch


def _restore(root, backups):
    paths = {name: safe_path(root, name) for name in backups}
    git(root, 'reset', '-q', 'HEAD', '--', *backups)
    for name, content in backups.items():
        path = paths[name]
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(content)


def _publish(root, head, changes, publication):
    branch, message = publication
    paths = {name: safe_path(root, name) for name in changes}
    backups = {name: path.read_bytes() if path.exists() else None for name, path in paths.items()}
    created = False
    try:
        _clean_main(root, head)
        attempt = BOARD_ACCEPTANCE.get()
        if attempt:
            attempt.before_publish()
        if branch:
            git(root, 'branch', branch, head)
            created = True
        for name, content in changes.items():
            path = safe_path(root, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        write_git = attempt.write_git if attempt else git
        write_git(root, 'add', '--', *changes)
        write_git(root, 'commit', '-m', message, '--only', '--', *changes)
        return commit_sha(root, 'HEAD')
    except BaseException:
        if commit_sha(root, 'HEAD') == head:
            _restore(root, backups)
            if created and _direct_branch(root, 'refs/heads/' + branch) == (head, ''):
                git(root, 'branch', '-d', branch)
        raise


def mutate(repo_root, operation, task_id, options):
    task_path(task_id)
    if operation not in ('create', 'ready', 'start', 'block', 'resume', 'finish'):
        raise TaskError('TASK_OPERATION: unknown operation')
    root = Path(repo_root).resolve()
    with _lock(root), object_cache():
        return _mutate_locked(root, operation, task_id, options)


def _plan_mutation(root, operation, task_id, options):
    """Validate and render the transition under the journal lock, without publishing it."""
    head, nodes, before, task, body = _prepare(root, operation, task_id, options)
    expected = {'ready': 'backlog', 'start': 'ready', 'block': 'in_progress',
                'resume': 'needs_human_input', 'finish': 'in_progress'}
    if before and before['status'] != expected[operation]:
        raise TaskError('TASK_TRANSITION: {} cannot {}'.format(before['status'], operation))
    safe_path(root, task_path(task_id))
    if operation == 'create':
        safe_path(root, 'knowledge/index.md')
    extra, branch = _changes(root, operation, task, _MutationContext(head, options))
    completed = {key for key, pair in nodes.items() if pair[0]['status'] == 'done'}
    errors = validate_transition(before, task, completed)
    if any(dep not in nodes for dep in task['depends_on']):
        errors.append('TASK_DEPENDENCIES: prerequisite task is missing')
    if errors:
        raise TaskError('; '.join(errors))
    changes = {task_path(task_id): render_task(task, body).encode('utf-8'), **extra}
    if operation == 'create':
        index = safe_path(root, 'knowledge/index.md')
        content = index.read_text(encoding='utf-8')
        if '(./tasks/)' not in content and '(tasks/)' not in content:
            changes['knowledge/index.md'] = (content.rstrip() + '\n\n- [Tasks](./tasks/)\n').encode('utf-8')
    publication = (branch, 'chore({}): {}'.format(task_id.lower(), operation))
    return head, task, changes, publication


def _mutate_locked(root, operation, task_id, options):
    head, task, changes, publication = _plan_mutation(root, operation, task_id, options)
    revision = _publish(root, head, changes, publication)
    return {'commit': revision, 'task': task}
