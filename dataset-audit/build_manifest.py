"""Phase 1: build manifest.csv — one row per document, the source of truth.

Classification is rule-based and deterministic. Anything the rules cannot decide
confidently is written with `needs_review=yes` plus a reason.
"""

from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import re
import sys
import unicodedata

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent / "final_database"
MD_ROOT = HERE.parent / "final_database_md"
AUDIT = HERE

FA = str.maketrans("\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9", "0123456789")

# Columns added after the original 21-field build (Phase 2/4 and A2b). A plain
# rebuild would silently drop them, so the guard below refuses to overwrite a
# manifest that carries any of them.
APPROVED_METADATA_COLUMNS = (
    "calendar",
    "approval_date",
    "amendment_date",
    "effective_date",
    "valid_until",
    "effective_note",
    "validity_note",
    "parent_doc_id",
    "amends",
    "supersedes",
    "superseded_by",
    "keywords",
    "topic",
)

# Values preserved across a rebuild when --merge-approved-metadata is used.
# status/approving_body are base columns whose enriched values must survive too.
MERGE_FIELDS = ("status", "approving_body") + APPROVED_METADATA_COLUMNS

BASE_FIELDS = [
    "doc_id", "source_path", "md_path", "sha256", "ext", "bytes", "pages",
    "degree", "degree_all", "doc_type", "audience", "track", "title",
    "year", "article_count", "note_count", "content_mode", "status",
    "approving_body", "duplicate_of", "flags",
]


def _manifest_rows(path: pathlib.Path):
    if not path.exists():
        return [], []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), [dict(row) for row in reader]


def approved_metadata_summary(path: pathlib.Path) -> dict:
    """Count approved metadata that a plain rebuild would discard."""
    fields, rows = _manifest_rows(path)
    extra_columns = [name for name in APPROVED_METADATA_COLUMNS if name in fields]
    non_current = sum(
        1
        for row in rows
        if (row.get("status") or "current").strip().lower() != "current"
    )
    populated_body = sum(
        1
        for row in rows
        if (row.get("approving_body") or "-").strip() not in ("", "-")
    )
    extra_values = sum(
        1
        for row in rows
        for name in extra_columns
        if (row.get(name) or "").strip() not in ("", "-")
    )
    return {
        "rows": len(rows),
        "extra_columns": extra_columns,
        "non_current": non_current,
        "populated_approving_body": populated_body,
        "extra_values": extra_values,
    }


def guard_metadata_loss(path: pathlib.Path, *, allow: bool = False) -> None:
    """Abort a plain rebuild when it would drop approved/enriched metadata."""
    summary = approved_metadata_summary(path)
    if summary["rows"] == 0 or allow:
        return
    if not (
        summary["extra_columns"]
        or summary["non_current"]
        or summary["populated_approving_body"]
        or summary["extra_values"]
    ):
        return
    raise SystemExit(
        "REFUSING to overwrite {}: the existing manifest contains approved "
        "metadata that this script would drop.\n"
        "  extra columns: {}\n"
        "  non-current rows: {}\n"
        "  populated approving_body: {}\n"
        "  non-empty values in extra columns: {}\n"
        "Create a backup and merge these fields manually, or pass "
        "--merge-approved-metadata to preserve them, or "
        "--allow-metadata-loss to discard them.".format(
            path,
            ", ".join(summary["extra_columns"]) or "-",
            summary["non_current"],
            summary["populated_approving_body"],
            summary["extra_values"],
        )
    )


def merged_fields(old_fields: list[str]) -> list[str]:
    """Base schema plus the approved columns present in the old manifest."""
    extra = [
        name
        for name in old_fields
        if name not in BASE_FIELDS and name in APPROVED_METADATA_COLUMNS
    ]
    return list(BASE_FIELDS) + extra


def merge_metadata(
    rows: list[dict],
    old_rows: list[dict],
    old_fields: list[str],
) -> list[dict]:
    """Copy approved/enriched metadata from the old manifest by source path.

    A unique sha256 fallback keeps metadata when a source file was moved.  The
    old doc_id is reported when it changes; new docs keep their generated id.
    """
    old_by_source = {
        str(row.get("source_path") or ""): row for row in old_rows
    }
    old_by_sha: dict[str, list[dict]] = {}
    for row in old_rows:
        old_by_sha.setdefault(str(row.get("sha256") or ""), []).append(row)

    warnings: list[dict] = []
    for row in rows:
        old = old_by_source.get(str(row.get("source_path") or ""))
        if old is None:
            candidates = old_by_sha.get(str(row.get("sha256") or ""), [])
            if len(candidates) == 1:
                old = candidates[0]
        if old is None:
            continue
        for field in MERGE_FIELDS:
            if field in old_fields and field in old:
                value = old.get(field)
                if value not in (None, ""):
                    row[field] = value
        old_id = str(old.get("doc_id") or "").strip()
        new_id = str(row.get("doc_id") or "").strip()
        if old_id and old_id != new_id:
            warnings.append(
                {
                    "source_path": row.get("source_path"),
                    "old_doc_id": old_id,
                    "new_doc_id": new_id,
                }
            )
    return warnings

TOP_DEGREE = {
    "aLL": ["all"],
    "Bachelar": ["bachelor"],
    "Master": ["master"],
    "Doctora": ["doctorate"],
    "Master and bachelar": ["bachelor", "master"],
    "master_and_doctora": ["master", "doctorate"],
    "VC": ["all"],
}

TRACKS = {
    "communication": "communication",
    "Control": "control",
    "electronics": "electronics",
    "Medical_engineering": "medical",
    "power": "power",
    "دروس مشترک": "shared",
}

REGULATION_WORDS = ("آیین‌نامه", "آیین‌نامه", "آئین", "شیوه‌نامه", "شیوه نامه", "دستورالعمل",
                    "ضوابط", "الحاقیه", "مقررات")
FORM_WORDS = ("فرم", "درخواست", "کاربرگ", "صورتجلسه", "اطلاعیه", "گواهی", "تکمیل مدارک",
              "پیشنهاد عنوان", "تمپلیت", "قالب")
GUIDE_WORDS = ("راهنما", "روندنما", "روند نمای", "روندنمای", "مراحل", "نحوه", "گردش کار")


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def frontmatter(text: str) -> dict:
    m = re.match(r"\A---\n(.*?)\n---\n", text, flags=re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def classify(rel: pathlib.Path, fm: dict, text: str) -> dict:
    parts = rel.parts
    top = parts[0]
    name = rel.stem
    degrees = TOP_DEGREE.get(top, ["all"])
    track = None
    doc_type = None
    confident = False
    review = []

    def hit(words) -> bool:
        return any(w in name for w in words)

    if "سیلابس_درسی" in parts:
        doc_type, confident = "syllabus", True
        idx = parts.index("سیلابس_درسی")
        if idx + 1 < len(parts) - 1:
            track = TRACKS.get(parts[idx + 1], None)
    elif "تقویم" in name:
        doc_type, confident = "calendar", True
    elif "برنامه_درسی_جامع" in " ".join(parts):
        doc_type, confident = "curriculum", True
    elif hit(("فهرست دروس", "برنامه درسی", "برنامه دروس", "دروس عمومی")):
        doc_type, confident = "curriculum", True
    elif "الحاقیه" in name or "تبصره الحاقی" in text[:6000]:
        doc_type, confident = "regulation_amendment", True
    elif "ضوابط" in name:
        doc_type, confident = "regulation", True
    elif any(w in name for w in REGULATION_WORDS):
        doc_type = "regulation"
        confident = True
        if "دستورالعمل" in name and "ماده" not in text:
            doc_type = "instruction"
    elif hit(("اخذ درس", "نکات", "راهنما", "روندنما", "روند نمای", "روندنمای",
              "مراحل", "نحوه", "گردش کار")):
        doc_type, confident = "guide", True
    elif any(w in name for w in FORM_WORDS):
        doc_type, confident = "form", True
    elif rel.suffix.lower() in {".doc", ".docx"}:
        doc_type, confident = "form", False
    else:
        doc_type = "guide"
        review.append("doc_type guessed")

    # explicit overrides for documents the generic rules mis-read
    OVERRIDES = {
        "MSCPhD1400S": "instruction",
        "proposal-master-1403": "form",
        "دستورالعمل بسندگی زبان دکتری": "instruction",
        "راهنمای کمیسیون موارد خاص": "guide",
        "r1400ar": "guide",
    }
    if name in OVERRIDES:
        doc_type, confident = OVERRIDES[name], True
        review = [r for r in review if r != "doc_type guessed"]

    if rel.suffix.lower() in {".doc", ".docx"} and doc_type == "regulation":
        review.append("word regulation")

    # degree sanity: a folder copy that claims a degree but the text mentions all
    if "کلیه مقاطع" in text[:3000] or "تمامی مقاطع" in text[:3000]:
        if degrees != ["all"]:
            review.append("text mentions all levels")

    audience = "student"
    if doc_type in {"regulation", "regulation_amendment", "instruction"}:
        audience = "all"
    if doc_type == "form" and ("استاد" in name or "راهنما" in name):
        audience = "student, faculty"
    if doc_type == "curriculum":
        audience = "student, faculty"

    return {"degrees": degrees, "doc_type": doc_type, "audience": audience,
            "track": track or "", "review": review}


def main() -> None:
    merge = "--merge-approved-metadata" in sys.argv
    allow_loss = "--allow-metadata-loss" in sys.argv
    if merge and allow_loss:
        raise SystemExit(
            "choose one: --merge-approved-metadata or --allow-metadata-loss"
        )
    guard_metadata_loss(
        AUDIT / "manifest.csv",
        allow=allow_loss or merge,
    )
    old_fields, old_rows = _manifest_rows(AUDIT / "manifest.csv")
    md_by_source = {}
    for md in MD_ROOT.rglob("*.md"):
        fm = frontmatter(md.read_text(encoding="utf-8"))
        src = fm.get("source_path")
        if src:
            md_by_source[src.replace("\\", "/")] = md

    rows = []
    sources = sorted(p for p in ROOT.rglob("*") if p.is_file())
    for src in sources:
        rel = src.relative_to(ROOT)
        rel_s = str(rel).replace("\\", "/")
        md = md_by_source.get(rel_s)
        text = md.read_text(encoding="utf-8") if md else ""
        fm = frontmatter(text) if text else {}
        info = classify(rel, fm, text)

        body = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)

        title = fm.get("title") or ""
        if not title:
            m = re.search(r"(?m)^#\s+(.+)$", body)
            if m:
                title = m.group(1).strip()
        if not title:
            strong = ("آیین‌نامه", "آیین نامه", "آئین", "شیوه‌نامه", "شیوه نامه",
                      "دستورالعمل", "ضوابط", "فرم", "راهنما", "روندنما", "کاربرگ",
                      "صورتجلسه", "اطلاعیه", "پیشنهاد", "تمپلیت", "MSC")
            weak = ("برنامه", "فهرست", "نکات")
            strong_hit = weak_hit = ""
            for line in body.splitlines()[:30]:
                clean = re.sub(r"^[#*\s]+|[#*\s]+$", "", line).strip()
                if not (8 <= len(clean) <= 200):
                    continue
                if any(b in clean for b in ("بسمه", "جمهوری اسلامی", "دبیرخانه", "تاسیس")):
                    continue
                if not strong_hit and any(k in clean for k in strong):
                    strong_hit = clean
                elif not weak_hit and any(k in clean for k in weak):
                    weak_hit = clean
                if strong_hit:
                    break
            title = strong_hit or weak_hit
        if not title:
            title = rel.stem
        title = title.strip().strip("»«\"'").strip()

        body = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
        years = [y for y in re.findall(r"(?:1[34]\d{2})", body.translate(FA)) if y != "1307"]
        year = max(set(years), key=years.count) if years else ""

        arts = re.findall(
            r"(?m)^\s*(?:\|\s*)?(?:#{1,6}\s*)?(?:\*\*)?\s*ماد[هّٔ]\s*[:\-–]?\s*([۰-۹0-9]{1,4})",
            body)
        articles = len({int(x.translate(FA)) for x in arts if int(x.translate(FA)) <= 200})
        if info["doc_type"] not in {"regulation", "regulation_amendment", "instruction"}:
            articles = 0
        notes = len(re.findall(r"تبصره", body))

        pages = fm.get("source_pages") or ""
        content_mode = fm.get("content_mode", "text")
        quality = fm.get("source_quality", "")
        review = list(info["review"])
        if not md:
            review.append("no markdown")
        if content_mode == "image":
            review.append("image doc")
        if quality:
            review.append(quality)
        if info["doc_type"] == "regulation" and articles == 0:
            review.append("regulation without articles")
        rows.append({
            "doc_id": "",
            "source_path": rel_s,
            "md_path": str(md.relative_to(MD_ROOT)).replace("\\", "/") if md else "",
            "sha256": sha256(src),
            "ext": src.suffix.lower(),
            "bytes": src.stat().st_size,
            "pages": pages,
            "degree": "|".join(info["degrees"]),
            "degree_all": "yes" if info["degrees"] == ["all"] else "no",
            "doc_type": info["doc_type"],
            "audience": info["audience"],
            "track": info["track"],
            "title": unicodedata.normalize("NFC", title),
            "year": year,
            "article_count": articles,
            "note_count": notes,
            "content_mode": content_mode,
            "status": "current",
            "approving_body": "-",
            "duplicate_of": "",
            "flags": "; ".join(dict.fromkeys(review)),
        })
        if not rows[-1]["year"] and rows[-1]["doc_type"] in {
                "regulation", "regulation_amendment", "instruction"}:
            rows[-1]["year"] = "-"

    # deterministic ids per (degree, doc_type)
    groups = {}
    for r in rows:
        key = (r["degree"], r["doc_type"])
        groups.setdefault(key, []).append(r)
    for (degree, doc_type), group in groups.items():
        group.sort(key=lambda r: r["source_path"])
        prefix = degree.replace("|", "-").replace(" ", "-")
        for i, r in enumerate(group, 1):
            r["doc_id"] = "%s-%s-%03d" % (prefix, doc_type, i)

    # identical content: keep one canonical copy, mark the rest
    by_hash = {}
    for r in rows:
        by_hash.setdefault(r["sha256"], []).append(r)
    for sha, group in by_hash.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda r: (r["degree_all"] != "yes", len(r["source_path"])))
        canon = group[0]
        for r in group[1:]:
            r["duplicate_of"] = canon["doc_id"]
            r["flags"] = "; ".join(x for x in (r["flags"], "duplicate") if x)

    if merge and old_rows:
        unknown = [
            name
            for name in old_fields
            if name not in BASE_FIELDS and name not in APPROVED_METADATA_COLUMNS
        ]
        if unknown:
            print("warning: dropping unknown manifest columns: " + ", ".join(unknown))
        for warning in merge_metadata(rows, old_rows, old_fields):
            print(
                "warning: doc_id changed for {source_path}: "
                "{old_doc_id} -> {new_doc_id}".format(**warning)
            )
        fields = merged_fields(old_fields)
    else:
        fields = list(BASE_FIELDS)

    with (AUDIT / "manifest.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    review_rows = [r for r in rows if r["flags"]]
    with (AUDIT / "manifest_review.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(review_rows)

    stats = {
        "documents": len(rows),
        "with_markdown": sum(1 for r in rows if r["md_path"]),
        "by_degree": {},
        "by_type": {},
        "needs_review": len(review_rows),
    }
    for r in rows:
        stats["by_degree"][r["degree"]] = stats["by_degree"].get(r["degree"], 0) + 1
        stats["by_type"][r["doc_type"]] = stats["by_type"].get(r["doc_type"], 0) + 1
    (AUDIT / "manifest_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")

    print(json.dumps(stats, ensure_ascii=False, indent=1))
    print("\nreview reasons:")
    reasons = {}
    for r in review_rows:
        for f in r["flags"].split("; "):
            reasons[f] = reasons.get(f, 0) + 1
    for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]):
        print("  %-30s %d" % (k, v))


if __name__ == "__main__":
    main()
