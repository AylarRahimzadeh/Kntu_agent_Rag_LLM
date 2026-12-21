# -*- coding: utf-8 -*-
"""Check that every form is retrievable from the live RAG engine.

Run from the repository root with the engine reachable (RAG_REMOTE_URL from
backend/.env or the environment)::

    python dataset-audit/verify_forms_retrieval.py

The check queries ``POST /search`` with each form's title and confirms the
expected ``doc_id`` is among the top results.  It is read-only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import httpx

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "dataset-audit" / "knowledge" / "forms_registry.json"
ENV_PATH = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend" / ".env"


def _load_remote_config() -> tuple[str, str]:
    values: Dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    url = os.environ.get("RAG_REMOTE_URL") or values.get("RAG_REMOTE_URL", "")
    key = os.environ.get("RAG_REMOTE_API_KEY") or values.get("RAG_REMOTE_API_KEY", "")
    if not url:
        raise SystemExit("RAG_REMOTE_URL is not configured")
    return url.rstrip("/"), key


def run(top_k: int = 5) -> Dict[str, Any]:
    url, api_key = _load_remote_config()
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "ngrok-skip-browser-warning": "true",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    forms: List[Dict[str, Any]] = registry["forms"]

    results = []
    passed = 0
    with httpx.Client(timeout=120) as client:
        for form in forms:
            response = client.post(
                f"{url}/search",
                headers=headers,
                json={
                    "question": form["title"],
                    "agent_mode": "rag",
                    "top_k": top_k,
                    "filters": {"status": "current"},
                },
            )
            response.raise_for_status()
            data = response.json()
            returned = [s.get("doc_id") for s in (data.get("sources") or [])]
            ok = form["doc_id"] in returned
            passed += int(ok)
            results.append(
                {
                    "doc_id": form["doc_id"],
                    "title": form["title"],
                    "ok": ok,
                    "top_doc_ids": returned,
                }
            )
    return {
        "form_count": len(forms),
        "passed": passed,
        "failed": len(forms) - passed,
        "all_passed": passed == len(forms),
        "results": results,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    report = run(top_k=args.top_k)
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(
        "forms retrieval: {passed}/{form_count} passed (top_k={top_k})".format(
            passed=report["passed"],
            form_count=report["form_count"],
            top_k=args.top_k,
        )
    )
    if not report["all_passed"]:
        for row in report["results"]:
            if not row["ok"]:
                print("FAILED:", row["doc_id"], row["title"], row["top_doc_ids"])
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
