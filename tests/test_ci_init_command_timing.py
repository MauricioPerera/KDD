from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / '.github/workflows/validate.yml').read_text(encoding='utf-8')


def step_block(name):
    marker = '      - name: ' + name
    start = WORKFLOW.index(marker)
    end = WORKFLOW.find(chr(10) + '      - name: ', start + len(marker))
    return WORKFLOW[start:] if end < 0 else WORKFLOW[start:end]


class InitCommandTimingTests(unittest.TestCase):
    def test_timing_report_runs_only_if_command_runner_was_not_skipped(self):
        runner = step_block("Run each contract's test_command")
        report = step_block('Report init command duration')
        self.assertIn('id: contract-command-tests', runner)
        condition = next(line for line in report.splitlines() if line.lstrip().startswith('if:'))
        self.assertIn('always()', condition)
        self.assertIn("steps.contract-command-tests.outcome != 'skipped'", condition)


if __name__ == '__main__':
    unittest.main()
