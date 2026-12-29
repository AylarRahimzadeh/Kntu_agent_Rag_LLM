# -*- coding: utf-8 -*-
"""Collect production ``/rerank`` scores for cached Phase 2 candidate pools.

Each cached item is a hybrid top-N list from ``phase2_collect_candidates.py``.
For a given passage-building mode this script calls the engine's batched
``POST /rerank`` endpoint and stores the full score vector aligned with the
pool (``rerank_scores.jsonl``), enabling offline analysis of selection rules
without repeating GPU work.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.phase1_production_eval import _load_backend_env  # noqa: E402
from testing.phase2_node_utils import compact_node_path  # noqa: E402

DEFAULT_POOLS = ROOT / "testing" / "reports" / "phase2_prod_v3_hybrid40_20261228"


def build_passage(source: Dict[str, Any], mode: str, max_chars: int) -> str:
    excerpt = str(source.get("excerpt") or "")
    path = str(source.get("node_path") or "")
    compact = compact_node_path(path)
    if mode == "text":
        return excerpt[:max_chars]
    if mode == "path_prefix":
        return f"مسیر: {compact}\n{excerpt[:max_chars]}"
    if mode == "path_suffix":
        body = excerpt[: max(200, max_chars - len(compact) - 10)]
        return f"{body}\nمسیر: {compact}"
    if mode == "path_only":
        return compact
    if mode == "entity_prefix":
        segments = [part.strip() for part in path.split(">") if part.strip()]
        entity = segments[-1] if segments else ""
        if entity.startswith("جدول:") and len(segments) >= 2:
            entity = segments[-2]
        return f"{entity}\n{excerpt[:max_chars]}"
    raise ValueError(f"unknown passage mode: {mode}")


def rerank_one(
    item: Dict[str, Any],
    *,
    base_url: str,
    headers: Dict[str, str],
    mode: str,
    max_chars: int,
    retries: int = 4,
) -> Dict[str, Any]:
    question = item["question"]
    sources = item.get("sources") or []
    passages = [build_passage(s, mode, max_chars) for s in sources]
    last_error = None
    started = time.perf_counter()
    for attempt in range(retries):
        try:
            response = requests.post(
                base_url + "/rerank",
                headers=headers,
                json={"queries": [question], "passages": passages},
                timeout=240,
            )
            if response.status_code == 200:
                matrix = response.json().get("scores") or []
                if matrix and len(matrix[0]) == len(passages):
                    return {
                        "id": item["id"],
                        "ok": True,
                        "elapsed_s": round(time.perf_counter() - started, 3),
                        "chunk_ids": [s.get("chunk_id") for s in sources],
                        "scores": [float(x) for x in matrix[0]],
                    }
                last_error = "malformed /rerank response"
            else:
                last_error = f"HTTP {response.status_code}"
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
        time.sleep(1.5 * (attempt + 1))
    return {
        "id": item["id"],
        "ok": False,
        "error": last_error,
        "elapsed_s": round(time.perf_counter() - started, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pools-dir", type=Path, default=DEFAULT_POOLS)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument(
        "--passage-mode",
        choices=("text", "path_prefix", "path_suffix", "path_only", "entity_prefix"),
        default="text",
    )
    parser.add_argument("--max-chars", type=int, default=1200)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--skip-negatives", action="store_true")
    parser.add_argument("--base-url", default="")
    args = parser.parse_args()

    _load_backend_env()
    base_url = (args.base_url or os.environ.get("RAG_REMOTE_URL") or "").rstrip("/")
    if not base_url:
        parser.error("--base-url or RAG_REMOTE_URL is required")
    key = str(os.environ.get("RAG_REMOTE_API_KEY") or "").strip()
    headers = {"ngrok-skip-browser-warning": "true", "Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    pool_items = [
        json.loads(line)
        for line in (args.pools_dir / "items.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    pool_items = [item for item in pool_items if item.get("ok")]
    frozen_path = (
        ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
        / "b1_production_167_reviewed.jsonl"
    )
    frozen_rows = [
        json.loads(line)
        for line in frozen_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    questions = {row["id"]: row["question"] for row in frozen_rows}
    if args.skip_negatives:
        positive_ids = {row["id"] for row in frozen_rows if row.get("relevant")}
        pool_items = [item for item in pool_items if item["id"] in positive_ids]
    for item in pool_items:
        item["question"] = questions[item["id"]]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out_dir / "rerank_scores.jsonl"
    done: Dict[str, Dict[str, Any]] = {}
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                if record.get("ok"):
                    done[record["id"]] = record
    pending = [item for item in pool_items if item["id"] not in done]
    print(f"resume: {len(done)} done, {len(pending)} pending", flush=True)

    lock = threading.Lock()
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        futures = {
            executor.submit(
                rerank_one,
                item,
                base_url=base_url,
                headers=headers,
                mode=args.passage_mode,
                max_chars=args.max_chars,
            ): item
            for item in pending
        }
        completed = 0
        for future in as_completed(futures):
            result = future.result()
            with lock:
                done[result["id"]] = result
                completed += 1
                # Persist incrementally so a network drop does not lose work.
                ordered = [
                    done[row["id"]] for row in pool_items if row["id"] in done
                ]
                out_path.write_text(
                    "\n".join(json.dumps(r, ensure_ascii=False) for r in ordered) + "\n",
                    encoding="utf-8",
                )
            if not result.get("ok") or completed % 10 == 0 or completed == len(pending):
                print(
                    f"[{completed}/{len(pending)}] {result['id']} "
                    f"ok={result.get('ok')} elapsed={result.get('elapsed_s')}s",
                    flush=True,
                )

    ordered = [done[row["id"]] for row in pool_items if row["id"] in done]
    summary = {
        "passage_mode": args.passage_mode,
        "max_chars": args.max_chars,
        "n": len(ordered),
        "ok": sum(1 for r in ordered if r.get("ok")),
        "errors": sum(1 for r in ordered if not r.get("ok")),
        "elapsed_s": round(time.perf_counter() - started, 1),
    }
    (args.out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
