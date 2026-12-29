# -*- coding: utf-8 -*-
"""Targeted live checks after 4040-corpus reindex + legacy-v6 + query expansion.

Run with: python -X utf8 testing/reports/p1_server_eval_final_20261229/live_targeted_final.py
Writes live_targeted_final.json next to this script.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000"
HEAD = {"X-Demo-User": "student"}
HERE = Path(__file__).resolve().parent
DB = Path(r"D:\Thesis\kntu-rag-release\KNTU-Agentic-RAG-Chatbot-main\backend\kntu_rag.db")


def db_turn(turn_id):
    if not turn_id:
        return None
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute(
            "select status, policy_decision, policy_confidence, policy_version, retrieval_meta, error_code from chat_turns where id=?",
            (turn_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "status": row[0],
            "policy_decision": row[1],
            "policy_confidence": row[2],
            "policy_version": row[3],
            "retrieval_meta": json.loads(row[4]) if row[4] else None,
            "error_code": row[5],
        }
    finally:
        con.close()


def db_message(message_id):
    if not message_id:
        return None
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute(
            "select prompt_id, prompt_version, mock, length(content), created_at from chat_messages where id=?",
            (message_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "prompt_id": row[0],
            "prompt_version": row[1],
            "mock": bool(row[2]),
            "content_len": row[3],
            "created_at": row[4],
        }
    finally:
        con.close()


def ask(question, session_id=None, label=""):
    body = {"question": question, "agent_mode": "rag"}
    if session_id:
        body["session_id"] = session_id
    t0 = time.time()
    try:
        r = httpx.post(BASE + "/api/chat/query", json=body, headers=HEAD, timeout=300)
    except Exception as exc:  # noqa: BLE001
        return {"label": label, "q": question, "error": f"{type(exc).__name__}: {exc}",
                "elapsed": round(time.time() - t0, 1)}
    elapsed = round(time.time() - t0, 1)
    if r.status_code != 200:
        return {"label": label, "q": question, "http": r.status_code,
                "body": r.text[:800], "elapsed": elapsed}
    d = r.json()
    return {
        "label": label,
        "q": question,
        "elapsed": elapsed,
        "session_id": d.get("session_id"),
        "message_id": d.get("message_id"),
        "turn_id": d.get("turn_id"),
        "mock": d.get("mock"),
        "prompt_id": d.get("prompt_id"),
        "prompt_version": d.get("prompt_version"),
        "policy_version": d.get("policy_version"),
        "policy_decision": d.get("policy_decision"),
        "truncated": d.get("truncated"),
        "answer": d.get("answer"),
        "citation_verification": d.get("citation_verification"),
        "sources": [
            {
                "doc_id": s.get("doc_id"),
                "chunk_id": s.get("chunk_id"),
                "chunk_kind": s.get("chunk_kind"),
                "retriever": s.get("retriever"),
                "score": s.get("score"),
                "node_path": (s.get("node_path") or "")[:180],
                "excerpt": (s.get("excerpt") or "")[:600],
            }
            for s in (d.get("sources") or [])
        ],
        "turn": db_turn(d.get("turn_id")),
        "db_message": db_message(d.get("message_id")),
    }


def log(res):
    print(f"\n=== [{res.get('label')}] {res.get('q')} | elapsed={res.get('elapsed')}s "
          f"http={res.get('http', 200)} | prompt={res.get('prompt_version')} | "
          f"policy={res.get('policy_version')} | mock={res.get('mock')}", flush=True)
    if res.get("error") or res.get("http"):
        print("ERROR:", res.get("error") or res.get("body"), flush=True)
        return
    print("ANSWER:", (res.get("answer") or "")[:1200].replace("\n", " "), flush=True)
    print("SOURCES:", len(res.get("sources") or []),
          [(s.get("doc_id"), s.get("chunk_id")) for s in (res.get("sources") or [])][:6], flush=True)
    tm = res.get("turn") or {}
    rm = tm.get("retrieval_meta") or {}
    print("TURN:", {k: tm.get(k) for k in ("status", "policy_decision", "policy_version", "error_code")},
          "| retrieval_keys:", list(rm.keys()), flush=True)
    interesting = {k: rm.get(k) for k in (
        "degree", "query_expanded", "original_query", "expanded_query",
        "curriculum_expand", "node_aware", "node_aware_pool_k") if k in rm}
    print("RETRIEVAL:", json.dumps(interesting, ensure_ascii=False)[:1200], flush=True)


def main():
    results = []

    # --- New targeted checks (task 2) ---
    new_queries = [
        ("kahad_min_gpa", "معدل ورود به دورهٔ کهاد چقدره؟"),
        ("brilliant_students", "چگونه می‌توانم واجد شرایط استعداد درخشان شوم؟"),
        ("shahed_isaar", "راجب تسهیلات دانشجویان شاهد و ایثارگر سوال داشتم"),
        ("normal_course_fee", "هزینهٔ هر واحد درسی معمولی (غیر از کهاد) در کارشناسی چقدره؟"),
        ("summer_all_courses", "دانشگاه کلاس‌های تابستانی رو برای همه دروس برگزار میکنه؟"),
    ]
    for label, q in new_queries:
        res = ask(q, label=label)
        results.append(res)
        log(res)

    # --- Regression checks ---
    regressions = [
        ("Q33_form_version", "کدام نسخه فرم درخواست برگزاری سمینار دکتری جدیدتر است و چه تفاوتی با نسخه قبلی دارد؟"),
        ("Q37_electronics_digital", "دروس تخصصی گرایش الکترونیک دیجیتال چیست"),
        ("Q39_electronics_bachelor", "دروس تخصصی الزامی گرایش الکترونیک کارشناسی چیست"),
    ]
    for label, q in regressions:
        res = ask(q, label=label)
        results.append(res)
        log(res)

    # --- Clarify loop (same session) ---
    first = ask("جدول دروس کارشناسی چیست", label="clarify_turn1", session_id=None)
    results.append(first)
    log(first)
    sid = first.get("session_id")
    second = ask("گرایش کنترل", label="clarify_turn2", session_id=sid)
    results.append(second)
    log(second)

    out = HERE / "live_targeted_final.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved {len(results)} turns to {out}", flush=True)


if __name__ == "__main__":
    main()
