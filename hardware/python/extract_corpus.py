"""Extract the Persian regulation corpus from the text-based PDFs.

FALLBACK / STRESS-TEST ONLY.  The project's converted corpus is the Gemini
Markdown stored in ``KNTU-Agentic-RAG-Chatbot-main/backend/uploaded_docs``
(see ``inventory_project_corpus.py`` and ``analyze_markdown_corpus.py``).
The PDF text layer is used here only to get a larger, noisier input for
throughput and robustness tests.  It contains a known lam-alef extraction
artefact ("اسالم" instead of "اسلام"), so do not use this output for
semantic or retrieval-quality evaluation.

This is the *only* stage that needs a PDF library.  Everything downstream
(the hardware profile, the golden model, the RTL tests) works on UTF-8 text.

Outputs
-------
data/corpus.jsonl       one JSON object per document: {doc, pages, text}
data/corpus_stats.json  character-level statistics used to design the
                        hardware normalisation LUT.

Usage
-----
    uv run --python 3.12 --with pymupdf python hardware/python/extract_corpus.py
"""

from __future__ import annotations

import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path

try:
    import pymupdf  # type: ignore
except ImportError:  # older PyMuPDF exposes the fitz alias
    import fitz as pymupdf  # type: ignore


ROOT = Path(__file__).resolve().parents[2]
PDF_DIR = ROOT / "final_database" / "Text_based"
OUT_DIR = ROOT / "hardware" / "data"

# Code points that matter for the hardware profile.  Names are included so the
# RTL LUT can be reviewed without a Unicode table open.
WATCHED = {
    0x064A: "ARABIC LETTER YEH",
    0x06CC: "ARABIC LETTER FARSI YEH",
    0x0643: "ARABIC LETTER KAF",
    0x06A9: "ARABIC LETTER KEHEH",
    0x0629: "ARABIC LETTER TEH MARBUTA",
    0x0647: "ARABIC LETTER HEH",
    0x0625: "ARABIC LETTER ALEF WITH HAMZA BELOW",
    0x0623: "ARABIC LETTER ALEF WITH HAMZA ABOVE",
    0x0671: "ARABIC LETTER ALEF WASLA",
    0x0627: "ARABIC LETTER ALEF",
    0x0640: "ARABIC TATWEEL",
    0x200C: "ZERO WIDTH NON-JOINER",
    0x200D: "ZERO WIDTH JOINER",
    0x00A0: "NO-BREAK SPACE",
    0x066B: "ARABIC DECIMAL SEPARATOR",
    0x066C: "ARABIC THOUSANDS SEPARATOR",
    0x060C: "ARABIC COMMA",
    0x061B: "ARABIC SEMICOLON",
    0x061F: "ARABIC QUESTION MARK",
    0x06F0: "EXTENDED ARABIC-INDIC DIGIT ZERO",
    0x0660: "ARABIC-INDIC DIGIT ZERO",
}


def is_diacritic(cp: int) -> bool:
    return (
        0x0610 <= cp <= 0x061A
        or 0x064B <= cp <= 0x065F
        or cp == 0x0670
        or 0x06D6 <= cp <= 0x06ED
    )


def main() -> int:
    if not PDF_DIR.is_dir():
        print(f"missing PDF directory: {PDF_DIR}", file=sys.stderr)
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(PDF_DIR.glob("*.pdf"))
    if not pdfs:
        print(f"no PDFs in {PDF_DIR}", file=sys.stderr)
        return 1

    docs: list[dict] = []
    for pdf_path in pdfs:
        with pymupdf.open(pdf_path) as doc:
            pages = [page.get_text("text") for page in doc]
            text = "\n\n".join(pages).strip()
            docs.append(
                {
                    "doc": pdf_path.stem,
                    "pages": doc.page_count,
                    "chars": len(text),
                    "text": text,
                }
            )
        print(f"{pdf_path.name:20s} pages={docs[-1]['pages']:3d} chars={len(text):7d}")

    with (OUT_DIR / "corpus.jsonl").open("w", encoding="utf-8") as fh:
        for rec in docs:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    all_text = "\n".join(rec["text"] for rec in docs)
    counter = Counter(all_text)
    total = len(all_text)

    watched = {}
    for cp, name in WATCHED.items():
        watched[f"U+{cp:04X}"] = {
            "name": name,
            "count": counter.get(chr(cp), 0),
            "per_10k": round(1000.0 * counter.get(chr(cp), 0) / total, 2),
        }

    diacritic_count = sum(n for ch, n in counter.items() if is_diacritic(ord(ch)))
    arabic_indic = sum(counter.get(chr(c), 0) for c in range(0x0660, 0x066A))
    persian_digits = sum(counter.get(chr(c), 0) for c in range(0x06F0, 0x06FA))
    ascii_digits = sum(counter.get(chr(c), 0) for c in range(ord("0"), ord("9") + 1))

    # Script census: Persian/Arabic block vs Latin vs everything else.
    blocks = Counter()
    for ch, n in counter.items():
        cp = ord(ch)
        if 0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F or 0xFB50 <= cp <= 0xFDFF:
            blocks["arabic_block"] += n
        elif 0x0041 <= cp <= 0x005A or 0x0061 <= cp <= 0x007A:
            blocks["latin"] += n
        elif 0x0030 <= cp <= 0x0039:
            blocks["ascii_digit"] += n
        elif cp in (0x000A, 0x000D, 0x0020, 0x0009):
            blocks["whitespace"] += n
        else:
            blocks["other"] += n

    top = [
        {
            "cp": f"U+{ord(ch):04X}",
            "name": unicodedata.name(ch, "?"),
            "count": n,
            "per_10k": round(1000.0 * n / total, 2),
        }
        for ch, n in counter.most_common(60)
    ]

    stats = {
        "documents": len(docs),
        "total_chars": total,
        "unique_code_points": len(counter),
        "watched": watched,
        "diacritics_total": diacritic_count,
        "arabic_indic_digits": arabic_indic,
        "persian_digits": persian_digits,
        "ascii_digits": ascii_digits,
        "blocks": dict(blocks),
        "top_code_points": top,
    }
    (OUT_DIR / "corpus_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("\n--- ASCII summary ---")
    print(f"documents={len(docs)} chars={total} unique_cp={len(counter)}")
    print(f"diacritics={diacritic_count} arabic_indic_digits={arabic_indic} "
          f"persian_digits={persian_digits} ascii_digits={ascii_digits}")
    for key, val in watched.items():
        print(f"{key} {val['name'][:38]:38s} {val['count']:7d} ({val['per_10k']:.2f}/10k)")
    print(f"blocks={dict(blocks)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
