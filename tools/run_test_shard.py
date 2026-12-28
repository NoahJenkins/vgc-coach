#!/usr/bin/env python3
"""Run one of N equal parts of a test file: run_test_shard.py test_x.py 1 4

Every test the loader finds goes to exactly one part, so the parts together are
the whole file. validate.py uses this for a file that is slow on one core.
"""

from __future__ import annotations

import sys
import unittest


def flatten(suite: unittest.TestSuite) -> list[unittest.TestCase]:
    return [
        test
        for item in suite
        for test in (flatten(item) if isinstance(item, unittest.TestSuite) else [item])
    ]


def main(argv: list[str]) -> int:
    pattern, part, parts = argv[0], int(argv[1]), int(argv[2])
    tests = flatten(unittest.defaultTestLoader.discover("tests", pattern=pattern))
    selected = tests[part - 1 :: parts]
    if not selected:
        print(f"No tests in part {part} of {parts} of {pattern}", file=sys.stderr)
        return 5  # The same status that `python -m unittest` uses.
    result = unittest.TextTestRunner().run(unittest.TestSuite(selected))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
