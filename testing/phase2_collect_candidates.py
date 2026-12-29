# -*- coding: utf-8 -*-
"""Collect raw hybrid candidate pools for Phase 2 retrieval experiments.

Calls the production ``POST /search`` endpoint with ``rerank=false`` and a
deep ``top_k`` so the returned list is the hybrid (dense + BM25 RRF) ranking
without the engine cross-encoder.  The saved pools let Phase 2 evaluate
node-aware reranking variants against the live index without changing the
server or rebuilding the corpus.

Usage:
    python testing/phase2_collect_candidates.py \
        --out-dir testing/reports/phase2_prod_v3_hybrid40_20261228 --top-k 40
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.phase1_production_eval import _load_backend_env, _rate  # noqa: E402
from testing.eval_manifest import collect_manifest, write_manifest  # noqa: E402

DEFAULT_GOLD = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)


def fetch_one(
    record: Dict[str, Any],
    *,
    base_url: str,
    headers: Dict[str, str],
    top_k: int,
    retries: int = 3,
) -> Dict[str, Any]:
    payload = {
        "question": record["question"],
        "agent_mode": "rag",
        "top_k": top_k,
        "rerank": False,
        "filters": {"status": "current"},
    }
    started = time.perf_counter()
    last_error: Any = None
    for attempt in range(retries):
        try:
            response = requests.post(
                base_url + "/search", headers=headers, json=payload, timeout=180
            )
            if response.status_code == 200:
                data = response.json()
                sources = data.get("sources") or []
                return {
                    "id": record["id"],
                    "category": record.get("category"),
                    "ok": True,
                    "elapsed_s": round(time.perf_counter() - started, 3),
                    "n_sources": len(sources),
                    "reranked": data.get("reranked"),
                    "sources": [
                        {
                            "doc_id": s.get("doc_id"),
                            "doc_name": s.get("doc_name"),
                            "chunk_id": s.get("chunk_id"),
                            "node_path": s.get("node_path"),
                            "excerpt": s.get("excerpt"),
                            "score": s.get("score"),
                            "retriever": s.get("retriever"),
                        }
                        for s in sources
                    ],
                }
            last_error = f"HTTP {response.status_code}"
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
        time.sleep(1.0 + attempt)
    return {
        "id": record["id"],
        "category": record.get("category"),
        "ok": False,
        "error": last_error,
        "elapsed_s": round(time.perf_counter() - started, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--base-url", default="")
    parser.add_argument("--top-k", type=int, default=40)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()

    _load_backend_env()
    base_url = (args.base_url or os.environ.get("RAG_REMOTE_URL") or "").rstrip("/")
    if not base_url:
        parser.error("--base-url or RAG_REMOTE_URL is required")
    key = str(os.environ.get("RAG_REMOTE_API_KEY") or "").strip()
    headers = {"ngrok-skip-browser-warning": "true", "Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    records = [
        json.loads(line)
        for line in args.gold.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    items_path = args.out_dir / "items.jsonl"

    # Resume: keep previously successful items.
    done: Dict[str, Dict[str, Any]] = {}
    if items_path.exists():
        for line in items_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("ok"):
                done[item["id"]] = item
    pending = [r for r in records if r["id"] not in done]
    print(f"resume: {len(done)} done, {len(pending)} pending", flush=True)

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {
            pool.submit(
                fetch_one,
                record,
                base_url=base_url,
                headers=headers,
                top_k=args.top_k,
            ): record
            for record in pending
        }
        completed = 0
        for future in as_completed(futures):
            item = future.result()
            done[item["id"]] = item
            completed += 1
            print(
                f"[{completed}/{len(pending)}] {item['id']} ok={item['ok']} "
                f"n={item.get('n_sources')} elapsed={item.get('elapsed_s')}s",
                flush=True,
            )

    ordered = [done[r["id"]] for r in records if r["id"] in done]
    items_path.write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in ordered) + "\n",
        encoding="utf-8",
    )
    manifest = collect_manifest(
        args.gold, stage="phase2_hybrid_candidates", engine_url=base_url
    )
    manifest["top_k"] = args.top_k
    manifest["rerank"] = False
    manifest["workers"] = args.workers
    manifest_path = write_manifest(args.out_dir, manifest)
    summary = {
        "engine": base_url,
        "dataset": str(args.gold),
        "top_k": args.top_k,
        "workers": args.workers,
        "manifest": str(manifest_path),
        "n_total": len(records),
        "n_ok": sum(1 for item in ordered if item.get("ok")),
        "errors": sum(1 for item in ordered if not item.get("ok")),
        "elapsed_s": round(time.perf_counter() - started, 1),
        "avg_sources": _rate(
            sum(len(item.get("sources") or []) for item in ordered if item.get("ok")),
            max(1, sum(1 for item in ordered if item.get("ok"))),
        ),
    }
    (args.out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
