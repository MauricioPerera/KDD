"""Trusted unittest recorder invoked by oracle_execution in an isolated Python."""
from collections import namedtuple
from functools import lru_cache, partial
import hashlib
import inspect
import json
import marshal
from pathlib import Path
import sys
import sysconfig
from types import CodeType, FunctionType, MethodType
import unittest


def source_path(test):
    return str(Path(inspect.getfile(type(test))).resolve())


class RecordedResult(unittest.TextTestResult):
    def __init__(self, *args):
        super().__init__(*args)
        self.files = {}

    def _item(self, test):
        return self.files.setdefault(source_path(test), {'executed': 0, 'skipped': 0, 'ok': True})

    def startTest(self, test):
        super().startTest(test)
        self._item(test)['executed'] += 1

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        if isinstance(test, unittest.TestCase):
            item = self._item(test)
            item['skipped'] += 1
            item['executed'] -= 1


def runtime_origins():
    paths = sysconfig.get_paths()
    return [(name, Path(paths[name]).resolve()) for name in ('purelib', 'platlib', 'stdlib', 'platstdlib')]


def code_source(filename, root, origins):
    path = (root / filename).resolve()
    if path.is_relative_to(root):
        return path.relative_to(root).as_posix()
    for name, base in origins:
        if path.is_relative_to(base):
            return '<{0}>/{1}'.format(name, path.relative_to(base).as_posix())
    raise ValueError('Unsupported Python source for oracle receipt: ' + path.name)


def portable_code(code, root, origins):
    constants = tuple(portable_code(value, root, origins) if isinstance(value, CodeType) else value
                      for value in code.co_consts)
    return code.replace(co_filename=code_source(code.co_filename, root, origins), co_consts=constants)


CACHE_WRAPPER_TYPE = type(lru_cache()(lambda: None))


def record_definition(method, root, origins, digest, stack):
    function = method.__func__ if isinstance(method, MethodType) else method
    identity = id(function)
    if identity in stack:
        raise ValueError('Circular Python method for oracle receipt')
    stack.add(identity)
    wrapped = getattr(function, '__wrapped__', None)
    if type(function) is partial:
        digest.update(b'partial:')
        record_definition(function.func, root, origins, digest, stack)
    elif isinstance(function, FunctionType):
        # Format 2 excludes reference tracking and preserves stable code fields.
        module = function.__globals__.get('__name__', '')
        code = portable_code(function.__code__, root, origins)
        digest.update(marshal.dumps((module, code), 2))
    elif type(function) is CACHE_WRAPPER_TYPE and wrapped is not None:
        digest.update(b'lru_cache:')
    elif wrapped is not None and isinstance(type(function).__call__, FunctionType):
        digest.update(b'callable:')
        record_definition(type(function).__call__, root, origins, digest, stack)
    else:
        raise ValueError('Unsupported Python method for oracle receipt')
    if wrapped is not None:
        digest.update(b'wrapped:')
        record_definition(wrapped, root, origins, digest, stack)
    stack.remove(identity)


def bound_method_fingerprint(method, root, origins):
    digest = hashlib.sha256()
    record_definition(method, root, origins, digest, set())
    return digest.hexdigest()


class IdentifiedResult(RecordedResult):
    def __init__(self, *args, root):
        super().__init__(*args)
        self.root = root
        self.origins = runtime_origins()
        self.case_ids = {}
        self.restore = {}

    def startTest(self, test):
        super().startTest(test)
        name = '_callTestMethod'
        attributes = vars(test)
        self.restore[id(test)] = {name: attributes[name]} if name in attributes else {}
        invoke = test._callTestMethod
        label = unittest.TestCase.id(test).encode('utf-8').hex()
        path = source_path(test)

        def record_and_invoke(method):
            fingerprint = bound_method_fingerprint(method, self.root, self.origins)
            self.case_ids.setdefault(path, []).append(label + ':' + fingerprint)
            return invoke(method)

        attributes[name] = record_and_invoke

    def stopTest(self, test):
        attributes = vars(test)
        attributes.pop('_callTestMethod', None)
        attributes.update(self.restore.pop(id(test)))
        super().stopTest(test)


# Only these two sealed cases have native counterparts. Neither the contract
# nor the worker's arguments can nominate an arbitrary test to replace.
_Variant = namedtuple('_Variant', 'seal original native replacement')
_WINDOWS_CASES = {
    'tests/test_ci_timing_diagnostics.py': _Variant(
        '8fa0d1376e2b6fe23e5d52fa248b57f71fe3bd6ed9fb47ab57975153c4e17b49',
        'TimingDiagnostics.test_symlinked_report_file_is_rejected',
        'tests/test_windows_timing_entry.py',
        'TimingEntry.test_redirected_evidence_entry_is_rejected'),
    'tests/test_quality_approval_perimeter.py': _Variant(
        '3c00a097af7653b5e0885fa8bc51496a328185e472bc4842c3e7b69ad23c3d7a',
        'QualityPerimeter.test_hidden_executable_change_respects_filemode',
        'tests/test_windows_quality_filemode.py',
        'QualityFileMode.test_hidden_executable_index_mode_respects_filemode'),
}


def windows_variant(root, primary):
    variant = _WINDOWS_CASES.get(primary)
    if variant is None:
        raise ValueError('No Windows variant for this oracle')
    # Match validate_contracts' text seal, including LF normalization.
    content = (root / primary).read_text(encoding='utf-8')
    if hashlib.sha256(content.encode('utf-8')).hexdigest() != variant.seal:
        raise ValueError('Unexpected Windows variant primary content')
    return variant


def _module_name(name):
    return name[:-3].replace('/', '.') if name.endswith('.py') else name


def _cases(suite):
    for child in suite:
        if type(child) is unittest.TestSuite:
            yield from _cases(child)
        elif isinstance(child, unittest.TestCase):
            yield child
        else:
            raise ValueError('Unsupported suite for a Windows variant')


def _native_case(root, variant):
    module = _module_name(variant.native)
    cases = list(_cases(unittest.defaultTestLoader.loadTestsFromName(module)))
    if (len(cases) != 1 or unittest.TestCase.id(cases[0]) != module + '.' + variant.replacement
            or Path(source_path(cases[0])) != root / variant.native):
        raise ValueError('Expected the unique declared case from the Windows oracle')
    return cases[0]


def _windows_suite(suite, root, primary):
    if sys.platform != 'win32':
        raise ValueError('Windows case requested outside Windows')
    variant = windows_variant(root, primary)
    identifier = _module_name(primary) + '.' + variant.original
    tests = list(_cases(suite))
    positions = [i for i, case in enumerate(tests) if unittest.TestCase.id(case) == identifier]
    if len(positions) != 1:
        raise ValueError('Expected exactly one original Windows-inapplicable case')
    index = positions[0]
    original = tests[index]
    method = getattr(original, identifier.rsplit('.', 1)[1])
    if Path(source_path(original)) != root / primary or not getattr(method, '__unittest_skip__', False):
        raise ValueError('The declared POSIX case is not marked inapplicable')
    # Substitute before execution. The new case retains its own class, source,
    # method fingerprint and outcome, including any skip or failure.
    tests[index] = _native_case(root, variant)
    return unittest.TestSuite(tests)


def load_suite(names, root):
    primary = None
    if names[:1] == ['--windows-variant']:
        _, primary, *names = names
    suite = unittest.defaultTestLoader.loadTestsFromNames([_module_name(name) for name in names])
    return _windows_suite(suite, root, primary) if primary is not None else suite


def main():
    root, output, *names = sys.argv[1:]
    record_ids = names[:1] == ['--record-ids']
    if record_ids:
        names = names[1:]
    # Capture what this process received, before importing the selected tests.
    suite_args = list(names)
    sys.path.insert(0, root)
    suite = load_suite(names, Path(root).resolve())
    recorder = partial(IdentifiedResult, root=Path(root).resolve()) if record_ids else RecordedResult
    result = unittest.TextTestRunner(resultclass=recorder, verbosity=1).run(suite)
    ok = result.wasSuccessful() and not result.skipped and not result.expectedFailures
    for item in result.files.values():
        item['ok'] = bool(ok)
    evidence = {'files': result.files, 'suite_args': suite_args}
    if record_ids:
        evidence['case_ids'] = result.case_ids
    Path(output).write_text(json.dumps(evidence), encoding='utf-8')
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
