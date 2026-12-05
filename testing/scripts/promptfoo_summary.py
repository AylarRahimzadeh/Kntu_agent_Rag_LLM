"""Summarise promptfoo JSON result files into a compact pass/fail table.

Usage:
    python scripts/promptfoo_summary.py promptfoo/results/P0*.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def describe(result: dict) -> str:
    tc = result.get("testCase") or {}
    desc = tc.get("description")
    if desc:
        return str(desc)
    vars_ = tc.get("vars") or {}
    return str(vars_.get("scenario_id") or vars_.get("question") or "(unnamed)")[:80]


def main(paths: list[str]) -> int:
    # Windows consoles default to cp1252 and crash on Persian output; force UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    for name in paths:
        path = Path(name)
        if not path.exists():
            print(f"MISSING {path}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        results = (data.get("results") or {}).get("results") or []
        passed = sum(1 for r in results if r.get("success"))
        print(f"\n## {path.name}: {passed}/{len(results)} passed")
        for r in results:
            ok = "PASS" if r.get("success") else "FAIL"
            reason = ((r.get("gradingResult") or {}).get("reason") or "").strip().replace("\n", " ")
            print(f"- [{ok}] {describe(r)}" + (f" — {reason[:140]}" if not r.get("success") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
