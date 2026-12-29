# -*- coding: utf-8 -*-
"""Offline lexical A/B proxy for the Phase-1 corpus/index variants.

This is *not* a substitute for the production dense+reranker engine A/B.  It
runs a dependency-free BM25 over each corpus variant's ``vector_text`` so the
corpus/path changes can be verified before deploying to the synced server:

* ``A0``: frozen phase3-v2-table corpus, legacy vector_text (no path)
* ``A1``: new v3/v2 corpus, legacy vector_text (metadata paths only)
* ``A2``: new v3/v2 corpus, vector_text includes ``hierarchy_path``

Reported per variant: doc hit and node hit (strict legacy substring,
canonical segment-wise, and alias-aware) at 1/5/10, overall, table_20,
non_table_147 and by category.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.node_aware_metrics import (  # noqa: E402
    DEFAULT_DOC_MAP,
    DEFAULT_GOLD,
    load_doc_map,
    load_jsonl,
    normalise_match_text,
    source_hit_modes,
)

DEFAULT_OLD_TABLE = ROOT / "dataset-audit" / "knowledge_table" / "chunks_table.jsonl"
DEFAULT_NEW_TABLE = ROOT / "dataset-audit" / "knowledge_table_v2" / "chunks_table.jsonl"
_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_TOKEN_RE = re.compile(r"[0-9a-z\u0600-\u06ff]+")
_ARABIC_FOLD = str.maketrans(
    {
        "ي": "ی",
        "ك": "ک",
        "ة": "ه",
        "ۀ": "ه",
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ؤ": "و",
        "ئ": "ی",
        "ى": "ی",
        "۰": "0",
        "۱": "1",
        "۲": "2",
        "۳": "3",
        "۴": "4",
        "۵": "5",
        "۶": "6",
        "۷": "7",
        "۸": "8",
        "۹": "9",
        "٠": "0",
        "١": "1",
        "٢": "2",
        "٣": "3",
        "٤": "4",
        "٥": "5",
        "٦": "6",
        "٧": "7",
        "٨": "8",
        "٩": "9",
    }
)


def fa_digits(value: Any) -> str:
    return str(value).translate(_FA_DIGITS)


def int_or_zero(value: Any) -> int:
    if value in (None, "", "-"):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def as_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, str):
        return [part for part in value.split("|") if part]
    return [str(value)]


def effective_hierarchy_path(record: Dict[str, Any]) -> str:
    """Replicate Phase3Indexer's hierarchy fallback for legacy records."""
    path = str(record.get("hierarchy_path") or "").strip()
    if path:
        return path
    title = str(record.get("title") or "").strip()
    parts = [title] if title else []
    article_no = int_or_zero(record.get("article_no"))
    note_no = int_or_zero(record.get("note_no"))
    if article_no:
        parts.append(f"ماده {fa_digits(article_no)}")
    if note_no:
        parts.append(f"تبصره {fa_digits(note_no)}")
    return " > ".join(parts)


def vector_path(record: Dict[str, Any], style: str) -> str:
    path = str(record.get("hierarchy_path") or "").strip()
    if style != "concise" or not path:
        return path
    segments = [seg.strip() for seg in path.split(">") if seg.strip()]
    kept = []
    for segment in segments:
        # Long synthetic header lists add many repeated column tokens to
        # every row chunk; keep them for metadata/display, omit from the
        # compact vector path.
        if segment.startswith("جدول:") and len(segment) > 55:
            continue
        kept.append(segment)
    return " > ".join(kept)


def build_vector_text(
    record: Dict[str, Any],
    *,
    include_hierarchy: bool,
    path_style: str = "full",
) -> str:
    """Mirror serving/phase3_indexer.build_vector_text for offline A/B."""
    title = str(record.get("title") or "").strip()
    year_label = str(record.get("year") or "").strip()
    article_no = int_or_zero(record.get("article_no"))
    note_no = int_or_zero(record.get("note_no"))
    clause_no = int_or_zero(record.get("clause_no"))
    keywords = as_list(record.get("keywords"))
    parts: List[str] = []
    if title:
        parts.append(f"سند: {title}")
    if year_label and year_label != "-":
        parts.append(f"سال: {fa_digits(year_label)} ({year_label})")
    if article_no:
        parts.append(f"ماده {fa_digits(article_no)} ({article_no})")
    if note_no:
        parts.append(f"تبصره {fa_digits(note_no)} ({note_no})")
    if clause_no:
        parts.append(f"بند {fa_digits(clause_no)} ({clause_no})")
    if keywords:
        parts.append("کلیدواژه: " + "، ".join(keywords[:12]))
    if include_hierarchy:
        breadcrumb = vector_path(record, path_style)
        if breadcrumb:
            parts.append(f"مسیر: {breadcrumb}")
    parts.append(str(record.get("text") or ""))
    return "\n".join(parts)


def tokenize(text: str) -> List[str]:
    folded = str(text or "").translate(_ARABIC_FOLD).lower()
    return _TOKEN_RE.findall(folded)


class BM25Index:
    def __init__(self, texts: Sequence[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.doc_len: List[int] = []
        self.postings: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
        for doc_idx, text in enumerate(texts):
            tokens = tokenize(text)
            self.doc_len.append(len(tokens))
            counts: Dict[str, int] = defaultdict(int)
            for token in tokens:
                counts[token] += 1
            for term, tf in counts.items():
                self.postings[term].append((doc_idx, tf))
        self.n_docs = len(texts)
        self.avgdl = (sum(self.doc_len) / self.n_docs) if self.n_docs else 0.0
        self.idf = {
            term: math.log(
                1.0 + (self.n_docs - len(items) + 0.5) / (len(items) + 0.5)
            )
            for term, items in self.postings.items()
        }

    def search(self, query: str, top_k: int = 10) -> List[Tuple[int, float]]:
        tokens = tokenize(query)
        scores: Dict[int, float] = defaultdict(float)
        for term in tokens:
            postings = self.postings.get(term)
            if not postings:
                continue
            idf = self.idf[term]
            for doc_idx, tf in postings:
                dl = self.doc_len[doc_idx]
                denom = tf + self.k1 * (
                    1.0 - self.b + self.b * dl / self.avgdl
                )
                scores[doc_idx] += idf * tf * (self.k1 + 1.0) / denom
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        return ranked[:top_k]


def _rate(value: int, denominator: int) -> Optional[float]:
    return round(value / denominator, 4) if denominator else None


def evaluate_variant(
    records: Sequence[Dict[str, Any]],
    corpus: Sequence[Dict[str, Any]],
    doc_map: Dict[str, str],
    *,
    include_hierarchy: bool,
    path_style: str = "full",
    top_k: int = 10,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    texts = [
        build_vector_text(
            record, include_hierarchy=include_hierarchy, path_style=path_style
        )
        for record in corpus
    ]
    index = BM25Index(texts)
    metrics = {
        k: {
            "doc_hit": 0,
            "node_strict": 0,
            "node_canonical": 0,
            "node_alias": 0,
        }
        for k in (1, 5, 10)
    }
    groups = {
        "table_20": {k: dict(v) for k, v in metrics.items()},
        "non_table_147": {k: dict(v) for k, v in metrics.items()},
    }
    by_category: Dict[str, Any] = {}
    items: List[Dict[str, Any]] = []
    positives = [record for record in records if record.get("relevant")]
    for record in positives:
        hits = index.search(str(record.get("question") or ""), top_k=top_k)
        sources = [
            {
                "chunk_id": corpus[doc_idx].get("chunk_id"),
                "doc_id": corpus[doc_idx].get("doc_id"),
                "node_path": effective_hierarchy_path(corpus[doc_idx]),
                "score": round(score, 4),
            }
            for doc_idx, score in hits
        ]
        item = {
            "id": record.get("id"),
            "category": record.get("category"),
            "table_based": bool(record.get("table_based")),
            "top": sources,
        }
        items.append(item)
        category = str(record.get("category") or "unknown")
        cat_bucket = by_category.setdefault(
            category,
            {
                k: {
                    "doc_hit": 0,
                    "node_strict": 0,
                    "node_canonical": 0,
                    "node_alias": 0,
                }
                for k in (1, 5, 10)
            },
        )
        for k in (1, 5, 10):
            subset = sources[:k]
            modes = source_hit_modes(
                record,
                source_docs=[source["doc_id"] for source in subset],
                source_paths=[source["node_path"] for source in subset],
                doc_map=doc_map,
            )
            table_group = "table_20" if record.get("table_based") else "non_table_147"
            for bucket in (metrics[k], groups[table_group][k], cat_bucket[k]):
                bucket["doc_hit"] += int(bool(modes["doc_hit"]))
                bucket["node_strict"] += int(modes["node_hit_strict"] is True)
                bucket["node_canonical"] += int(modes["node_hit_canonical"] is True)
                bucket["node_alias"] += int(modes["node_hit_alias"] is True)
        # persisted item flags at top_k only
        modes10 = source_hit_modes(
            record,
            source_docs=[source["doc_id"] for source in sources[:10]],
            source_paths=[source["node_path"] for source in sources[:10]],
            doc_map=doc_map,
        )
        item.update(modes10)

    def finish(bucket_map: Dict[int, Dict[str, int]], n: int) -> Dict[str, Any]:
        out: Dict[str, Any] = {"n": n}
        for k, bucket in bucket_map.items():
            out[f"k{k}"] = {
                key: {
                    "count": value,
                    "rate": _rate(value, n),
                }
                for key, value in bucket.items()
            }
        return out

    summary = {
        "n_positive": len(positives),
        "corpus_chunks": len(corpus),
        "include_hierarchy_in_vector": include_hierarchy,
        "path_style": path_style,
        "overall": finish(metrics, len(positives)),
        "by_table_flag": {
            group: finish(buckets, sum(
                1 for record in positives
                if ("table_20" if record.get("table_based") else "non_table_147") == group
            ))
            for group, buckets in groups.items()
        },
        "by_category": {
            category: finish(buckets, sum(
                1 for record in positives if record.get("category") == category
            ))
            for category, buckets in sorted(by_category.items())
        },
    }
    return summary, items


def _fmt_row(label: str, variant: Dict[str, Any]) -> str:
    o = variant["overall"]

    def cell(bucket: Dict[str, Any], key: str) -> str:
        return f"{bucket[key]['count']} ({bucket[key]['rate']:.4f})"

    return (
        f"| {label} | {o['k1']['doc_hit']['rate']:.4f} / "
        f"{o['k5']['doc_hit']['rate']:.4f} / {o['k10']['doc_hit']['rate']:.4f} | "
        f"{cell(o['k10'], 'node_strict')} | "
        f"{cell(o['k10'], 'node_canonical')} | "
        f"{cell(o['k10'], 'node_alias')} | "
        f"{o['k10']['doc_hit']['count']} ({o['k10']['doc_hit']['rate']:.4f}) |"
    )


def render_markdown(results: Dict[str, Any], metadata: Dict[str, Any]) -> str:
    lines = [
        "# A/B آفلاین فاز ۱ (پروکسی BM25 واژگانی)",
        "",
        "> این ارزیابی جایگزین A/B موتور تولیدی (dense + reranker) نیست؛ برای کنترل سریع",
        "> پیش از همگام‌سازی سرور است و از همان `vector_text` و مسیرهای گره استفاده می‌کند.",
        "",
        f"- مجموعهٔ طلایی: `{metadata['gold']}`",
        f"- doc_map: `{metadata['doc_map']}`",
        "",
        "| واریانت | doc@1/5/10 | node strict@10 | node canonical@10 | node alias@10 | doc@10 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    labels = {
        "A0": "A0: پیکرهٔ قدیم + vector_text قدیم",
        "A1": "A1: پیکرهٔ جدید + vector_text بدون مسیر",
        "A2": "A2: پیکرهٔ جدید + hierarchy_path کامل در vector_text",
        "A2c": "A2c: پیکرهٔ جدید + مسیر فشرده (بدون سرستون‌های بلند جدول) در vector_text",
    }
    for name in ("A0", "A1", "A2", "A2c"):
        if name in results:
            lines.append(_fmt_row(labels[name], results[name]))
    lines += [
        "",
        "## تفکیک table_20 / non_table_147 در A2c (واریانت پیشنهادی)",
        "",
        "| گروه | doc@10 | node strict@10 | node canonical@10 | node alias@10 |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for group, data in results["A2c"]["by_table_flag"].items():
        b = data["k10"]
        lines.append(
            f"| {group} | {b['doc_hit']['count']}/{data['n']} ({b['doc_hit']['rate']}) | "
            f"{b['node_strict']['count']}/{data['n']} ({b['node_strict']['rate']}) | "
            f"{b['node_canonical']['count']}/{data['n']} ({b['node_canonical']['rate']}) | "
            f"{b['node_alias']['count']}/{data['n']} ({b['node_alias']['rate']}) |"
        )
    lines += [
        "",
        "## تفکیک table_20 / non_table_147 در A0 (خط پایه)",
        "",
        "| گروه | doc@10 | node strict@10 | node canonical@10 | node alias@10 |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for group, data in results["A0"]["by_table_flag"].items():
        b = data["k10"]
        lines.append(
            f"| {group} | {b['doc_hit']['count']}/{data['n']} ({b['doc_hit']['rate']}) | "
            f"{b['node_strict']['count']}/{data['n']} ({b['node_strict']['rate']}) | "
            f"{b['node_canonical']['count']}/{data['n']} ({b['node_canonical']['rate']}) | "
            f"{b['node_alias']['count']}/{data['n']} ({b['node_alias']['rate']}) |"
        )
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--doc-map", type=Path, default=DEFAULT_DOC_MAP)
    parser.add_argument("--old-table", type=Path, default=DEFAULT_OLD_TABLE)
    parser.add_argument("--new-table", type=Path, default=DEFAULT_NEW_TABLE)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    records = load_jsonl(args.gold)
    doc_map = load_doc_map(args.doc_map)
    old_table = load_jsonl(args.old_table)
    new_table = load_jsonl(args.new_table)
    results: Dict[str, Any] = {}
    variants = {
        "A0": (old_table, False, "full"),
        "A1": (new_table, False, "full"),
        "A2": (new_table, True, "full"),
        "A2c": (new_table, True, "concise"),
    }
    for name, (corpus, include_hierarchy, path_style) in variants.items():
        summary, items = evaluate_variant(
            records,
            corpus,
            doc_map,
            include_hierarchy=include_hierarchy,
            path_style=path_style,
        )
        results[name] = summary
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / f"items_{name}.jsonl").write_text(
            "\n".join(json.dumps(item, ensure_ascii=False) for item in items) + "\n",
            encoding="utf-8",
        )
    metadata = {
        "gold": str(args.gold),
        "doc_map": str(args.doc_map),
        "old_table": str(args.old_table),
        "new_table": str(args.new_table),
    }
    (args.out_dir / "offline_ab_summary.json").write_text(
        json.dumps({"metadata": metadata, "variants": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "offline_ab_report.md").write_text(
        render_markdown(results, metadata), encoding="utf-8"
    )
    print(json.dumps({"metadata": metadata, "variants": results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
