"""Phase-0 smoke check (mock / infrastructure-only)."""

from __future__ import annotations

import json
import sys

import httpx

BASE = "http://127.0.0.1:8000"
ok = True


def check(name: str, cond: bool, detail: str = "") -> None:
    global ok
    ok = ok and bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (" — " + detail if detail else ""))


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=30.0) as c:
        r = c.get("/")
        check("GET / == 200", r.status_code == 200, str(r.status_code))

        payload = {"question": "شرایط فارغ‌التحصیلی دوره کارشناسی چیست؟", "agent_mode": "rag"}
        r = c.post(
            "/api/chat/query",
            json=payload,
            headers={"X-Demo-User": "student"},
        )
        check("POST /api/chat/query == 200", r.status_code == 200, str(r.status_code))
        try:
            body = r.json()
        except json.JSONDecodeError:
            print(r.text[:400])
            return 1

        check("mock is true", body.get("mock") is True, repr(body.get("mock")))
        answer = body.get("answer") or ""
        check("answer contains ۱۳۰ واحد", "۱۳۰ واحد" in answer, answer[:80].replace("\n", " "))
        check(
            "session_id/message_id are ints",
            isinstance(body.get("session_id"), int) and isinstance(body.get("message_id"), int),
            f"{body.get('session_id')}/{body.get('message_id')}",
        )
        sources = body.get("sources")
        check(
            "sources is a 2-item array",
            isinstance(sources, list) and len(sources) == 2,
            f"len={len(sources) if isinstance(sources, list) else 'n/a'}",
        )
        if isinstance(sources, list) and sources:
            s0 = sources[0]
            check(
                "source shape",
                isinstance(s0.get("doc_name"), str)
                and isinstance(s0.get("excerpt"), str)
                and isinstance(s0.get("node_path"), str),
                s0.get("doc_name", ""),
            )

        r = c.get("/api/chat/mode", headers={"X-Demo-User": "student"})
        check("GET /api/chat/mode == 200", r.status_code == 200, str(r.status_code))
        print("mode:", r.text.strip()[:120])

        r = c.post(
            "/api/chat/query",
            json=payload,
            headers={"X-Demo-User": "student"},
        )
        print("sample answer (first 200 chars):")
        print((r.json().get("answer") or "")[:200])

    print("\nRESULT:", "ALL PASS" if ok else "FAILURES PRESENT")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
