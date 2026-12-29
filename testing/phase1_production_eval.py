# -*- coding: utf-8 -*-
"""Production retrieval-only evaluation with strict/canonical/alias metrics.

Wraps the same ``POST /search`` protocol as ``testing/b1_retrieval_only.py``
but stores all top-k source paths (not only the first five) and computes the
three node matching modes:

* strict     — legacy 60-char normalised substring match (baseline metric)
* canonical  — segment-wise canonical ordered match
* alias      — canonical + documented token/annotation aliases
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.b1_real_eval import load_eval_doc_map  # noqa: E402
from testing.eval_manifest import collect_manifest, write_manifest  # noqa: E402
from testing.node_aware_metrics import (  # noqa: E402
    load_jsonl,
    source_hit_modes,
)

DEFAULT_GOLD = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)
DEFAULT_TABLE20 = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_table_20.jsonl"
)


def _load_backend_env() -> None:
    path = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend" / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" not in line or line.strip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _rate(n: int, d: int) -> Optional[float]:
    return round(n / d, 4) if d else None


def _empty_bucket() -> Dict[str, int]:
    return {
        "doc_hit": 0,
        "node_strict": 0,
        "node_canonical": 0,
        "node_alias": 0,
    }


def _summary(records: List[Dict[str, Any]], items: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_id = {row["id"]: row for row in records}
    positives = [row for row in records if row.get("relevant")]
    buckets = {
        "overall": {k: _empty_bucket() for k in (1, 5, 10)},
        "by_table_flag": {
            "table_20": {k: _empty_bucket() for k in (1, 5, 10)},
            "non_table_147": {k: _empty_bucket() for k in (1, 5, 10)},
        },
        "by_category": defaultdict(lambda: {k: _empty_bucket() for k in (1, 5, 10)}),
    }
    item_by_id = {item["id"]: item for item in items if item.get("ok")}
    for record in positives:
        item = item_by_id.get(record["id"])
        if item is None:
            continue
        top = item.get("top") or []
        group = "table_20" if record.get("table_based") else "non_table_147"
        category = str(record.get("category") or "unknown")
        for k in (1, 5, 10):
            subset = top[:k]
            modes = source_hit_modes(
                record,
                source_docs=[s.get("doc_id") for s in subset],
                source_paths=[s.get("node_path") for s in subset],
                doc_map=_DOC_MAP,
            )
            for bucket in (
                buckets["overall"][k],
                buckets["by_table_flag"][group][k],
                buckets["by_category"][category][k],
            ):
                bucket["doc_hit"] += int(bool(modes["doc_hit"]))
                bucket["node_strict"] += int(modes["node_hit_strict"] is True)
                bucket["node_canonical"] += int(modes["node_hit_canonical"] is True)
                bucket["node_alias"] += int(modes["node_hit_alias"] is True)

    def finish(per_k: Dict[int, Dict[str, int]], n: int) -> Dict[str, Any]:
        out: Dict[str, Any] = {"n": n}
        for k, bucket in per_k.items():
            out[f"k{k}"] = {
                key: {"count": value, "rate": _rate(value, n)}
                for key, value in bucket.items()
            }
        return out

    table_n = sum(1 for r in positives if r.get("table_based"))
    category_n: Dict[str, int] = defaultdict(int)
    for record in positives:
        category_n[str(record.get("category") or "unknown")] += 1
    return {
        "overall": finish(buckets["overall"], len(positives)),
        "by_table_flag": {
            "table_20": finish(buckets["by_table_flag"]["table_20"], table_n),
            "non_table_147": finish(
                buckets["by_table_flag"]["non_table_147"], len(positives) - table_n
            ),
        },
        "by_category": {
            name: finish(per_k, category_n[name])
            for name, per_k in sorted(buckets["by_category"].items())
        },
    }


_DOC_MAP: Dict[str, str] = {}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--base-url", default="")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--sleep", type=float, default=0.15)
    args = parser.parse_args(argv)

    _load_backend_env()
    base_url = (args.base_url or os.environ.get("RAG_REMOTE_URL") or "").rstrip("/")
    if not base_url:
        parser.error("--base-url or RAG_REMOTE_URL is required")
    key = str(os.environ.get("RAG_REMOTE_API_KEY") or "").strip()
    headers = {"ngrok-skip-browser-warning": "true", "Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    global _DOC_MAP
    _DOC_MAP = load_eval_doc_map()
    records = load_jsonl(args.gold)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest = collect_manifest(args.gold, stage="phase1_production_v3", engine_url=base_url)
    manifest["top_k"] = args.top_k
    manifest_path = write_manifest(args.out_dir, manifest)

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
        top = [
            {
                "doc_id": s.get("doc_id"),
                "doc_name": s.get("doc_name"),
                "node_path": s.get("node_path"),
                "score": s.get("score"),
                "chunk_id": s.get("chunk_id"),
                "retriever": s.get("retriever"),
            }
            for s in sources[: args.top_k]
        ]
        modes = source_hit_modes(
            record,
            source_docs=[s.get("doc_id") for s in top],
            source_paths=[s.get("node_path") for s in top],
            doc_map=_DOC_MAP,
        )
        item = {
            "id": record.get("id"),
            "category": record.get("category"),
            "ok": True,
            "elapsed_s": elapsed,
            "n_sources": len(sources),
            "doc_hit": modes["doc_hit"],
            "node_hit": modes["node_hit_strict"],
            "node_hit_strict": modes["node_hit_strict"],
            "node_hit_canonical": modes["node_hit_canonical"],
            "node_hit_alias": modes["node_hit_alias"],
            "gold_docs": [
                _DOC_MAP.get(rel.get("doc", ""), rel.get("doc", ""))
                for rel in (record.get("relevant") or [])
            ],
            "top": top,
        }
        items.append(item)
        print(
            f"[{index}/{len(records)}] {record.get('id')} "
            f"doc={modes['doc_hit']} strict={modes['node_hit_strict']} "
            f"canon={modes['node_hit_canonical']} alias={modes['node_hit_alias']}",
            flush=True,
        )
        time.sleep(args.sleep)

    summary = {
        "engine": base_url,
        "dataset": str(args.gold),
        "top_k": args.top_k,
        "manifest": str(manifest_path),
        "n_total": len(records),
        "n_ok": sum(1 for i in items if i.get("ok")),
        "errors": errors,
        "metrics": _summary(records, items),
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
