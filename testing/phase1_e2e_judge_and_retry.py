# -*- coding: utf-8 -*-
"""Finish the Phase 1 end-to-end run: retry transient mock turn + add LLM judge.

Reads the merged 167-question run, retries any ``mock``/failed turns against
the local backend, judges every answered item with the same judge used by the
baseline B2/B3 run, and writes a complete copy with ``summary.json``.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing import b1_real_eval as ev  # noqa: E402
from testing.eval_manifest import collect_manifest, write_manifest  # noqa: E402

BACKEND_ENV = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend" / ".env"
DEFAULT_GOLD = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)
DEFAULT_RUN = ROOT / "testing" / "reports" / "phase1_prod_v3_e2e_all167_20261228"


def load_backend_env() -> None:
    if not BACKEND_ENV.exists():
        return
    for line in BACKEND_ENV.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" not in line or line.strip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


async def retry_turn(
    client: httpx.AsyncClient, record: dict, doc_map: Dict[str, str]
) -> Dict[str, Any]:
    payload, latency, error = await ev.ask_backend(client, record["question"])
    item: Dict[str, Any] = {
        "id": record["id"],
        "category": record["category"],
        "question": record["question"],
        "expected_decision": ev.expected_decision(record),
        "latency_s": round(latency, 3),
        "ok": payload is not None,
        "error": error,
    }
    if payload is not None:
        sources = payload.get("sources") or []
        item.update(
            {
                "answer": payload.get("answer") or "",
                "sources": sources,
                "mock": bool(payload.get("mock")),
                "policy_decision": payload.get("policy_decision"),
                "policy_confidence": payload.get("policy_confidence"),
                "retrieval": ev.retrieval_metrics(record, sources, doc_map),
                "citations": ev.citation_metrics(payload.get("answer") or "", sources),
            }
        )
    return item


async def judge_all(
    items: List[Dict[str, Any]],
    records: Dict[str, dict],
    base: str,
    model: str,
    key: str,
    concurrency: int,
) -> None:
    semaphore = asyncio.Semaphore(max(1, concurrency))

    async with httpx.AsyncClient(timeout=200.0, verify=False) as client:
        async def one(item: Dict[str, Any]) -> None:
            existing = item.get("judge")
            if isinstance(existing, dict) and "error" not in existing:
                return
            record = records.get(item["id"])
            if not item.get("ok") or record is None:
                return
            async with semaphore:
                for attempt in range(2):
                    result = await ev.judge_item(
                        client,
                        base,
                        model,
                        key,
                        record,
                        str(item.get("answer") or ""),
                        item.get("sources") or [],
                    )
                    if "error" not in result or attempt == 1:
                        item["judge"] = result
                        break
                    await asyncio.sleep(1.5)
            judge = item.get("judge") or {}
            print(
                f"  judged {item['id']} "
                f"f={judge.get('faithfulness')} c={judge.get('completeness')} "
                f"s={judge.get('support')} err={judge.get('error')}",
                flush=True,
            )

        await asyncio.gather(*(one(item) for item in items))


async def run(args: argparse.Namespace) -> int:
    load_backend_env()
    base, model, key = ev._llm_config()
    if args.judge and not base:
        print("JUDGE BLOCKED: LMSTUDIO_BASE_URL is empty")
        return 2

    records_list = ev.load_gold(args.gold)
    records = {r["id"]: r for r in records_list}
    doc_map = ev.load_eval_doc_map()
    items = [
        json.loads(line)
        for line in (args.run_dir / "items.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    # Retry transient mock/error turns against the local backend.
    async with httpx.AsyncClient(base_url=args.backend.rstrip("/"), timeout=300.0) as client:
        for index, item in enumerate(items):
            needs_retry = (not item.get("ok")) or bool(item.get("mock")) or not item.get("policy_decision")
            if not needs_retry:
                continue
            record = records[item["id"]]
            print(f"RETRY {item['id']} (ok={item.get('ok')} mock={item.get('mock')})", flush=True)
            for attempt in range(3):
                fresh = await retry_turn(client, record, doc_map)
                if fresh.get("ok") and not fresh.get("mock") and fresh.get("policy_decision"):
                    items[index] = fresh
                    print(
                        f"  -> ok decision={fresh.get('policy_decision')} lat={fresh.get('latency_s')}s",
                        flush=True,
                    )
                    break
                print(f"  attempt {attempt + 1} still failed: {fresh.get('error')}", flush=True)
                await asyncio.sleep(3)

    if args.judge:
        started = time.time()
        await judge_all(items, records, base, model, key, args.judge_concurrency)
        print(f"judging finished in {time.time() - started:.1f}s", flush=True)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "items.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in items) + "\n",
        encoding="utf-8",
    )
    summary = ev.summarise(items)
    manifest = collect_manifest(
        args.gold,
        stage="phase1_prod_v3_e2e_judged",
        engine_url=args.engine_url,
        backend_url=args.backend,
        judge_model=model if args.judge else None,
    )
    manifest_path = write_manifest(args.out_dir, manifest)
    summary.update(
        {
            "dataset": str(args.gold.resolve()),
            "backend": args.backend,
            "judge_model": model if args.judge else None,
            "judge_enabled": bool(args.judge),
            "sample": 0,
            "manifest": str(manifest_path),
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
    )
    (args.out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    parser.add_argument(
        "--out-dir", type=Path, default=DEFAULT_RUN / "judged"
    )
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--engine-url", default="https://unsnap-reapply-confetti.ngrok-free.dev"
    )
    parser.add_argument("--judge", action="store_true")
    parser.add_argument("--judge-concurrency", type=int, default=3)
    args = parser.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
