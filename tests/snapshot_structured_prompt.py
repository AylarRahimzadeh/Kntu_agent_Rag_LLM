# -*- coding: utf-8 -*-
"""Write/verify the PE-T14 policy-structured-v1 prompt snapshots.

Usage (from the repository root):
    python tests/snapshot_structured_prompt.py --write
    python tests/snapshot_structured_prompt.py --check
"""
from __future__ import annotations

import argparse
import sys

from prompt_snapshot_lib import (
    check_structured_snapshots,
    write_structured_snapshots,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Structured policy prompt snapshot tool")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    if args.write:
        write_structured_snapshots()
        print("structured policy snapshots written")
        return 0

    problems = check_structured_snapshots()
    if problems:
        print("structured snapshot check FAILED ({} issue(s)):".format(len(problems)), file=sys.stderr)
        for problem in problems:
            print("  - {}".format(problem), file=sys.stderr)
        return 1
    print("structured snapshot check OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
