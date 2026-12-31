"""The two approved Windows cases are substitutions, never successful skips."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import oracle_execution as execution
from scripts import unittest_oracle_runner as recorder
from scripts.validate_contracts import parse_frontmatter

ROOT = Path(__file__).resolve().parents[1]
PAIRS = (
    ('ci-timing-diagnostics',
     'tests.test_ci_timing_diagnostics.TimingDiagnostics.test_symlinked_report_file_is_rejected',
     'tests.test_windows_timing_entry.TimingEntry.test_redirected_evidence_entry_is_rejected'),
    ('quality-approval-perimeter',
     'tests.test_quality_approval_perimeter.QualityPerimeter.test_hidden_executable_change_respects_filemode',
     'tests.test_windows_quality_filemode.QualityFileMode.test_hidden_executable_index_mode_respects_filemode'),
)


def metadata(name):
    source = ROOT / 'knowledge/contracts' / (name + '.md')
    return parse_frontmatter(source.read_text(encoding='utf-8'))[0]


def cases(suite):
    for child in suite:
        if isinstance(child, unittest.TestSuite):
            yield from cases(child)
        else:
            yield child


class WindowsOracleVariants(unittest.TestCase):
    def test_full_modules_keep_every_other_case_and_the_original_seal(self):
        for name, original, native in PAIRS:
            with self.subTest(contract=name):
                meta = metadata(name)
                modules = meta['test_command'].split()[3:]
                self.assertEqual(modules[0], original.rsplit('.', 2)[0])
                before = list(cases(unittest.defaultTestLoader.loadTestsFromNames(modules)))
                expected = [test.id() for test in before]
                self.assertEqual(expected.count(original), 1)
                index = expected.index(original)
                runner, names, selected = execution._invocation(meta, ROOT)
                self.assertEqual(runner, 'python-unittest')
                if sys.platform == 'win32':
                    expected[index] = native
                suite = recorder.load_suite(names, ROOT)
                actual = list(cases(suite))
                self.assertEqual([case.id() for case in actual], expected)
                sources = {Path(recorder.source_path(case)).relative_to(ROOT).as_posix() for case in actual}
                self.assertEqual(sources, set(selected))
                self.assertTrue(sources <= set(meta['oracle_files']))
                method = original.rsplit('.', 1)[1]
                # Discovery must not mutate the protected method or its decorator.
                self.assertEqual(getattr(getattr(before[index], method), '__unittest_skip__', False),
                                 sys.platform == 'win32')

    def test_windows_requires_a_positive_receipt_for_the_native_file_too(self):
        for name, _, native in PAIRS:
            meta = metadata(name)
            companion = native.rsplit('.', 2)[0].replace('.', '/') + '.py'
            self.assertEqual(meta.get('windows_oracle'), companion)
            with patch.object(execution.sys, 'platform', 'linux'):
                _, posix_names, posix_files = execution._invocation(meta, ROOT)
            self.assertEqual(posix_names, meta['test_command'].split()[3:])
            with patch.object(execution.sys, 'platform', 'win32'):
                _, _, selected = execution._invocation(meta, ROOT)
            self.assertEqual(selected, [*posix_files, companion])
            rows = {str(ROOT / path): dict(ok=True, skipped=0, executed=1) for path in posix_files}
            with self.assertRaises(ValueError):
                execution._verified_count({'files': rows}, selected, ROOT)
            rows[str(ROOT / companion)] = dict(ok=True, skipped=1, executed=1)
            with self.assertRaises(ValueError):
                execution._verified_count({'files': rows}, selected, ROOT)

    def test_wrong_binding_missing_inventory_or_changed_seal_cannot_select_a_variant(self):
        for name, _, native in PAIRS:
            meta = metadata(name)
            companion = native.rsplit('.', 2)[0].replace('.', '/') + '.py'
            for change in (dict(windows_oracle=meta['tests']), dict(tests_sha256='0' * 64),
                           dict(oracle_files=[p for p in meta['oracle_files'] if p != companion])):
                with self.subTest(contract=name, change=next(iter(change))):
                    with self.assertRaises(ValueError):
                        execution._invocation(dict(meta, **change), ROOT)

    def test_unrelated_skip_still_blocks_a_real_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'other.py').write_text(
                'import unittest\nclass Other(unittest.TestCase):\n'
                ' @unittest.skip("not applicable on this OS")\n def test_ignored(self): pass\n'
                ' def test_real(self): self.assertTrue(True)\n', encoding='utf-8')
            config = dict(test_runner='python-unittest', test_command='python -m unittest other',
                          tests='other.py', oracle_files=['other.py'])
            result = execution.execute_oracle(config, root)
            self.assertFalse(result['ok'], result)
            self.assertIn('skipped=1', result['stderr'])
