# -*- coding: utf-8 -*-
"""Run the 167-question e2e B2/B3 evaluation in parallel worker chunks.

Spawns ``testing/b1_real_eval.py`` with three demo users (one per worker),
waits for completion, and merges the per-part ``items.jsonl`` files in the
original frozen-dataset order into ``<out-root>/items.jsonl``.

Usage:
    python testing/phase2_run_e2e_all167.py \
      --out-root testing/reports/phase2_prod_v3_e2e_all167_20261228
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]
GOLD = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-root", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--gold", type=Path, default=GOLD)
    parser.add_argument(
        "--engine-url", default="https://unsnap-reapply-confetti.ngrok-free.dev"
    )
    args = parser.parse_args()

    records = [
        json.loads(line)
        for line in args.gold.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    users = ["student", "sara", "ali"]
    n_workers = max(1, min(args.workers, len(users)))
    parts = args.out_root / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    procs = []
    started = time.time()
    for index in range(n_workers):
        user = users[index]
        ids = [row["id"] for row in records[index::n_workers]]
        out = parts / f"part{index}"
        out.mkdir(parents=True, exist_ok=True)
        log = out / "run.log"
        env = os.environ.copy()
        env["B1_EVAL_USER"] = user
        env["PYTHONUTF8"] = "1"
        cmd = [
            sys.executable,
            str(ROOT / "testing" / "b1_real_eval.py"),
            "--gold", str(args.gold),
            "--out-dir", str(out),
            "--ids", ",".join(ids),
            "--engine-url", args.engine_url,
        ]
        handle = log.open("w", encoding="utf-8")
        proc = subprocess.Popen(
            cmd, cwd=str(ROOT), env=env, stdout=handle, stderr=subprocess.STDOUT
        )
        procs.append((index, user, proc, handle, out, log))
        print(f"started part{index} user={user} n={len(ids)} pid={proc.pid}", flush=True)

    while any(proc.poll() is None for _, _, proc, _, _, _ in procs):
        time.sleep(5)

    all_items = {}
    for index, user, proc, handle, out, log in procs:
        handle.close()
        items_path = out / "items.jsonl"
        count = 0
        if items_path.exists():
            for line in items_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                all_items[item["id"]] = item
                count += 1
        print(
            f"done part{index} rc={proc.returncode} items={count} "
            f"elapsed={round(time.time() - started, 1)}s",
            flush=True,
        )

    merged = [all_items[row["id"]] for row in records if row["id"] in all_items]
    (args.out_root / "items.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in merged) + "\n",
        encoding="utf-8",
    )
    print(
        f"merged={len(merged)}/{len(records)} total_elapsed={round(time.time() - started, 1)}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
