"""Analyse the *actual* corpus the product layer sees: Gemini-generated Markdown.

The web app stores every conversion under
``KNTU-Agentic-RAG-Chatbot-main/backend/uploaded_docs``:

* ``ingestion/job_<id>/raw.md``      - first automatic Gemini output
* ``ingestion/job_<id>/approved.md`` - officer-reviewed output
* ``<uuid>.md``                      - direct Markdown uploads

This script de-duplicates by normalised body (front-matter ignored), then
reports the statistics that matter for the hardware text front-end.

Usage:
    uv run python hardware/python/analyze_markdown_corpus.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend" / "uploaded_docs"
OUT = ROOT / "hardware" / "data" / "markdown_corpus_stats.json"

sys.path.insert(0, str(ROOT / "hardware" / "python"))
from hw_profile import tokens_from_text  # noqa: E402


FRONTMATTER = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.DOTALL)
SPACE = re.compile(r"\s+")


def body(text: str) -> str:
    return FRONTMATTER.sub("", text).strip()


def normalised(text: str) -> str:
    return SPACE.sub(" ", body(text)).strip()


def main() -> int:
    if not DOCS.is_dir():
        raise SystemExit(f"missing {DOCS}")

    files = sorted(DOCS.rglob("*.md"))
    groups: dict[str, list[tuple[Path, str, str]]] = {}
    for path in files:
        raw = path.read_text(encoding="utf-8", errors="replace")
        norm = normalised(raw)
        if not norm:
            continue
        digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]
        groups.setdefault(digest, []).append((path, raw, norm))

    docs = []
    total_chars = 0
    total_tokens = 0
    all_token_texts: list[str] = []
    all_hashes: list[int] = []
    for digest, items in sorted(groups.items(), key=lambda kv: -len(kv[1][0][2])):
        path, raw, norm = items[0]
        body_text = body(raw)
        toks = list(tokens_from_text(norm))
        total_chars += len(norm)
        total_tokens += len(toks)
        all_token_texts.extend(t.text for t in toks)
        all_hashes.extend(t.hash for t in toks)
        docs.append(
            {
                "digest": digest,
                "file": str(path.relative_to(DOCS)),
                "duplicates": [str(p.relative_to(DOCS)) for p, _, _ in items[1:]],
                "chars": len(norm),
                "tokens": len(toks),
                "zwnj": norm.count("\u200c"),
                "mi_zwnj": norm.count("می\u200c"),
                "mi_space": norm.count("می "),
                "h2": len(re.findall(r"^##\s", body_text, re.MULTILINE)),
                "arabic_yeh": norm.count("\u064a"),
                "arabic_kaf": norm.count("\u0643"),
                "lam_alef_bad_eslam": norm.count("اسالم"),
                "lam_alef_ok_eslam": norm.count("اسلام"),
                "persian_digits": sum(norm.count(chr(c)) for c in range(0x06F0, 0x06FA)),
                "ascii_digits": sum(norm.count(chr(c)) for c in range(0x30, 0x3A)),
                "first_heading": next(
                    (ln.strip() for ln in body_text.splitlines() if ln.startswith("#")), ""
                ),
            }
        )

    stats = {
        "files": len(files),
        "unique_documents": len(docs),
        "total_chars": total_chars,
        "total_tokens": total_tokens,
        "unique_token_texts": len(set(all_token_texts)),
        "unique_hashes": len(set(all_hashes)),
        "hash_collisions": len(set(all_token_texts)) - len(set(all_hashes)),
        "zwnj_total": sum(d["zwnj"] for d in docs),
        "mi_zwnj_total": sum(d["mi_zwnj"] for d in docs),
        "mi_space_total": sum(d["mi_space"] for d in docs),
        "documents": docs,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"files={stats['files']} unique={stats['unique_documents']} "
        f"chars={stats['total_chars']} tokens={stats['total_tokens']} "
        f"unique_tokens={stats['unique_token_texts']} collisions={stats['hash_collisions']}"
    )
    print(
        f"ZWNJ={stats['zwnj_total']} mi+ZWNJ={stats['mi_zwnj_total']} "
        f"mi+space={stats['mi_space_total']}"
    )
    for d in docs:
        print(
            f"{d['digest']} chars={d['chars']:6d} tok={d['tokens']:6d} "
            f"zwnj={d['zwnj']:4d} h2={d['h2']:3d} dup={len(d['duplicates'])} "
            f"| {d['file']} | {d['first_heading'][:60]}"
        )
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
