"""Seed the existing real acceptance fixture with process-specific barriers."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests.fixtures import board_finish_acceptance as fixture


def main(root):
    probe = fixture.PROBE_SOURCE
    anchor = "{'kind': kind, 'head': head}"
    barrier = "while not (area / 'release').exists():"
    if probe.count(anchor) != 1 or probe.count(barrier) != 1:
        raise ValueError('The base probe changed')
    probe = probe.replace(anchor, "{'kind': kind, 'head': head, 'pid': os.getpid()}")
    fixture.PROBE_SOURCE = probe.replace(barrier, (
        "while not (area / 'release').exists() and "
        "not (area / ('release-' + str(os.getpid()))).exists():"
    ))
    print(json.dumps(fixture.prepare(root, False, True)))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
