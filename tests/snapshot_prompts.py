# -*- coding: utf-8 -*-
"""Write or verify the PE-T00 prompt snapshot baseline.

Usage (from the repository root):

    python tests/snapshot_prompts.py --write
    python tests/snapshot_prompts.py --check
"""
from __future__ import annotations

import argparse
import sys

from prompt_snapshot_lib import (
    ALL_PATHS,
    benchmark_available,
    check_snapshots,
    write_snapshots,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Prompt snapshot baseline tool")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--write",
        action="store_true",
        help="create/update tests/fixtures/prompts from the current code",
    )
    group.add_argument(
        "--check",
        action="store_true",
        help="verify the current code still matches the committed baseline",
    )
    parser.add_argument(
        "--paths",
        nargs="+",
        choices=ALL_PATHS,
        default=list(ALL_PATHS),
        help="limit to one or more prompt paths",
    )
    args = parser.parse_args(argv)

    paths = tuple(args.paths)
    if "benchmark" in paths and not benchmark_available():
        print(
            "benchmark path unavailable (install the engine dependencies, e.g. numpy)",
            file=sys.stderr,
        )
        return 2

    if args.write:
        write_snapshots(paths)
        print("snapshots written: {}".format(", ".join(paths)))
        return 0

    problems = check_snapshots(paths)
    if problems:
        print("snapshot check FAILED ({} issue(s)):".format(len(problems)), file=sys.stderr)
        for problem in problems:
            print("  - {}".format(problem), file=sys.stderr)
        return 1
    print("snapshot check OK: {}".format(", ".join(paths)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
