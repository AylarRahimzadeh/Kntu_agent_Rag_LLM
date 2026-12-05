"""Honest verification: coverage, metadata fill-rate, chunk integrity."""

from __future__ import annotations

import csv
import json
import pathlib
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent / "final_database"
MD = HERE.parent / "final_database_md"
AUDIT = HERE
KN = AUDIT / "knowledge"

rows = list(csv.DictReader((AUDIT / "manifest.csv").open(encoding="utf-8-sig")))
chunks = [json.loads(l) for l in (KN / "chunks.jsonl").open(encoding="utf-8")]
docs_art = [json.loads(l) for l in (KN / "articles.jsonl").open(encoding="utf-8")]

print("=" * 72)
print("1) COVERAGE BY FOLDER")
print("%-26s %6s %6s %6s %8s" % ("folder", "files", "md", "chunks", "articles"))
by_top = defaultdict(lambda: {"files": 0, "md": 0, "chunks": 0, "articles": 0})
for r in rows:
    top = r["source_path"].split("/")[0]
    by_top[top]["files"] += 1
    if (MD / r["md_path"]).exists():
        by_top[top]["md"] += 1
for c in chunks:
    by_top[c["source_path"].split("/")[0]]["chunks"] += 1
for d in docs_art:
    by_top[d["source_path"].split("/")[0]]["articles"] += len(d.get("articles") or [])
for top in sorted(by_top):
    b = by_top[top]
    print("%-26s %6d %6d %6d %8d" % (top, b["files"], b["md"], b["chunks"], b["articles"]))

print("\n" + "=" * 72)
print("2) INTEGRITY")
print("  manifest rows            ", len(rows))
print("  unique doc_id            ", len({r["doc_id"] for r in rows}))
print("  md missing               ", sum(1 for r in rows if not (MD / r["md_path"]).exists()))
print("  source missing           ", sum(1 for r in rows if not (SRC / r["source_path"]).exists()))
print("  empty title              ", sum(1 for r in rows if not r["title"].strip()))
print("  duplicates marked        ", sum(1 for r in rows if r["duplicate_of"]))
print("  docs with zero chunks    ", sum(1 for r in rows if not any(c["doc_id"] == r["doc_id"] for c in chunks)))

orphans = []
known = {r["md_path"] for r in rows}
for md in MD.rglob("*.md"):
    rel = str(md.relative_to(MD)).replace("\\", "/")
    if rel not in known:
        orphans.append(rel)
print("  orphan md (no manifest)  ", len(orphans))
for o in orphans[:5]:
    print("      ", o)

print("\n" + "=" * 72)
print("3) METADATA FILL RATE (document level)")
def fill(col):
    vals = [r[col] for r in rows]
    empty = sum(1 for v in vals if v in ("", "-", "None"))
    return len(vals) - empty, len(vals)

for col in ("title", "degree", "doc_type", "audience", "track", "year",
            "article_count", "approving_body", "md_path"):
    got, total = fill(col)
    print("  %-16s %3d/%3d  (%.0f%%)" % (col, got, total, 100 * got / total))

print("\n" + "=" * 72)
print("4) CHUNKING")
print("  total chunks             ", len(chunks))
print("  empty text               ", sum(1 for c in chunks if not c["text"].strip()))
print("  max token estimate       ", max(c["token_estimate"] for c in chunks))
print("  over 512 tokens          ", sum(1 for c in chunks if c["token_estimate"] > 512))
print("  with cross_refs          ", sum(1 for c in chunks if c["cross_refs"]))
print("  with page                ", sum(1 for c in chunks if c["page"]))
print("  quality flagged          ", sum(1 for c in chunks if c.get("quality")))
print("  roles                    ", dict(Counter(
    "note" if c["note_no"] is not None else "article" if c["article_no"] is not None else "section"
    for c in chunks)))

print("\n  article docs:")
for d in docs_art:
    if not d.get("articles"):
        continue
    nums = [a["article_no"] for a in d["articles"]]
    gaps = [n for n in range(1, max(nums) + 1) if n not in set(nums)]
    print("    %-34s n=%-3d gaps=%s" % (d["doc_id"], len(nums), gaps or "none"))

print("\n  outline docs:")
out = [d for d in docs_art if "outline" in d]
secs = [len(d["outline"]) for d in out]
print("    docs=%d  sections min/median/max = %d/%d/%d  single-section=%d" % (
    len(out), min(secs), sorted(secs)[len(secs) // 2], max(secs), sum(1 for s in secs if s == 1)))
