"""Corpus-level statistics for the HW-PersianNorm profile.

Run after extract_corpus.py:

    uv run python hardware/python/analyze_corpus.py

The output is intentionally JSON-friendly so it can be pasted into the
thesis's evaluation chapter.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from hw_profile import tokens_from_text

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "corpus.jsonl"
OUT = ROOT / "data" / "corpus_token_stats.json"


def main() -> int:
    if not CORPUS.exists():
        raise SystemExit(f"missing {CORPUS}; run extract_corpus.py first")

    per_doc = []
    all_tokens: list[str] = []
    all_hashes: list[int] = []
    lengths: Counter[int] = Counter()

    for line in CORPUS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        toks = list(tokens_from_text(rec["text"]))
        texts = [t.text for t in toks]
        hashes = [t.hash for t in toks]
        all_tokens.extend(texts)
        all_hashes.extend(hashes)
        lengths.update(t.length for t in toks)
        per_doc.append(
            {
                "doc": rec["doc"],
                "chars": len(rec["text"]),
                "tokens": len(toks),
                "unique_hashes": len(set(hashes)),
                "zwnj_tokens": sum("\u200c" in t for t in texts),
                "numeric_tokens": sum(t.is_number for t in toks),
                "latin_tokens": sum(any("a" <= c.lower() <= "z" for c in t) for t in texts),
                "max_len": max((t.length for t in toks), default=0),
            }
        )

    freq = Counter(all_tokens)
    unique_texts = len(freq)
    unique_hashes = len(set(all_hashes))
    # A collision means two *distinct* token texts share one hash.
    collisions = unique_texts - unique_hashes
    repeated_occurrences = len(all_tokens) - unique_texts

    stats = {
        "documents": len(per_doc),
        "chars": sum(d["chars"] for d in per_doc),
        "tokens": len(all_tokens),
        "unique_token_texts": unique_texts,
        "unique_hashes": unique_hashes,
        "hash_collisions": collisions,
        "repeated_occurrences": repeated_occurrences,
        "mean_token_len": round(sum(k * v for k, v in lengths.items()) / max(1, len(all_tokens)), 3),
        "max_token_len": max(lengths) if lengths else 0,
        "length_histogram": dict(sorted(lengths.items())),
        "top_tokens": freq.most_common(25),
        "longest_tokens": sorted(freq, key=len, reverse=True)[:15],
        "per_doc": per_doc,
        "artifacts": {},
    }

    # Count the known PDF text-layer lam-alef artifact on the raw text.
    raw = "\n".join(json.loads(l)["text"] for l in CORPUS.read_text(encoding="utf-8").splitlines() if l.strip())
    for bad, good in (
        ("اسالم", "اسلام"),
        ("اخالق", "اخلاق"),
        ("اطالعات", "اطلاعات"),
        ("خالصه", "خلاصه"),
        ("مطالعه", "مطالعه"),
    ):
        stats["artifacts"][f"{bad} -> {good}"] = {
            "bad_count": raw.count(bad),
            "good_count": raw.count(good),
        }

    OUT.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"documents={stats['documents']} chars={stats['chars']} tokens={stats['tokens']}")
    print(
        f"unique_texts={unique_texts} unique_hashes={unique_hashes} "
        f"collisions={collisions} repeated={repeated_occurrences} "
        f"mean_len={stats['mean_token_len']} max_len={stats['max_token_len']}"
    )
    print("top tokens:", ", ".join(f"{t}({n})" for t, n in freq.most_common(15)))
    print("longest:", ", ".join(stats["longest_tokens"][:8]))
    print("artifacts:", json.dumps(stats["artifacts"], ensure_ascii=False))
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
