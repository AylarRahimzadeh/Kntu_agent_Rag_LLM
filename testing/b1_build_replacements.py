# -*- coding: utf-8 -*-
"""B1 option B: draft production-grounded replacements for the dropped questions.

The 25 questions that remain invalid after fixing the doc map come from three
docs absent from (or materially different in) the production corpus.  This
script drafts replacements from production chunks, preserving the category
counts, and marks every new item ``ai_drafted_pending_human``.

It never modifies the corpus or the existing gold set: it writes a separate
replacement file for human review.

Usage:
    python testing/b1_build_replacements.py            # draft all missing
    python testing/b1_build_replacements.py --only 5   # smoke run
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

ROOT = Path(__file__).resolve().parents[1]
B1 = ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
DROP = B1 / "b1_production_drop.jsonl"
GOLD = B1 / "gold_qa_b1_v2_candidate.jsonl"
CHUNKS = ROOT / "dataset-audit" / "knowledge" / "chunks.jsonl"
OUT = B1 / "gold_qa_b1_v3_replacements.jsonl"

DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
PROMPT = """یک سؤال و پاسخ کوتاه فارسی فقط از متن زیر بساز.
قواعد:
- سؤال باید با متن پاسخ داده شود و به عدد/حکم مشخصی اشاره کند.
- پاسخ حداکثر ۲ جمله و دقیقاً برگرفته از متن باشد.
- هیچ دانش بیرونی اضافه نکن.
- اگر متن برای سؤال مناسب نیست، خروجی {{"skip": true}} بده.
خروجی فقط JSON:
{{"question": "...", "answer": "...", "evidence_quote": "بخشی از متن که پاسخ از آن آمده"}}

متن:
{text}
"""


def _norm(text: str) -> str:
    return re.sub(r"[\s\u200c\u200f]+", " ", str(text).translate(DIGITS)).strip()


def load_jsonl(path: Path) -> List[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def pick_chunks(chunks: List[dict], seed: int) -> List[dict]:
    usable = [
        c
        for c in chunks
        if 120 <= int(c.get("token_estimate") or 0) <= 700
        and str(c.get("text") or "").strip()
        and c.get("chunk_kind") in ("article", "body", "note", "course", "step")
    ]
    random.Random(seed).shuffle(usable)
    return usable


async def draft(client: httpx.AsyncClient, model: str, key: str, text: str) -> Optional[dict]:
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 400,
        "messages": [{"role": "user", "content": PROMPT.format(text=text[:4000])}],
    }
    try:
        response = await client.post("/chat/completions", json=payload, headers=headers)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001
        print("  LM error:", type(exc).__name__, str(exc)[:120])
        return None
    start, end = content.find("{"), content.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(content[start:end + 1])
    except ValueError:
        return None
    if data.get("skip"):
        return None
    if not all(str(data.get(k) or "").strip() for k in ("question", "answer", "evidence_quote")):
        return None
    return data


def valid(data: dict, chunk_text: str, category: str) -> bool:
    quote = _norm(data["evidence_quote"])
    text = _norm(chunk_text)
    if len(quote) < 15 or quote[:50] not in text:
        return False
    answer = _norm(data["answer"])
    numbers = re.findall(r"\d+", answer)
    if category == "numeric" and not numbers:
        return False
    if numbers and not all(number in text for number in numbers):
        return False
    if len(answer.split()) < 3:
        return False
    return True


async def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", type=int, default=0)
    args = parser.parse_args(argv)

    dropped = load_jsonl(DROP)
    gold = {row["id"]: row for row in load_jsonl(GOLD)}
    chunks = load_jsonl(CHUNKS)

    base = (Path.home() / ".cache").as_posix()  # unused; env drives the endpoint
    import os

    base_url = os.environ.get("LMSTUDIO_BASE_URL", "").rstrip("/")
    model = os.environ.get("LMSTUDIO_MODEL", "")
    key = os.environ.get("LMSTUDIO_API_KEY", "")
    if not base_url or not model:
        print("BLOCKED: LMSTUDIO_BASE_URL / LMSTUDIO_MODEL are not set")
        return 2

    pool = pick_chunks(chunks, seed=20261213)
    used_docs: Counter = Counter()
    drafts: List[dict] = []
    targets = dropped if not args.only else dropped[: args.only]

    async with httpx.AsyncClient(base_url=base_url, timeout=120.0) as client:
        for index, row in enumerate(targets, start=1):
            original = gold.get(row["id"], {})
            category = row.get("category") or original.get("category") or "factual"
            chunk = next(
                (c for c in pool if used_docs[c["doc_id"]] < 6),
                None,
            )
            if chunk is None:
                break
            print(f"[{index}/{len(targets)}] {row['id']} {category} <- {chunk['doc_id']}", flush=True)
            data = await draft(client, model, key, str(chunk["text"]))
            if data is None or not valid(data, str(chunk["text"]), category):
                print("   rejected", flush=True)
                # try the next chunk once
                pool = pool[1:]
                continue
            used_docs[chunk["doc_id"]] += 1
            draft = {
                "id": f"b1v3-rep-{len(drafts) + 1:03d}",
                "question": data["question"].strip(),
                "ground_truth_answer": data["answer"].strip(),
                "evidence_quote": data["evidence_quote"].strip(),
                "category": category,
                "relevant": [
                    {
                        "doc": chunk["doc_id"],
                        "node": (chunk.get("title") or "")
                        + (
                            f" > ماده {chunk.get('article_no')}"
                            if chunk.get("article_no")
                            else ""
                        ),
                    }
                ],
                "degree": chunk.get("degree") or ["all"],
                "time_sensitive": bool(original.get("time_sensitive")),
                "multi_part": bool(original.get("multi_part")),
                "table_based": False,
                "source": "ai_drafted_pending_human",
                "annotation_status": "ai_drafted_pending_human",
                "replaces": row["id"],
                "chunk_id": chunk["chunk_id"],
            }
            drafts.append(draft)

    OUT.write_text(
        "\n".join(json.dumps(d, ensure_ascii=False) for d in drafts) + ("\n" if drafts else ""),
        encoding="utf-8",
    )
    print(f"wrote {len(drafts)} drafts -> {OUT}")
    print("by category:", dict(Counter(d["category"] for d in drafts)))
    return 0 if drafts else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
