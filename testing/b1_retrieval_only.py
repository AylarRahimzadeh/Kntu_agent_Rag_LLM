# -*- coding: utf-8 -*-
"""Retrieval-only B1 check against the live engine.

This does not call the backend or the LLM. It sends each B1-production question
to the engine's ``/search`` and reuses the exact doc/node matching helpers from
``testing/b1_real_eval.py`` so the numbers are comparable to B2/B3.

Usage:
    python testing/b1_retrieval_only.py --out-dir testing/reports/b1_retrieval_20261214
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.b1_real_eval import (  # noqa: E402
    load_eval_doc_map,
    retrieval_metrics,
)
from testing.eval_manifest import collect_manifest, write_manifest  # noqa: E402

DEFAULT_GOLD = ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209" / "b1_production_kept.jsonl"


def load_gold(path: Path) -> List[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--ids-from", type=Path, default=None,
                        help="Optional B2 items.jsonl; only its question ids are evaluated.")
    parser.add_argument("--base-url", default=os.environ.get("RAG_REMOTE_URL", ""),
                        help="Engine base URL; defaults to RAG_REMOTE_URL")
    parser.add_argument("--api-key", default=os.environ.get("RAG_REMOTE_API_KEY", ""),
                        help="Bearer key; defaults to RAG_REMOTE_API_KEY")
    parser.add_argument("--api-key-file", type=Path, default=None,
                        help="Optional file containing the bearer key (overrides --api-key)")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--sleep", type=float, default=0.15)
    args = parser.parse_args()

    base_url = str(args.base_url or "").rstrip("/")
    if not base_url:
        parser.error("--base-url or RAG_REMOTE_URL is required")
    key = (
        args.api_key_file.read_text(encoding="ascii").strip()
        if args.api_key_file
        else str(args.api_key or "").strip()
    )
    headers = {
        "ngrok-skip-browser-warning": "true",
        "Content-Type": "application/json",
    }
    if key:
        headers["Authorization"] = f"Bearer {key}"
    doc_map = load_eval_doc_map()
    records = load_gold(args.gold)
    if args.ids_from:
        wanted = {
            json.loads(line)["id"]
            for line in args.ids_from.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        records = [record for record in records if record.get("id") in wanted]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest = collect_manifest(
        args.gold,
        stage="b1_retrieval_only",
        engine_url=base_url,
    )
    manifest["top_k"] = args.top_k
    manifest_path = write_manifest(args.out_dir, manifest)
    print(f"manifest: {manifest_path}", flush=True)
    items: List[Dict[str, Any]] = []
    errors = 0

    for index, record in enumerate(records, start=1):
        payload = {
            "question": record["question"],
            "agent_mode": "rag",
            "top_k": args.top_k,
            "filters": {"status": "current"},
        }
        started = time.perf_counter()
        response = None
        last_error = None
        for attempt in range(3):
            try:
                response = requests.post(
                    base_url + "/search", headers=headers, json=payload, timeout=120
                )
                if response.status_code == 200:
                    break
                last_error = f"HTTP {response.status_code}"
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(1.0 + attempt)
        elapsed = round(time.perf_counter() - started, 2)

        if response is None or response.status_code != 200:
            errors += 1
            items.append(
                {
                    "id": record.get("id"),
                    "category": record.get("category"),
                    "ok": False,
                    "error": last_error,
                    "elapsed_s": elapsed,
                }
            )
            print(f"[{index}/{len(records)}] {record.get('id')} ERROR {last_error}", flush=True)
            continue

        data = response.json()
        sources = data.get("sources") or []
        metrics = retrieval_metrics(record, sources, doc_map)
        items.append(
            {
                "id": record.get("id"),
                "category": record.get("category"),
                "ok": True,
                "elapsed_s": elapsed,
                "n_sources": len(sources),
                "doc_hit": metrics["doc_hit"],
                "node_hit": metrics["node_hit"],
                "gold_docs": metrics["gold_docs"],
                "top": [
                    {
                        "doc_id": source.get("doc_id"),
                        "score": source.get("score"),
                        "node_path": source.get("node_path"),
                    }
                    for source in sources[:5]
                ],
            }
        )
        print(
            f"[{index}/{len(records)}] {record.get('id')} "
            f"doc={metrics['doc_hit']} node={metrics['node_hit']} n={len(sources)}",
            flush=True,
        )
        time.sleep(args.sleep)

    ok = [item for item in items if item.get("ok")]
    by_category: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"n": 0, "doc_hit": 0, "node_known": 0, "node_hit": 0}
    )
    for item in ok:
        bucket = by_category[item["category"]]
        bucket["n"] += 1
        bucket["doc_hit"] += int(bool(item["doc_hit"]))
        if item.get("node_hit") is not None:
            bucket["node_known"] += 1
            bucket["node_hit"] += int(bool(item["node_hit"]))

    summary = {
        "engine": base_url,
        "dataset": str(args.gold),
        "dataset_sha256": manifest.get("dataset_sha256"),
        "top_k": args.top_k,
        "manifest": str(manifest_path),
        "n_total": len(records),
        "n_ok": len(ok),
        "errors": errors,
        "retrieval_doc_hit": round(
            sum(1 for item in ok if item["doc_hit"]) / len(ok), 4
        ) if ok else None,
        "retrieval_node_hit": round(
            sum(1 for item in ok if item.get("node_hit")) /
            sum(1 for item in ok if item.get("node_hit") is not None), 4
        ) if any(item.get("node_hit") is not None for item in ok) else None,
        "latency_p50_s": round(sorted(item["elapsed_s"] for item in ok)[len(ok) // 2], 2) if ok else None,
        "by_category": {
            category: {
                "n": bucket["n"],
                "doc_hit": round(bucket["doc_hit"] / bucket["n"], 4) if bucket["n"] else None,
                "node_hit": round(bucket["node_hit"] / bucket["node_known"], 4)
                if bucket["node_known"] else None,
            }
            for category, bucket in sorted(by_category.items())
        },
    }

    (args.out_dir / "items.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in items) + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
