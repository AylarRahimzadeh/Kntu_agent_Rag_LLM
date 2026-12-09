# -*- coding: utf-8 -*-
"""A5 smoke harness — verify the deployed engine, without clearing flags by default.

Usage:
    python testing/a5_smoke.py --base-url https://<tunnel> --api-key <key>
    python testing/a5_smoke.py --base-url ... --clear-reindex --yes
    python testing/a5_smoke.py --json-out testing/reports/.../smoke.json

If ``RAG_REMOTE_URL`` / ``RAG_REMOTE_API_KEY`` are set they are used as defaults.
The harness exits 2 (BLOCKED) when no URL is configured, 1 on a failed check,
and 0 only when every check passes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUILD_ID = "phase3-v1"
DEFAULT_EXPECTED = 1861
DEFAULT_CHUNKS = ROOT / "dataset-audit" / "knowledge" / "chunks.jsonl"
INDEX_STATE = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend" / "index_state.json"

SEARCHES = (
    {
        "question": "شرایط فارغ‌التحصیلی در شیوه‌نامه اجرایی آموزش چیست؟",
        "doc_id": "all-regulation-001",
        "fields": {
            "approval_date": "1402/07/01",
            "status": "current",
            "calendar": "jalali",
        },
    },
    {
        "question": "الحاقیه دستورالعمل دکتری پژوهش محور چه تاریخ تصویب و اجرایی دارد؟",
        "doc_id": "doctorate-regulation_amendment-001",
        "fields": {
            "amendment_date": "1394/02/01",
            "effective_date": "1394/02/01",
        },
    },
)
FORBIDDEN_DOC_ID = "bachelor-regulation_amendment-001"


def _headers(api_key: Optional[str]) -> Dict[str, str]:
    headers = {
        "Accept": "application/json",
        "ngrok-skip-browser-warning": "true",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def check_health(payload: Dict[str, Any], expected: int) -> Dict[str, Any]:
    checks = {
        "status_ok": payload.get("status") == "ok",
        "phase3_count": payload.get("phase3_chunks") == expected,
        "indexed_count": payload.get("indexed_chunks") == expected,
        "bm25_count": payload.get("bm25_chunks") == expected,
        "phase3_path_set": bool(payload.get("phase3_chunks_path")),
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "observed": {
            "phase3_chunks": payload.get("phase3_chunks"),
            "indexed_chunks": payload.get("indexed_chunks"),
            "bm25_chunks": payload.get("bm25_chunks"),
            "phase3_chunks_path": payload.get("phase3_chunks_path"),
            "embedding_model": payload.get("embedding_model"),
        },
    }


def check_chunks_status(
    payload: Dict[str, Any], expected: int, build_id: str
) -> Dict[str, Any]:
    checks = {
        "phase3_count": payload.get("phase3_count") == expected,
        "bm25_count": payload.get("bm25_count") == expected,
        "chroma_count": (payload.get("chroma_count") or 0) >= expected,
        "build_id": payload.get("build_id") == build_id,
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "observed": {
            "phase3_count": payload.get("phase3_count"),
            "bm25_count": payload.get("bm25_count"),
            "chroma_count": payload.get("chroma_count"),
            "build_id": payload.get("build_id"),
            "collection": payload.get("collection"),
        },
    }


def find_source(sources: List[Dict[str, Any]], doc_id: str) -> Optional[Dict[str, Any]]:
    for source in sources or []:
        if source.get("doc_id") == doc_id:
            return source
    return None


def check_search(
    source: Optional[Dict[str, Any]],
    expected_fields: Dict[str, str],
) -> Dict[str, Any]:
    if source is None:
        return {"ok": False, "missing_doc": True, "checks": {}, "observed": {}}
    checks = {
        field: source.get(field) == value
        for field, value in expected_fields.items()
    }
    observed = {field: source.get(field) for field in expected_fields}
    return {
        "ok": all(checks.values()),
        "missing_doc": False,
        "checks": checks,
        "observed": observed,
    }


def check_forbidden(sources: List[Dict[str, Any]]) -> Dict[str, Any]:
    found = [s for s in sources or [] if s.get("doc_id") == FORBIDDEN_DOC_ID]
    return {"ok": not found, "found": len(found), "doc_id": FORBIDDEN_DOC_ID}


def run(
    base_url: str,
    api_key: Optional[str],
    *,
    build_id: str = DEFAULT_BUILD_ID,
    expected: int = DEFAULT_EXPECTED,
    timeout: float = 30.0,
    clear_reindex: bool = False,
) -> Dict[str, Any]:
    base_url = (base_url or "").rstrip("/")
    report: Dict[str, Any] = {
        "task": "A5 smoke",
        "base_url": base_url or None,
        "build_id": build_id,
        "expected_chunks": expected,
        "checks": {},
        "passed": False,
    }
    if not base_url:
        report.update({
            "status": "BLOCKED",
            "reason": "RAG_REMOTE_URL is not set; set --base-url or the env var.",
        })
        return report

    client = httpx.Client(
        base_url=base_url,
        headers=_headers(api_key),
        timeout=timeout,
        follow_redirects=True,
    )
    try:
        health = client.get("/health")
        health.raise_for_status()
        report["checks"]["health"] = check_health(health.json(), expected)

        status = client.get("/chunks/status", params={"build_id": build_id})
        status.raise_for_status()
        report["checks"]["chunks_status"] = check_chunks_status(
            status.json(), expected, build_id
        )

        search_reports = []
        all_sources: List[Dict[str, Any]] = []
        for case in SEARCHES:
            response = client.post(
                "/search",
                json={
                    "question": case["question"],
                    "top_k": 12,
                    "agent_mode": "rag",
                },
            )
            response.raise_for_status()
            sources = response.json().get("sources") or []
            all_sources.extend(sources)
            result = check_search(find_source(sources, case["doc_id"]), case["fields"])
            result.update({"doc_id": case["doc_id"], "source_count": len(sources)})
            search_reports.append(result)
        report["checks"]["searches"] = search_reports
        report["checks"]["forbidden"] = check_forbidden(all_sources)
        passed = (
            report["checks"]["health"]["ok"]
            and report["checks"]["chunks_status"]["ok"]
            and all(item["ok"] for item in search_reports)
            and report["checks"]["forbidden"]["ok"]
        )
        report["passed"] = passed
        report["status"] = "PASS" if passed else "FAIL"
        if passed and clear_reindex:
            INDEX_STATE.write_text(
                json.dumps({"pending_reindex": False}), encoding="utf-8"
            )
            report["reindex_pending_cleared"] = True
        else:
            report["reindex_pending_cleared"] = False
        return report
    except (httpx.HTTPError, ValueError) as exc:
        report.update({
            "status": "FAIL",
            "error": str(exc),
            "passed": False,
        })
        return report
    finally:
        client.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="A5 engine smoke harness")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("RAG_REMOTE_URL", ""),
        help="engine URL; defaults to RAG_REMOTE_URL",
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("RAG_REMOTE_API_KEY", ""),
        help="bearer key; defaults to RAG_REMOTE_API_KEY",
    )
    parser.add_argument("--build-id", default=DEFAULT_BUILD_ID)
    parser.add_argument("--expected", type=int, default=DEFAULT_EXPECTED)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument(
        "--clear-reindex",
        action="store_true",
        help="clear backend index_state only after every check passes",
    )
    parser.add_argument("--yes", action="store_true", help="required with --clear-reindex")
    args = parser.parse_args(argv)

    if args.clear_reindex and not args.yes:
        print("--clear-reindex requires --yes", file=sys.stderr)
        return 2

    report = run(
        args.base_url,
        args.api_key,
        build_id=args.build_id,
        expected=args.expected,
        timeout=args.timeout,
        clear_reindex=args.clear_reindex,
    )
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    if report.get("status") == "BLOCKED":
        return 2
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
