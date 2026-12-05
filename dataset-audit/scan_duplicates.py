"""Read-only duplicate audit of ``final_database``.

Writes three artefacts next to this file (nothing under final_database is touched):

    duplicates.csv   one row per file: sha256, exact-duplicate group, canonical pick
    similarity.csv   pairwise text similarity between converted Markdown files
    stems.csv        files sharing a stem across different folders
"""

from __future__ import annotations

import csv
import hashlib
import itertools
import json
import pathlib
import re
import unicodedata

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE = ROOT / "final_database"
CORPUS = ROOT / "final_database_md"
OUT = HERE

EXTS = {".pdf", ".doc", ".docx", ".jpg", ".jpeg", ".png"}
#: folders that describe the *rendition* of a file, not its content
RENDITION_DIRS = {"scanned", "Text_based"}


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u200c", " ").replace("\u200f", "").replace("\u200e", "")
    text = re.sub(r"[\u064a\u0649]", "\u06cc", text)   # ي/ى -> ی
    text = re.sub(r"\u0643", "\u06a9", text)           # ك -> ک
    text = re.sub(r"[\u064b-\u0652]", "", text)        # diacritics
    text = re.sub(r"[^\w\u0600-\u06ff]+", " ", text)
    text = re.sub(r"\d", "0", text)
    return re.sub(r"\s+", " ", text).strip()


def shingles(text: str, k: int = 5) -> set[str]:
    words = norm(text).split()
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def main() -> None:
    OUT.mkdir(exist_ok=True)

    files = [p for p in SOURCE.rglob("*") if p.is_file() and p.suffix.lower() in EXTS]
    rows = []
    for p in files:
        rel = p.relative_to(SOURCE)
        top = rel.parts[0]
        rows.append({
            "path": str(rel).replace("\\", "/"),
            "top": top,
            "name": p.name,
            "stem": p.stem,
            "ext": p.suffix.lower(),
            "bytes": p.stat().st_size,
            "sha256": sha256(p),
        })

    # ---- canonical pick -------------------------------------------------
    # Prefer: content folder over rendition folder, pdf over doc/docx,
    # descriptive name over "N_text"/"N_OCR", then larger file.
    def score(row: dict) -> tuple:
        descriptive = 0 if re.fullmatch(r"\d+_(text|OCR)( \(\d+\))?", row["stem"]) else 1
        return (
            1 if row["top"] not in RENDITION_DIRS else 0,
            descriptive,
            1 if row["ext"] == ".pdf" else 0,
            row["bytes"],
        )

    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["sha256"], []).append(row)

    canonical_by_sha = {}
    for sh, members in groups.items():
        members.sort(key=score, reverse=True)
        canonical_by_sha[sh] = members[0]["path"]
        for i, m in enumerate(members):
            m["group_size"] = len(members)
            m["is_canonical"] = i == 0
            m["canonical"] = members[0]["path"]

    with (OUT / "duplicates.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=[
            "path", "top", "name", "stem", "ext", "bytes", "sha256",
            "group_size", "is_canonical", "canonical",
        ])
        w.writeheader()
        for r in sorted(rows, key=lambda x: (x["group_size"] < 2, x["sha256"], x["path"])):
            w.writerow(r)

    # ---- stem collisions across folders ---------------------------------
    by_stem: dict[str, list[dict]] = {}
    for r in rows:
        by_stem.setdefault(r["stem"], []).append(r)

    with (OUT / "stems.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["stem", "n_files", "n_distinct_contents", "paths"])
        for stem, members in sorted(by_stem.items()):
            if len(members) < 2:
                continue
            shas = {m["sha256"] for m in members}
            w.writerow([stem, len(members), len(shas),
                        " | ".join(m["path"] for m in members)])

    # ---- text similarity of converted markdown --------------------------
    docs = {}
    for f in sorted(CORPUS.rglob("*.md")):
        raw = f.read_text(encoding="utf-8")
        body = re.sub(r"^---\n.*?\n---\n", "", raw, flags=re.S)
        title = ""
        m = re.search(r"(?m)^regulation_title:\s*(.+)$", raw)
        if m:
            title = m.group(1).strip().strip('"')
        docs[f.stem] = {"sh": shingles(body), "chars": len(body), "title": title}

    pairs = []
    for a, b in itertools.combinations(sorted(docs), 2):
        A, B = docs[a]["sh"], docs[b]["sh"]
        if not A or not B:
            continue
        inter = len(A & B)
        cont = inter / min(len(A), len(B))
        jac = inter / len(A | B)
        if cont >= 0.20 or jac >= 0.15:
            pairs.append({
                "a": a, "b": b,
                "containment": round(cont, 3),
                "jaccard": round(jac, 3),
                "chars_a": docs[a]["chars"], "chars_b": docs[b]["chars"],
                "title_a": docs[a]["title"], "title_b": docs[b]["title"],
            })

    with (OUT / "similarity.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(pairs[0].keys()) if pairs else
                           ["a", "b", "containment", "jaccard", "chars_a", "chars_b",
                            "title_a", "title_b"])
        w.writeheader()
        w.writerows(sorted(pairs, key=lambda p: -p["containment"]))

    summary = {
        "files": len(rows),
        "distinct_contents": len(groups),
        "duplicate_groups": sum(1 for m in groups.values() if len(m) > 1),
        "redundant_copies": sum(len(m) - 1 for m in groups.values() if len(m) > 1),
        "bytes_total": sum(r["bytes"] for r in rows),
        "bytes_unique": sum(max(m["bytes"] for m in members) for members in groups.values()),
        "stem_groups": sum(1 for m in by_stem.values() if len(m) > 1),
        "stem_conflicts": sum(1 for m in by_stem.values() if len({x["sha256"] for x in m}) > 1),
        "md_files": len(docs),
        "similar_pairs": len(pairs),
        "by_top": {},
    }
    for r in rows:
        b = summary["by_top"].setdefault(r["top"], {"files": 0, "bytes": 0, "unique": 0})
        b["files"] += 1
        b["bytes"] += r["bytes"]
    for sh, members in groups.items():
        top = members[0]["top"]
        summary["by_top"][top]["unique"] += members[0]["bytes"]

    (OUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
