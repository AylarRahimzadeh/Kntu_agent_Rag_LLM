# -*- coding: utf-8 -*-
"""Build a parallel table-aware chunk set without touching the frozen corpus.

Output: dataset-audit/knowledge_table/chunks_table.jsonl
- all original 1861 records are preserved as-is;
- for every Markdown table row in the 183 source docs, a compact row chunk is
  appended with column:value serialization (good for embedding/BM25 and the LLM);
- chunk ids are deterministic and unique.

This is the offline half of option B. It does NOT overwrite chunks.jsonl and
does NOT touch the live index.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "Agentic-RAG-Edu-main"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

from modules.chunking.table_layout import (  # noqa: E402
    header_cells,
    is_separator_row,
    iter_table_blocks,
    parse_cells,
)

DATASET = ROOT / "dataset-audit"
MANIFEST = DATASET / "manifest.csv"
CHUNKS = DATASET / "knowledge" / "chunks.jsonl"
MD_ROOT = ROOT / "final_database_md"
OUT_DIR = DATASET / "knowledge_table"
OUT = OUT_DIR / "chunks_table.jsonl"


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def degree_list(value: str):
    return [p.strip() for p in str(value or "").split("|") if p.strip()] or ["all"]


def main() -> int:
    manifest = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    base_chunks = load_jsonl(CHUNKS)
    existing_ids = {c["chunk_id"] for c in base_chunks}
    by_doc = {r["doc_id"]: r for r in manifest}
    new_chunks = []
    docs_with_tables = 0

    for row in manifest:
        md_rel = row.get("md_path") or ""
        md_path = MD_ROOT / md_rel
        if not md_rel or not md_path.is_file():
            continue
        lines = md_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        blocks = list(iter_table_blocks(lines))
        if not blocks:
            continue
        docs_with_tables += 1
        doc_id = row["doc_id"]
        title = row.get("title") or doc_id
        for ti, (start, end) in enumerate(blocks, start=1):
            block = lines[start:end]
            if not block:
                continue
            header = header_cells(block)
            data_start = 2 if len(block) > 1 and is_separator_row(block[1]) else 1
            for ri, raw in enumerate(block[data_start:], start=1):
                if is_separator_row(raw):
                    continue
                cells = parse_cells(raw)
                pairs = []
                for idx, value in enumerate(cells):
                    value = value.strip()
                    if not value:
                        continue
                    key = header[idx] if idx < len(header) and header[idx] else f"ستون {idx + 1}"
                    pairs.append(f"{key}: {value}")
                if not pairs:
                    continue
                cid = f"{doc_id}:tbl{ti}:r{ri}"
                if cid in existing_ids:
                    continue
                existing_ids.add(cid)
                text = "\n".join(pairs)
                new_chunks.append({
                    "chunk_id": cid,
                    "node_id": cid,
                    "parent_id": doc_id,
                    "article_no": None,
                    "note_no": None,
                    "clause_no": None,
                    "part": ti,
                    "text": text,
                    "page": None,
                    "cross_refs": [],
                    "token_estimate": max(1, len(text) // 2),
                    "quality": "",
                    "chunk_kind": "table_row",
                    "doc_id": doc_id,
                    "title": title,
                    "source_path": row.get("source_path") or "",
                    "degree": degree_list(row.get("degree")),
                    "degree_all": "all" in degree_list(row.get("degree")),
                    "doc_type": row.get("doc_type") or "",
                    "audience": [a for a in (row.get("audience") or "").split("|") if a],
                    "track": row.get("track") or None,
                    "status": row.get("status") or "current",
                    "year": row.get("year") or "",
                    "topic": row.get("topic") or "",
                    "approving_body": row.get("approving_body") or "",
                    "approval_date": row.get("approval_date") or "",
                    "effective_date": row.get("effective_date") or "",
                    "effective_note": row.get("effective_note") or "",
                    "valid_until": row.get("valid_until") or "",
                    "validity_note": row.get("validity_note") or "",
                    "keywords": [k.strip() for k in re.split(r"[|,،]", row.get("keywords") or "") if k.strip()],
                    "content_mode": "table",
                    "calendar": "jalali",
                    "hierarchy_path": f"{title} > جدول {ti}",
                })

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    all_rows = base_chunks + new_chunks
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in all_rows) + "\n", encoding="utf-8")
    stats = {
        "base_chunks": len(base_chunks),
        "docs_with_tables": docs_with_tables,
        "table_row_chunks": len(new_chunks),
        "total_chunks": len(all_rows),
        "output": str(OUT),
    }
    (OUT_DIR / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
