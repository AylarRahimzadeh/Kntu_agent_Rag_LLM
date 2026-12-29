# -*- coding: utf-8 -*-
"""B2/B3: real end-to-end evaluation on the B1 test set (retrieval + LM Studio).

Runs B1 questions through the laptop backend (`POST /api/chat/query`, real
mode), records per-item evidence/answer/latency, optionally asks the local LLM
judge for faithfulness/completeness, and writes:

* ``items.jsonl``   — resumable raw results (one JSON object per question)
* ``summary.json``  — decision accuracy, retrieval hit/recall, citation
                      compliance, judge means, latency p50/p95, confusion matrix

No numbers are invented: a down backend/engine/judge is reported as BLOCKED for
that stage.  The LLM judge is only used when ``--judge`` is passed.

Usage:
    python testing/b1_real_eval.py --sample 24 --judge --out-dir testing/reports/b2_pilot
    python testing/b1_real_eval.py --all --judge --out-dir testing/reports/b2_full
    python testing/b1_real_eval.py --resume <out-dir>
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
B1_DIR = ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
GOLD = B1_DIR / "gold_qa_b1_v2_candidate.jsonl"
DOC_MAP = B1_DIR / "production_doc_map.json"

from testing.eval_manifest import collect_manifest, write_manifest  # noqa: E402

CITATION_RE = re.compile(r"\[([0-9\u06F0-\u06F9\u0660-\u0669]+)\]")
_PERSIAN_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"
)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

def load_gold(path: Path = GOLD) -> List[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_eval_doc_map(path: Path = DOC_MAP) -> Dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        item["eval_doc"]: item["production_doc_id"]
        for item in data.get("mappings", [])
    }


def relevant_docs(record: dict, doc_map: Dict[str, str]) -> List[str]:
    rel = record.get("relevant")
    if isinstance(rel, str):
        try:
            rel = json.loads(rel.replace("'", '"'))
        except Exception:
            rel = []
    docs: List[str] = []
    for item in rel or []:
        if isinstance(item, dict) and item.get("doc"):
            eval_doc = item["doc"]
            docs.append(doc_map.get(eval_doc, eval_doc))
        elif isinstance(item, str):
            docs.append(doc_map.get(item, item))
    return docs


def relevant_nodes(record: dict) -> List[str]:
    rel = record.get("relevant")
    if isinstance(rel, str):
        try:
            rel = json.loads(rel.replace("'", '"'))
        except Exception:
            rel = []
    nodes: List[str] = []
    for item in rel or []:
        if isinstance(item, dict) and item.get("node"):
            nodes.append(str(item["node"]))
    return nodes


def expected_decision(record: dict) -> str:
    return "decline" if record.get("category") == "negative" else "answer"


def stratified_sample(records: Sequence[dict], count: int, seed: int) -> List[dict]:
    """Round-robin by category so every class appears in a small pilot."""
    if count >= len(records):
        return list(records)
    groups: Dict[str, List[dict]] = {}
    for record in records:
        groups.setdefault(record.get("category") or "unknown", []).append(record)
    for group in groups.values():
        group.sort(key=lambda item: item["id"])
        # deterministic rotation
        offset = seed % len(group)
        group[:] = group[offset:] + group[:offset]
    picked: List[dict] = []
    index = 0
    keys = sorted(groups)
    while len(picked) < count:
        key = keys[index % len(keys)]
        if groups[key]:
            picked.append(groups[key].pop(0))
        index += 1
        if index > count * 20:
            break
    return picked


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def _backend_headers() -> Dict[str, str]:
    return {"X-Demo-User": os.environ.get("B1_EVAL_USER", "student")}


def _llm_config() -> Tuple[str, str, str]:
    base = os.environ.get("LMSTUDIO_BASE_URL", "").rstrip("/")
    model = os.environ.get("LMSTUDIO_MODEL", "")
    key = os.environ.get("LMSTUDIO_API_KEY", "")
    return base, model, key


async def ask_backend(
    client: httpx.AsyncClient, question: str
) -> Tuple[Optional[dict], float, Optional[str]]:
    started = time.perf_counter()
    try:
        response = await client.post(
            "/api/chat/query",
            headers=_backend_headers(),
            json={"question": question, "agent_mode": "rag"},
        )
        elapsed = time.perf_counter() - started
        if response.status_code != 200:
            return None, elapsed, f"HTTP {response.status_code}: {response.text[:200]}"
        return response.json(), elapsed, None
    except Exception as exc:  # noqa: BLE001
        return None, time.perf_counter() - started, f"{type(exc).__name__}: {str(exc)[:200]}"


def citation_metrics(answer: str, sources: List[dict]) -> Dict[str, Any]:
    ascii_answer = (answer or "").translate(_PERSIAN_DIGITS)
    numbers = [int(value) for value in CITATION_RE.findall(ascii_answer)]
    valid = [n for n in numbers if 1 <= n <= len(sources)]
    compliance = bool(numbers) and len(valid) == len(numbers)
    return {
        "citations": len(numbers),
        "invalid_citations": len(numbers) - len(valid),
        "citation_compliance": compliance,
    }


def retrieval_metrics(
    record: dict, sources: List[dict], doc_map: Dict[str, str]
) -> Dict[str, Any]:
    gold_docs = set(relevant_docs(record, doc_map))
    gold_nodes = relevant_nodes(record)
    source_docs = {str(source.get("doc_id") or "") for source in sources}
    source_paths = [str(source.get("node_path") or "") for source in sources]

    def _normalise(text: str) -> str:
        # Persian/Arabic digits and spacing differ between gold nodes and the
        # engine's breadcrumbs; compare on a digit-normalised, whitespace-free
        # form so node recall measures content, not formatting.
        ascii_text = text.translate(_PERSIAN_DIGITS)
        return re.sub(r"[\s\u200c\u200f]+", "", ascii_text)

    doc_hit = bool(gold_docs & source_docs)
    node_hit = False
    for node in gold_nodes:
        needle = _normalise(node)[:60]
        if needle and any(needle in _normalise(path) for path in source_paths):
            node_hit = True
            break
    return {
        "gold_docs": sorted(gold_docs),
        "doc_hit": doc_hit,
        "node_hit": node_hit if gold_nodes else None,
    }


# ---------------------------------------------------------------------------
# Judge (local LM Studio, optional)
# ---------------------------------------------------------------------------

JUDGE_PROMPT = """تو یک ارزیاب بی‌طرف هستی. به سؤال، پاسخ مرجع، پاسخ سیستم و شواهد نگاه کن.
فقط یک JSON بده:
{{"faithfulness": 0-3, "completeness": 0-3, "support": 0-3, "reason": "کوتاه"}}

قواعد:
- faithfulness: هر ادعای پاسخ سیستم در شواهد پشتیبانی می‌شود؟ 3=کامل، 0=هیچ.
- completeness: پاسخ همهٔ بخش‌های پاسخ مرجع را پوشش می‌دهد؟ 3=کامل، 0=هیچ.
- support: آیا پاسخ سیستم به شواهد بازیابی‌شده ارجاع/تکیه دارد؟ 3=کامل، 0=هیچ.

سؤال:
{question}

پاسخ مرجع:
{reference}

پاسخ سیستم:
{answer}

شواهد (فقط متن، بدون شماره):
{evidence}
"""


def _parse_json(text: str) -> Optional[dict]:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except ValueError:
        return None


async def judge_item(
    client: httpx.AsyncClient,
    base: str,
    model: str,
    key: str,
    record: dict,
    answer: str,
    sources: List[dict],
) -> Dict[str, Any]:
    evidence = "\n\n".join(
        f"({index + 1}) {str(source.get('excerpt') or '')[:1200]}"
        for index, source in enumerate(sources[:6])
    )
    prompt = JUDGE_PROMPT.format(
        question=record["question"],
        reference=record.get("ground_truth_answer") or "",
        answer=answer[:3000],
        evidence=evidence[:6000],
    )
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 300,
        "messages": [{"role": "user", "content": prompt}],
    }
    started = time.perf_counter()
    try:
        response = await client.post(
            f"{base}/chat/completions", json=payload, headers=headers, timeout=180.0
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"]
        parsed = _parse_json(text) or {}
        parsed["judge_latency_s"] = round(time.perf_counter() - started, 3)
        return parsed
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}


# ---------------------------------------------------------------------------
# Drivers
# ---------------------------------------------------------------------------

def percentile(values: List[float], p: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 3)
    rank = (len(ordered) - 1) * (p / 100.0)
    low, high = math.floor(rank), math.ceil(rank)
    if low == high:
        return round(ordered[low], 3)
    weight = rank - low
    return round(ordered[low] * (1 - weight) + ordered[high] * weight, 3)


def summarise(items: List[dict]) -> Dict[str, Any]:
    total = len(items)
    ok = [item for item in items if item.get("ok")]
    latencies = [item["latency_s"] for item in ok]
    decisions = [item for item in ok if item.get("policy_decision")]
    correct = [
        item for item in decisions
        if item["policy_decision"] == item["expected_decision"]
    ]
    doc_hits = [item for item in ok if item.get("retrieval", {}).get("doc_hit")]
    node_known = [item for item in ok if item.get("retrieval", {}).get("node_hit") is not None]
    node_hits = [item for item in node_known if item["retrieval"]["node_hit"]]
    positives = [item for item in ok if item.get("expected_decision") == "answer"]
    positive_answered = [
        item for item in positives if item.get("policy_decision") == "answer"
    ]
    positive_node_hits = [
        item for item in positive_answered
        if item.get("retrieval", {}).get("node_hit") is True
    ]
    positive_doc_hits = [
        item for item in positives
        if item.get("retrieval", {}).get("doc_hit")
    ]
    binary_correct = [
        item for item in decisions
        if (item.get("expected_decision") == "answer")
        == (item.get("policy_decision") == "answer")
    ]
    citations = [item for item in ok if item.get("citations", {}).get("citations")]
    compliant = [item for item in citations if item["citations"]["citation_compliance"]]
    judged = [item for item in ok if isinstance(item.get("judge"), dict) and "error" not in item["judge"]]

    def mean(field: str) -> Optional[float]:
        values = [float(item["judge"].get(field)) for item in judged if item["judge"].get(field) is not None]
        return round(sum(values) / len(values), 3) if values else None

    confusion: Dict[str, Dict[str, int]] = {}
    for item in decisions:
        expected = item["expected_decision"]
        actual = item["policy_decision"]
        confusion.setdefault(expected, {}).setdefault(actual, 0)
        confusion[expected][actual] += 1

    by_category: Dict[str, Dict[str, Any]] = {}
    for item in ok:
        bucket = by_category.setdefault(item["category"], {"n": 0, "doc_hit": 0, "correct": 0})
        bucket["n"] += 1
        bucket["doc_hit"] += int(bool(item.get("retrieval", {}).get("doc_hit")))
        if item.get("policy_decision"):
            bucket["correct"] += int(item["policy_decision"] == item["expected_decision"])

    return {
        "total": total,
        "ok": len(ok),
        "errors": total - len(ok),
        "mock_turns": sum(1 for item in ok if item.get("mock")),
        "decision_accuracy": round(len(correct) / len(decisions), 4) if decisions else None,
        "decision_accuracy_answer_vs_non_answer": (
            round(len(binary_correct) / len(decisions), 4) if decisions else None
        ),
        "decision_n": len(decisions),
        # Legacy key names retained; note that the evaluation loop records
        # `sources` from the final response (cited/shown sources only), not the
        # full retrieval candidate set. Use the explicit aliases below.
        "retrieval_doc_hit": round(len(doc_hits) / len(ok), 4) if ok else None,
        "retrieval_node_hit": round(len(node_hits) / len(node_known), 4) if node_known else None,
        "cited_doc_hit_scope": "final cited/shown sources only; not retrieval candidate set",
        "cited_doc_hit": round(len(doc_hits) / len(ok), 4) if ok else None,
        "cited_doc_hit_n": len(doc_hits),
        "cited_node_hit": round(len(node_hits) / len(node_known), 4) if node_known else None,
        "cited_node_hit_n": len(node_hits),
        "cited_node_hit_known_n": len(node_known),
        "positive_doc_hit": (
            round(len(positive_doc_hits) / len(positives), 4) if positives else None
        ),
        "positive_node_hit_answered": (
            round(len(positive_node_hits) / len(positive_answered), 4)
            if positive_answered else None
        ),
        "positive_answered_n": len(positive_answered),
        "citation_compliance": round(len(compliant) / len(citations), 4) if citations else None,
        "citation_n": len(citations),
        "with_citations": len(citations),
        "judge_faithfulness": mean("faithfulness"),
        "judge_completeness": mean("completeness"),
        "judge_support": mean("support"),
        "judge_n": len(judged),
        "latency_p50_s": percentile(latencies, 50),
        "latency_p95_s": percentile(latencies, 95),
        "latency_p99_s": percentile(latencies, 99),
        "confusion_expected_vs_actual": confusion,
        "by_category": by_category,
    }


async def run(args: argparse.Namespace) -> int:
    records = load_gold(args.gold)
    doc_map = load_eval_doc_map()
    if args.ids:
        wanted = {value.strip() for value in args.ids.split(",") if value.strip()}
        records = [record for record in records if record["id"] in wanted]
    elif args.sample:
        records = stratified_sample(records, args.sample, args.seed)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    items_path = out_dir / "items.jsonl"
    done = set()
    kept_items: List[str] = []
    if items_path.exists():
        for line in items_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if item.get("ok"):
                done.add(item["id"])
                kept_items.append(line)
            # failed items are dropped so a resume retries them
        items_path.write_text(
            "\n".join(kept_items) + ("\n" if kept_items else ""), encoding="utf-8"
        )
    pending = [record for record in records if record["id"] not in done]

    base, model, key = _llm_config()
    if args.judge and not base:
        print("JUDGE BLOCKED: LMSTUDIO_BASE_URL is empty")
        return 2

    manifest = collect_manifest(
        args.gold,
        stage="b1_real_eval",
        engine_url=getattr(args, "engine_url", None),
        backend_url=args.backend,
        judge_model=(model if args.judge else None),
    )
    manifest_path = write_manifest(out_dir, manifest)
    print(f"manifest: {manifest_path}", flush=True)

    filtered: List[dict] = []
    async with httpx.AsyncClient(
        base_url=args.backend.rstrip("/"), timeout=300.0
    ) as backend_client, httpx.AsyncClient(timeout=200.0, verify=False) as judge_client:
        for index, record in enumerate(pending, start=1):
            payload, latency, error = await ask_backend(backend_client, record["question"])
            item: Dict[str, Any] = {
                "id": record["id"],
                "category": record["category"],
                "question": record["question"],
                "expected_decision": expected_decision(record),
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
                        "retrieval": retrieval_metrics(record, sources, doc_map),
                        "citations": citation_metrics(payload.get("answer") or "", sources),
                    }
                )
                if args.judge:
                    item["judge"] = await judge_item(
                        judge_client, base, model, key, record,
                        item["answer"], sources,
                    )
            filtered.append(item)
            print(
                f"[{index}/{len(pending)}] {record['id']} {record['category']} "
                f"lat={item['latency_s']}s ok={item['ok']} "
                f"decision={item.get('policy_decision')} "
                f"doc_hit={item.get('retrieval', {}).get('doc_hit')}",
                flush=True,
            )
            with items_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")

    items = [
        json.loads(line)
        for line in items_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    summary = summarise(items)
    summary.update(
        {
            "dataset": str(Path(args.gold).resolve()),
            "backend": args.backend,
            "judge_model": model if args.judge else None,
            "judge_enabled": bool(args.judge),
            "sample": args.sample,
            "manifest": str(manifest_path),
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
    )
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nreport: {out_dir}")
    return 0 if summary["ok"] else 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", default=os.environ.get("B1_EVAL_BACKEND", "http://127.0.0.1:8000"))
    parser.add_argument("--gold", type=Path, default=GOLD, help="B1 gold jsonl (default: candidate v2)")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--sample", type=int, default=0, help="stratified sample size")
    parser.add_argument("--ids", default="", help="comma separated question ids")
    parser.add_argument("--all", action="store_true", help="run every B1 question")
    parser.add_argument("--judge", action="store_true", help="ask LM Studio for faithfulness/completeness")
    parser.add_argument(
        "--engine-url",
        default=os.environ.get("RAG_REMOTE_URL", ""),
        help="Engine base URL for manifest /health and /settings capture",
    )
    parser.add_argument("--seed", type=int, default=20261212)
    args = parser.parse_args(argv)
    if not (args.all or args.sample or args.ids):
        parser.error("pass --all, --sample N or --ids a,b,c")
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
