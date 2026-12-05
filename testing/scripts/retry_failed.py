"""Build a retry suite from the failed cases of the latest P06 run.

Why: the generation tunnel (Kaggle + ngrok) can die mid-run. Re-running all 62
cases to fix six infra failures is wasteful; this keeps the evidence honest by
re-running *only* the failed scenario ids and producing a separate artifact.

Usage (from testing/):
    python scripts/retry_failed.py                 # latest P06_real_*.json
    python scripts/retry_failed.py --result promptfoo/results/P06_real_X.json
    python scripts/retry_failed.py --ids R26,R61   # explicit ids

Outputs:
    promptfoo/tests/P06_retry.yaml
    promptfoo/promptfooconfig.retry.yaml
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

TESTING = Path(__file__).resolve().parents[1]
PF = TESTING / "promptfoo"
REAL_TESTS = PF / "tests" / "P06_real.yaml"
REAL_CONFIG = PF / "promptfooconfig.real.yaml"
RETRY_TESTS = PF / "tests" / "P06_retry.yaml"
RETRY_CONFIG = PF / "promptfooconfig.retry.yaml"


def latest_result() -> Path:
    files = sorted(PF.glob("results/P06_real_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise SystemExit("no promptfoo/results/P06_real_*.json found")
    return files[0]


def failed_ids(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    results = (data.get("results") or {}).get("results") or []
    ids: list[str] = []
    for r in results:
        if r.get("success"):
            continue
        vars_ = (r.get("testCase") or {}).get("vars") or {}
        sid = vars_.get("scenario_id")
        if sid and sid not in ids:
            ids.append(sid)
    return ids


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="", help="path to a P06 result JSON")
    ap.add_argument("--ids", default="", help="comma-separated scenario ids (overrides --result)")
    args = ap.parse_args()

    if args.ids:
        ids = [x.strip() for x in args.ids.split(",") if x.strip()]
        source = "explicit --ids"
    else:
        path = Path(args.result) if args.result else latest_result()
        ids = failed_ids(path)
        source = str(path)

    if not ids:
        print("no failed cases — nothing to retry")
        return 0

    blocks = re.split(r"(?m)^(?=- description:)", REAL_TESTS.read_text(encoding="utf-8"))
    kept = [b for b in blocks if any(re.search(r'scenario_id:\s*"%s"' % re.escape(i), b) for i in ids)]
    missing = [i for i in ids if not any(re.search(r'scenario_id:\s*"%s"' % re.escape(i), b) for b in kept)]
    if missing:
        print("WARNING: ids not found in P06_real.yaml:", ", ".join(missing))

    RETRY_TESTS.write_text("".join(kept), encoding="utf-8")
    cfg = REAL_CONFIG.read_text(encoding="utf-8").replace(
        "tests: file://tests/P06_real.yaml", "tests: file://tests/P06_retry.yaml"
    )
    RETRY_CONFIG.write_text(cfg, encoding="utf-8")

    print(f"source: {source}")
    print(f"retry ids ({len(kept)}): {', '.join(ids)}")
    print("wrote:", RETRY_TESTS)
    print("wrote:", RETRY_CONFIG)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
