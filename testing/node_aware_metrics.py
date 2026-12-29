# -*- coding: utf-8 -*-
"""Reusable node-aware evaluation metrics (Phase 0 baseline + future A/B).

The existing evaluation scripts report a single ``node_hit`` boolean (usually
over the full returned top-k) and a coarse taxonomy.  This module centralises
the node-aware calculations so that every corpus/index change can be compared
against the same frozen baseline:

* retrieval-only: ``doc_hit`` / ``node_hit`` at 1, 5 and the stored top-k
  (the saved retrieval items keep only the first five paths; the full top-k
  hit is read from the item's stored ``doc_hit`` / ``node_hit`` field);
* end-to-end: cited-source doc/node hit, answer/decline decision accuracy, and
  the four-way node-error taxonomy used by ``analyze_node_errors.py``;
* breakdown by ``table_based`` flag and category.

The matching rules intentionally mirror ``testing/b1_real_eval.py``:
Persian/Arabic digits are folded to ASCII and whitespace/ZWNJ/direction marks
are removed before substring comparison.  Gold nodes are matched as a prefix
of up to 60 normalised characters, exactly as in the original harness.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GOLD = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)
DEFAULT_DOC_MAP = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "production_doc_map.json"
)
DEFAULT_RETRIEVAL_RUN = (
    ROOT / "testing" / "reports" / "b1_retrieval_table_engine_20261221"
)
DEFAULT_E2E_RUN = ROOT / "testing" / "reports" / "b2_b3_20261221_valid"

_PERSIAN_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def sha256_file(path: Path) -> Optional[str]:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def load_doc_map(path: Path = DEFAULT_DOC_MAP) -> Dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        item["eval_doc"]: item["production_doc_id"]
        for item in data.get("mappings", [])
    }


def _as_relevant(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    rel = record.get("relevant")
    if isinstance(rel, str):
        try:
            rel = json.loads(rel.replace("'", '"'))
        except Exception:  # noqa: BLE001
            rel = []
    return [item for item in (rel or []) if isinstance(item, dict)]


def relevant_docs(record: Dict[str, Any], doc_map: Dict[str, str]) -> List[str]:
    docs: List[str] = []
    for item in _as_relevant(record):
        if item.get("doc"):
            docs.append(doc_map.get(item["doc"], item["doc"]))
    return docs


def relevant_nodes(record: Dict[str, Any]) -> List[str]:
    return [
        str(item["node"])
        for item in _as_relevant(record)
        if item.get("node")
    ]


def normalise_match_text(text: str) -> str:
    ascii_text = str(text or "").translate(_PERSIAN_DIGITS)
    import re

    return re.sub(r"[\s\u200c\u200f\u200e]+", "", ascii_text)


def fold_match_text(text: str) -> str:
    """Canonical display-independent text used by the alias-aware metric."""
    import html
    import re
    import unicodedata

    value = html.unescape(str(text or ""))
    value = unicodedata.normalize("NFKC", value)
    value = value.translate(_PERSIAN_DIGITS)
    value = (
        value.replace("ي", "ی")
        .replace("ك", "ک")
        .replace("ة", "ه")
        .replace("ۀ", "ه")
        .replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ٱ", "ا")
        .replace("ؤ", "و")
        .replace("ئ", "ی")
        .replace("ى", "ی")
    )
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    value = (
        value.replace("\u200c", "")
        .replace("\u200f", " ")
        .replace("\u200e", " ")
        .replace("\u0640", "")
    )
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    value = re.sub(r"[*_`]+", " ", value)
    value = (
        value.replace("–", "-")
        .replace("—", "-")
        .replace("−", "-")
        .replace("ـ", "")
    )
    return re.sub(r"\s+", " ", value).strip()


def _match_key(value: str) -> str:
    folded = fold_match_text(value).lower()
    return "".join(ch for ch in folded if ch.isalnum())


def _alias_tokens(text: str) -> List[str]:
    value = fold_match_text(text).lower()
    # split ZWNJ compounds differently for token-level alias matching
    raw = str(text or "").replace("\u200c", " ")
    folded_raw = fold_match_text(raw).lower()
    tokens = set(re.findall(r"[0-9a-z\u0600-\u06ff]+", folded_raw))
    tokens.update(re.findall(r"[0-9a-z\u0600-\u06ff]+", value))
    return sorted(tokens)


def _segments_of(value: str) -> List[str]:
    import re

    return [part.strip() for part in re.split(r"\s*[>›]\s*", str(value or "")) if part.strip()]


def _segment_matches_path(gold_segment: str, path_segment: str, *, alias: bool) -> bool:
    gold_key = _match_key(gold_segment)
    path_key = _match_key(path_segment)
    if not gold_key or not path_key:
        return False
    if gold_key == path_key or path_key.startswith(gold_key):
        return True
    if not alias:
        return False
    gold_tokens = set(_alias_tokens(gold_segment))
    path_tokens = set(_alias_tokens(path_segment))
    if not gold_tokens or not path_tokens:
        return False
    gold_numbers = {token for token in gold_tokens if token.isdigit()}
    path_numbers = {token for token in path_tokens if token.isdigit()}
    if gold_numbers and not gold_numbers.issubset(path_numbers):
        return False
    missing = gold_tokens - path_tokens
    # Allow one missing modifier (e.g. "ویژه" in a section-heading annotation)
    # while requiring all other distinctive tokens to be present.
    return len(missing) <= 1 and len(path_tokens) >= max(1, len(gold_tokens) - 1)


def node_path_matches(gold_node: str, node_path: str, *, alias: bool = False) -> bool:
    gold_segments = _segments_of(gold_node)
    path_segments = _segments_of(node_path)
    if not gold_segments or not path_segments:
        return False
    cursor = 0
    for gold_index, gold in enumerate(gold_segments):
        matched = False
        for index in range(cursor, len(path_segments)):
            if _segment_matches_path(gold, path_segments[index], alias=alias):
                cursor = index + 1
                matched = True
                break
        if matched:
            continue
        if alias:
            last_segment = gold_segments[-1]
            # Derived annotation parent (e.g. "بخش اول ...") followed by a
            # unique terminal synthetic table-header segment.
            if (
                gold_index < len(gold_segments) - 1
                and _match_key(last_segment).startswith("جدول")
            ):
                continue
            # Terminal table header can also match anywhere in the path.
            if _match_key(gold).startswith("جدول"):
                return any(
                    _segment_matches_path(gold, path_segment, alias=True)
                    for path_segment in path_segments
                )
        return False
    return True


def node_hit_flags(gold_nodes: Sequence[str], source_paths: Sequence[str]) -> Dict[str, Any]:
    if not gold_nodes:
        return {"strict": None, "canonical": None, "alias": None}
    strict = False
    canonical = False
    alias = False
    for node in gold_nodes:
        needle = normalise_match_text(node)[:60]
        if needle and any(needle in normalise_match_text(path) for path in source_paths):
            strict = True
        if any(node_path_matches(node, path, alias=False) for path in source_paths):
            canonical = True
        if any(node_path_matches(node, path, alias=True) for path in source_paths):
            alias = True
    return {"strict": strict, "canonical": canonical, "alias": alias}


def source_hit_modes(
    record: Dict[str, Any],
    *,
    source_docs: Iterable[str],
    source_paths: Iterable[str],
    doc_map: Dict[str, str],
) -> Dict[str, Any]:
    gold_docs = set(relevant_docs(record, doc_map))
    gold_nodes = relevant_nodes(record)
    source_docs_set = {str(doc or "") for doc in source_docs}
    paths = [str(path or "") for path in source_paths]
    flags = node_hit_flags(gold_nodes, paths)
    return {
        "doc_hit": bool(gold_docs & source_docs_set),
        "node_hit_strict": flags["strict"],
        "node_hit_canonical": flags["canonical"],
        "node_hit_alias": flags["alias"],
    }


def source_hits(
    record: Dict[str, Any],
    *,
    source_docs: Iterable[str],
    source_paths: Iterable[str],
    doc_map: Dict[str, str],
) -> Dict[str, Any]:
    gold_docs = set(relevant_docs(record, doc_map))
    gold_nodes = relevant_nodes(record)
    docs = {str(doc or "") for doc in source_docs}
    paths = [str(path or "") for path in source_paths]
    doc_hit = bool(gold_docs & docs)
    node_hit = False
    for node in gold_nodes:
        needle = normalise_match_text(node)[:60]
        if needle and any(needle in normalise_match_text(path) for path in paths):
            node_hit = True
            break
    return {
        "doc_hit": doc_hit,
        "node_hit": node_hit if gold_nodes else None,
    }


def _rate(count: int, denominator: int) -> Optional[float]:
    return round(count / denominator, 4) if denominator else None


def _bucket_rate(bucket: Dict[str, Any], key: str) -> Optional[float]:
    return _rate(bucket[key], bucket["n"])


def _empty_retrieval_bucket() -> Dict[str, int]:
    return {
        "n": 0,
        "doc_hit_at_1": 0,
        "doc_hit_at_5": 0,
        "doc_hit_at_stored_topk": 0,
        "node_hit_at_1": 0,
        "node_hit_at_5": 0,
        "node_hit_at_stored_topk": 0,
    }


def _finish_retrieval_bucket(bucket: Dict[str, int]) -> Dict[str, Any]:
    out: Dict[str, Any] = dict(bucket)
    for key in (
        "doc_hit_at_1",
        "doc_hit_at_5",
        "doc_hit_at_stored_topk",
        "node_hit_at_1",
        "node_hit_at_5",
        "node_hit_at_stored_topk",
    ):
        out[f"{key}_rate"] = _bucket_rate(bucket, key)
    return out


def _add_retrieval_item(
    bucket: Dict[str, int],
    record: Dict[str, Any],
    item: Dict[str, Any],
    doc_map: Dict[str, str],
) -> None:
    if not relevant_nodes(record):
        return
    bucket["n"] += 1
    top = item.get("top") or []
    for k, suffix in ((1, "at_1"), (5, "at_5")):
        subset = top[:k]
        hits = source_hits(
            record,
            source_docs=[s.get("doc_id") for s in subset],
            source_paths=[s.get("node_path") for s in subset],
            doc_map=doc_map,
        )
        bucket[f"doc_hit_{suffix}"] += int(bool(hits["doc_hit"]))
        bucket[f"node_hit_{suffix}"] += int(hits["node_hit"] is True)
    # The saved retrieval items keep only the top-5 paths but the stored
    # boolean was computed over the full top-k returned by the engine.
    bucket["doc_hit_at_stored_topk"] += int(bool(item.get("doc_hit")))
    bucket["node_hit_at_stored_topk"] += int(item.get("node_hit") is True)


def retrieval_metrics(
    gold_records: List[Dict[str, Any]],
    items: List[Dict[str, Any]],
    doc_map: Dict[str, str],
    *,
    top_k: Optional[int] = None,
) -> Dict[str, Any]:
    gold_by_id = {record["id"]: record for record in gold_records}
    ok_items = [item for item in items if item.get("ok")]
    overall = _empty_retrieval_bucket()
    by_table: Dict[str, Dict[str, int]] = {
        "table_20": _empty_retrieval_bucket(),
        "non_table_147": _empty_retrieval_bucket(),
    }
    by_category: Dict[str, Dict[str, int]] = defaultdict(_empty_retrieval_bucket)

    for item in ok_items:
        record = gold_by_id.get(item.get("id"))
        if record is None or not relevant_nodes(record):
            continue
        _add_retrieval_item(overall, record, item, doc_map)
        label = "table_20" if int(record.get("table_based") or 0) else "non_table_147"
        _add_retrieval_item(by_table[label], record, item, doc_map)
        category = str(record.get("category") or "unknown")
        _add_retrieval_item(by_category[category], record, item, doc_map)

    return {
        "n_items": len(items),
        "n_ok": len(ok_items),
        "stored_top_k": top_k,
        "overall": _finish_retrieval_bucket(overall),
        "by_table_flag": {
            name: _finish_retrieval_bucket(bucket)
            for name, bucket in by_table.items()
        },
        "by_category": {
            name: _finish_retrieval_bucket(bucket)
            for name, bucket in sorted(by_category.items())
        },
    }


def _classify_positive(item: Dict[str, Any]) -> str:
    retrieval = item.get("retrieval") or {}
    if item.get("policy_decision") != "answer":
        return "refused_no_citation"
    if retrieval.get("node_hit") is True:
        return "node_hit"
    if retrieval.get("doc_hit"):
        return "doc_hit_node_miss"
    return "wrong_doc_answered"


def _empty_e2e_bucket() -> Dict[str, Any]:
    return {
        "n": 0,
        "answered": 0,
        "doc_hit_cited": 0,
        "node_hit_cited": 0,
        "taxonomy": Counter(),
    }


def _add_e2e_item(bucket: Dict[str, Any], item: Dict[str, Any]) -> None:
    retrieval = item.get("retrieval") or {}
    bucket["n"] += 1
    if item.get("policy_decision") == "answer":
        bucket["answered"] += 1
    bucket["doc_hit_cited"] += int(bool(retrieval.get("doc_hit")))
    bucket["node_hit_cited"] += int(retrieval.get("node_hit") is True)
    bucket["taxonomy"][_classify_positive(item)] += 1


def _finish_e2e_bucket(bucket: Dict[str, Any]) -> Dict[str, Any]:
    n = bucket["n"]
    answered = bucket["answered"]
    taxonomy = dict(bucket["taxonomy"])
    return {
        "n": n,
        "answered": answered,
        "doc_hit_cited": bucket["doc_hit_cited"],
        "node_hit_cited": bucket["node_hit_cited"],
        "doc_hit_cited_rate": _rate(bucket["doc_hit_cited"], n),
        "node_hit_cited_rate": _rate(bucket["node_hit_cited"], n),
        "node_hit_cited_rate_answered": _rate(bucket["node_hit_cited"], answered),
        "doc_hit_cited_rate_answered": _rate(bucket["doc_hit_cited"], answered),
        "taxonomy": taxonomy,
        "taxonomy_rates": {
            key: _rate(value, n) for key, value in sorted(taxonomy.items())
        },
    }


def e2e_metrics(
    gold_records: List[Dict[str, Any]],
    items: List[Dict[str, Any]],
) -> Dict[str, Any]:
    gold_by_id = {record["id"]: record for record in gold_records}
    ok_items = [item for item in items if item.get("ok")]
    overall = _empty_e2e_bucket()
    by_table: Dict[str, Dict[str, Any]] = {
        "table_20": _empty_e2e_bucket(),
        "non_table_147": _empty_e2e_bucket(),
    }
    by_category: Dict[str, Dict[str, Any]] = defaultdict(_empty_e2e_bucket)
    decision_confusion: Dict[str, Counter] = defaultdict(Counter)
    negatives = 0
    negative_declined = 0

    for item in ok_items:
        record = gold_by_id.get(item.get("id"))
        if record is None:
            continue
        expected = "decline" if record.get("category") == "negative" else "answer"
        decision_confusion[expected][str(item.get("policy_decision"))] += 1
        if expected == "decline":
            negatives += 1
            if item.get("policy_decision") == "decline":
                negative_declined += 1
            continue
        _add_e2e_item(overall, item)
        label = "table_20" if int(record.get("table_based") or 0) else "non_table_147"
        _add_e2e_item(by_table[label], item)
        category = str(record.get("category") or "unknown")
        _add_e2e_item(by_category[category], item)

    overall_out = _finish_e2e_bucket(overall)
    overall_out.update(
        {
            "negative_n": negatives,
            "negative_declined": negative_declined,
            "negative_decline_rate": _rate(negative_declined, negatives),
            "decision_confusion": {
                gold: dict(counter)
                for gold, counter in sorted(decision_confusion.items())
            },
        }
    )
    return {
        "n_items": len(items),
        "n_ok": len(ok_items),
        "overall": overall_out,
        "by_table_flag": {
            name: _finish_e2e_bucket(bucket)
            for name, bucket in by_table.items()
        },
        "by_category": {
            name: _finish_e2e_bucket(bucket)
            for name, bucket in sorted(by_category.items())
        },
    }


def collect(
    gold_path: Path,
    doc_map_path: Path,
    retrieval_run: Path,
    e2e_run: Path,
) -> Dict[str, Any]:
    gold_records = load_jsonl(gold_path)
    doc_map = load_doc_map(doc_map_path)
    retrieval_items_path = retrieval_run / "items.jsonl"
    e2e_items_path = e2e_run / "items.jsonl"
    retrieval_items = load_jsonl(retrieval_items_path)
    e2e_items = load_jsonl(e2e_items_path)
    retrieval_summary_path = retrieval_run / "summary.json"
    retrieval_top_k = None
    if retrieval_summary_path.exists():
        summary = json.loads(retrieval_summary_path.read_text(encoding="utf-8"))
        retrieval_top_k = summary.get("top_k")
    if retrieval_top_k is None:
        retrieval_top_k = 10
    return {
        "schema_version": "node-aware-phase0-v1",
        "inputs": {
            "gold": {
                "path": str(gold_path),
                "sha256": sha256_file(gold_path),
            },
            "doc_map": {
                "path": str(doc_map_path),
                "sha256": sha256_file(doc_map_path),
            },
            "retrieval_run": {
                "path": str(retrieval_run),
                "items_sha256": sha256_file(retrieval_items_path),
            },
            "e2e_run": {
                "path": str(e2e_run),
                "items_sha256": sha256_file(e2e_items_path),
            },
        },
        "retrieval": {
            "run": str(retrieval_run),
            "top_k_inferred": retrieval_top_k,
            **retrieval_metrics(
                gold_records, retrieval_items, doc_map, top_k=retrieval_top_k
            ),
        },
        "e2e": {
            "run": str(e2e_run),
            **e2e_metrics(gold_records, e2e_items),
        },
    }


def _fmt_rate(value: Optional[float]) -> str:
    return "—" if value is None else f"{value:.4f}"


def _retrieval_row(label: str, bucket: Dict[str, Any]) -> str:
    return (
        f"| {label} | {bucket['n']} | "
        f"{_fmt_rate(bucket.get('doc_hit_at_1_rate'))} / "
        f"{_fmt_rate(bucket.get('doc_hit_at_5_rate'))} / "
        f"{_fmt_rate(bucket.get('doc_hit_at_stored_topk_rate'))} | "
        f"{_fmt_rate(bucket.get('node_hit_at_1_rate'))} / "
        f"{_fmt_rate(bucket.get('node_hit_at_5_rate'))} / "
        f"{_fmt_rate(bucket.get('node_hit_at_stored_topk_rate'))} |"
    )


def render_markdown(data: Dict[str, Any]) -> str:
    r = data["retrieval"]
    e = data["e2e"]
    lines: List[str] = [
        "# سنجه‌های node-aware — خط پایهٔ فاز ۰",
        "",
        f"- مجموعهٔ طلایی: `{data['inputs']['gold']['path']}`",
        f"- اجرای بازیابی مستقل: `{r['run']}` (top_k ذخیره‌شده: {r['top_k_inferred']})",
        f"- اجرای سرتاسری: `{e['run']}`",
        "",
        "## ۱) بازیابی مستقل مثبت‌ها",
        "",
        "مسیرها از `top` پنج مورد ذخیره‌شده بازمحاسبه شده‌اند؛ ستون top-k ذخیره‌شده همان `doc_hit`/`node_hit` ذخیره‌شده در `items.jsonl` است (محاسبه‌شده روی همهٔ منابع برگشتی).",
        "",
        "| گروه | n | doc@1 / doc@5 / doc@top-k | node@1 / node@5 / node@top-k |",
        "| :--- | ---: | :--- | :--- |",
        _retrieval_row("همهٔ مثبت‌ها", r["overall"]),
        _retrieval_row("table_20", r["by_table_flag"]["table_20"]),
        _retrieval_row("non_table_147", r["by_table_flag"]["non_table_147"]),
    ]
    for name, bucket in r["by_category"].items():
        lines.append(_retrieval_row(f"دسته: {name}", bucket))

    o = e["overall"]
    lines += [
        "",
        "## ۲) اجرای سرتاسری — ساختار خطاهای گره",
        "",
        f"- مثبت‌ها: {o['n']} | پاسخ‌داده‌شده: {o['answered']}",
        f"- برخورد سند منابع نهایی: {o['doc_hit_cited']} از {o['n']} = {_fmt_rate(o['doc_hit_cited_rate'])}",
        f"- برخورد گره منابع نهایی: {o['node_hit_cited']} از {o['n']} = {_fmt_rate(o['node_hit_cited_rate'])}",
        f"- برخورد گره در مثبت‌های پاسخ‌داده‌شده: {o['node_hit_cited']} از {o['answered']} = {_fmt_rate(o['node_hit_cited_rate_answered'])}",
        f"- سؤال‌های منفی: {o['negative_n']} | رد درست: {o['negative_declined']} = {_fmt_rate(o['negative_decline_rate'])}",
        f"- ماتریس تصمیم: `{json.dumps(o['decision_confusion'], ensure_ascii=False)}`",
        "",
        "| تاکسونومی | تعداد | نرخ از مثبت‌ها |",
        "| :--- | ---: | ---: |",
    ]
    for key, count in o["taxonomy"].items():
        lines.append(f"| {key} | {count} | {_fmt_rate(o['taxonomy_rates'].get(key))} |")

    lines += [
        "",
        "### تفکیک table_20 / non_table_147",
        "",
        "| گروه | n | پاسخ‌داده‌شده | doc_hit | node_hit | node_hit (پاسخ‌داده‌شده) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, bucket in e["by_table_flag"].items():
        lines.append(
            f"| {name} | {bucket['n']} | {bucket['answered']} | "
            f"{bucket['doc_hit_cited']} ({_fmt_rate(bucket['doc_hit_cited_rate'])}) | "
            f"{bucket['node_hit_cited']} ({_fmt_rate(bucket['node_hit_cited_rate'])}) | "
            f"{_fmt_rate(bucket['node_hit_cited_rate_answered'])} |"
        )
    lines += [
        "",
        "### تفکیک دسته‌ها",
        "",
        "| دسته | n | پاسخ‌داده‌شده | doc_hit | node_hit | تاکسونومی |",
        "| :--- | ---: | ---: | ---: | ---: | :--- |",
    ]
    for name, bucket in e["by_category"].items():
        lines.append(
            f"| {name} | {bucket['n']} | {bucket['answered']} | "
            f"{bucket['doc_hit_cited']} | {bucket['node_hit_cited']} | "
            f"`{json.dumps(bucket['taxonomy'], ensure_ascii=False)}` |"
        )
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--doc-map", type=Path, default=DEFAULT_DOC_MAP)
    parser.add_argument("--retrieval-run", type=Path, default=DEFAULT_RETRIEVAL_RUN)
    parser.add_argument("--e2e-run", type=Path, default=DEFAULT_E2E_RUN)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    data = collect(args.gold, args.doc_map, args.retrieval_run, args.e2e_run)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "node_aware_baseline.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "node_aware_baseline.md").write_text(
        render_markdown(data), encoding="utf-8"
    )
    print(f"wrote node-aware baseline to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
