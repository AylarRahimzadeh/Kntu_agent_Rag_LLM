# -*- coding: utf-8 -*-
"""Small provenance manifest helper shared by B1/B2 evaluation scripts.

It records the effective engine settings/models, local backend settings,
relevant feature flags, dataset hash and code revision next to each run so a
report can never silently mix configurations again.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional
from urllib import error as urlerror
from urllib import request as urlrequest

ROOT = Path(__file__).resolve().parents[1]
BACKEND_SETTINGS = (
    ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend" / "rag_settings.json"
)

FEATURE_ENV_VARS = (
    "STRUCTURED_POLICY_MODE",
    "DETERMINISTIC_ROUTER_MODE",
    "DUAL_RETRIEVAL_ENGINE_RERANK",
    "EVIDENCE_SUFFICIENCY_MIN_CONFIDENCE",
    "CITATION_VERIFIER_MODE",
)


def sha256_file(path: Path) -> Optional[str]:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def git_commit() -> Optional[str]:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:  # noqa: BLE001 — provenance must never break a run
        return None


def _headers() -> Dict[str, str]:
    headers = {"ngrok-skip-browser-warning": "true"}
    key = os.environ.get("RAG_REMOTE_API_KEY") or os.environ.get("RAG_SERVICE_API_KEY") or ""
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _fetch_json(url: str, timeout: float = 5.0) -> Dict[str, Any]:
    try:
        req = urlrequest.Request(url, headers=_headers())
        with urlrequest.urlopen(req, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
        data = json.loads(payload)
        return data if isinstance(data, dict) else {"value": data}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {exc}"}


def load_backend_settings(path: Path = BACKEND_SETTINGS) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def collect_manifest(
    dataset: Path,
    *,
    stage: str,
    engine_url: Optional[str] = None,
    backend_url: Optional[str] = None,
    judge_model: Optional[str] = None,
) -> Dict[str, Any]:
    engine_base = (engine_url or os.environ.get("RAG_REMOTE_URL") or "").rstrip("/")
    manifest: Dict[str, Any] = {
        "stage": stage,
        "created_at": __import__("time").strftime("%Y-%m-%dT%H:%M:%S"),
        "dataset": str(dataset.resolve()),
        "dataset_sha256": sha256_file(dataset),
        "git_commit": git_commit(),
        "backend_url": backend_url,
        "judge_model": judge_model,
        "env": {name: os.environ.get(name) for name in FEATURE_ENV_VARS},
        "backend_rag_settings": load_backend_settings(),
        "engine_url": engine_base or None,
    }
    if engine_base:
        manifest["engine_health"] = _fetch_json(engine_base + "/health")
        manifest["engine_settings"] = _fetch_json(engine_base + "/settings")
    return manifest


def write_manifest(out_dir: Path, manifest: Dict[str, Any]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "manifest.json"
    path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path
