"""Build the evaluation-only corpus for the extended gold set (A1).

Two sources, copied into ``evaluation/dataset/eval_corpus/``:

1. The nine *hierarchical* regulation documents (outside the app) that
   ``gold_qa.jsonl`` was authored against.  They are copied verbatim, so the
   original 62 questions keep resolving 100% without touching the app corpus.
2. The fourteen project documents that had no hierarchical twin.  Their
   evaluation copies get an H1 title and (where needed) article/note headings,
   so node-level relevance is possible.

NOTHING in ``KNTU-Agentic-RAG-Chatbot-main/backend/uploaded_docs/corpus`` is
modified: the app keeps using its own files.

Run:
    python evaluation/dataset/build_eval_corpus.py
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import date
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = PROJECT.parent
CORPUS = PROJECT_ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend" / "uploaded_docs" / "corpus"
ORIGINAL = Path(
    r"D:\Thesis\فایل های آیدین\Sorting\Sorting\University_RAG_Dataset"
    r"\Processed Data\Hierarichal (Simple)\Hierarichal (Simple) (Cleaned)\Clean +s"
)
OUT = Path(__file__).resolve().parent / "eval_corpus"

FRONTMATTER = re.compile(r"\A(---\s*\n.*?\n---\s*\n)(.*)\Z", re.DOTALL)

ARTICLE = re.compile(
    r"^(?:[-*+]\s+)?(?:\*\*)?\s*ماده\s*([۰-۹0-9]+)\s*[\.\-:–—]?\s*(.*?)\s*(?:\*\*)?\s*$"
)
NOTE = re.compile(
    r"^(?:[-*+]\s+)?(?:\*\*)?\s*تبصره\s*([۰-۹0-9]+)?\s*[\.\-:–—]?\s*(.*?)\s*(?:\*\*)?\s*$"
)
H3_ARTICLE = re.compile(r"^###\s+ماده\s*([۰-۹0-9]+)\s*[\.\-:–—]?\s*(.*)$")
H2_ARTICLE = re.compile(r"^##\s+ماده\s*([۰-۹0-9]+)\s*[\.\-:–—]?\s*(.*)$")

ORIGINAL_NAMES = [
    "aeen_nameh_kahad.md",
    "dastoorolamal_emtehanat.md",
    "Dastour_Alamal_PhD.md",
    "elhaghiyeh_phd_pajouhesh_mehvar.md",
    "paziresh_esteedad_derakhshan.md",
    "shiveh_nameh_amoozesh.md",
    "shiveh_nameh_dastyar_amoozeshi.md",
    "taghir_reshteh_dakheli.md",
    "tashilat_shahed_isarghar.md",
]

# Documents that have a hierarchical twin above; they are NOT copied a second
# time under their numeric name (that would duplicate retrieval candidates).
HIERARCHICAL_TWINS = {
    "1_text": "taghir_reshteh_dakheli.md",
    "3_OCR": "Dastour_Alamal_PhD.md",
    "8_text": "shiveh_nameh_amoozesh.md",
    "6_text": "dastoorolamal_emtehanat.md",
    "2_OCR": "tashilat_shahed_isarghar.md",
    "9_text": "shiveh_nameh_dastyar_amoozeshi.md",
    "1_OCR": "paziresh_esteedad_derakhshan.md",
    "5_text": "elhaghiyeh_phd_pajouhesh_mehvar.md",
}

# Extra project documents that need eval-only structure.
TITLES = {
    "2_text": "برنامه درسی کارشناسی مهندسی برق",
    "3_text": "برنامه پیشنهادی دروس مشترک دوره کارشناسی مهندسی برق",
    "4_OCR": "شیوه نامه اجرایی دوره دکتری (Ph.D.)",
    "6_OCR": "شیوه نامه اجرایی آموزش در کلیه مقاطع",
    "7_OCR": "شیوه نامه حمایت از پروژه‌های عملی و تجربی",
    "7_text": "دستورالعمل اجرایی پروژه کارشناسی",
}

ARTICLE_DOCS = {"6_OCR", "4_OCR"}          # plain/bold article markers -> headings
NOTE_DOCS = {"6_OCR", "4_OCR"}


def split_front(text: str) -> tuple[str, str]:
    m = FRONTMATTER.match(text)
    return (m.group(1), m.group(2)) if m else ("", text)


def clean(rest: str) -> str:
    rest = rest.strip()
    rest = re.sub(r"^\*+\s*", "", rest)
    rest = re.sub(r"\s*\*+$", "", rest)
    return rest.strip()


def add_title(body: str, title: str) -> list[str]:
    lines = body.splitlines()
    # drop leading blank lines, keep everything else
    while lines and not lines[0].strip():
        lines.pop(0)
    return [f"# {title}", ""] + lines


def normalise_articles(body: str) -> list[str]:
    """Promote line-initial «ماده N» / «تبصره N» markers to H3/H4 headings."""
    out: list[str] = []
    for raw in body.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            out.append("")
            continue
        # existing H2/H3 article headings: normalise the title, keep the rest
        m = H3_ARTICLE.match(stripped) or H2_ARTICLE.match(stripped)
        if m:
            out.append(f"### ماده {m.group(1)}")
            rest = clean(m.group(2))
            if rest:
                out.append(rest)
            continue
        m = ARTICLE.match(stripped)
        if m:
            out.append(f"### ماده {m.group(1)}")
            rest = clean(m.group(2))
            if rest:
                out.append(rest)
            continue
        m = NOTE.match(stripped)
        if m:
            num = f" {m.group(1)}" if m.group(1) else ""
            out.append(f"#### تبصره{num}")
            rest = clean(m.group(2))
            if rest:
                out.append(rest)
            continue
        out.append(line)
    return out


def normalise_h2_articles(body: str) -> list[str]:
    out: list[str] = []
    for raw in body.splitlines():
        stripped = raw.strip()
        m = H2_ARTICLE.match(stripped)
        if m:
            out.append(f"## ماده {m.group(1)}")
            rest = clean(m.group(2))
            if rest:
                out.append(rest)
            continue
        out.append(raw.rstrip())
    return out


def add_flow_sections(body: str) -> list[str]:
    """Split the 5_OCR flowchart into three readable stages."""
    markers = {
        "* همانندجویی نسخه نهایی": "## مرحله ۱: همانندجویی و بررسی هم‌پوشانی",
        "* مراجعه دانشجو به آموزش دانشکده": "## مرحله ۲: هماهنگی و تشکیل جلسه دفاع",
        "* ثبت نمره درسیستم گلستان": "## مرحله ۳: ثبت نمره و دانش‌آموختگی",
    }
    out: list[str] = []
    for raw in body.splitlines():
        stripped = raw.strip()
        for prefix, heading in markers.items():
            if stripped.startswith(prefix):
                out.append(heading)
                out.append("")
                break
        out.append(raw.rstrip())
    return out


def add_table_sections(body: str) -> list[str]:
    """Give the two identical 7_text tables distinct section parents."""
    headings = [
        "## بخش اول: مقدمه و مواد ۱ و ۲",
        "## بخش دوم: ادامه ماده ۲ و مواد ۳ تا ۷",
    ]
    out: list[str] = []
    seen = 0
    for raw in body.splitlines():
        if raw.strip().startswith("| شماره و عنوان | شرح |") and seen < len(headings):
            out.append(headings[seen])
            out.append("")
            seen += 1
        out.append(raw.rstrip())
    return out


def build_one(stem: str, out_dir: Path) -> None:
    src = CORPUS / f"{stem}.md"
    text = src.read_text(encoding="utf-8")
    front, body = split_front(text)

    if stem in ARTICLE_DOCS:
        lines = normalise_articles(body)
    elif stem == "7_OCR":
        lines = normalise_h2_articles(body)
    elif stem == "5_OCR":
        lines = add_flow_sections(body)
    elif stem == "7_text":
        lines = add_table_sections(body)
    else:
        lines = body.splitlines()

    if stem in TITLES:
        lines = add_title("\n".join(lines), TITLES[stem])

    out = front + "\n".join(lines).strip() + "\n"
    (out_dir / f"{stem}.md").write_text(out, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--originals", default=str(ORIGINAL),
                    help="directory with the nine hierarchical source documents")
    ap.add_argument("--out", default=str(OUT), help="destination eval corpus directory")
    ap.add_argument("--skip-originals", action="store_true",
                    help="keep the already-copied nine originals (only rebuild the 14 derived docs)")
    args = ap.parse_args(argv)

    out_dir = Path(args.out)
    originals_dir = Path(args.originals)
    out_dir.mkdir(parents=True, exist_ok=True)

    copied = []
    if not args.skip_originals:
        # remove stale derived files (never touches the app corpus)
        for old in out_dir.glob("*.md"):
            old.unlink()
        for name in ORIGINAL_NAMES:
            src = originals_dir / name
            if not src.exists():
                raise SystemExit(f"missing original: {src}")
            shutil.copyfile(src, out_dir / name)
            copied.append(name)
    else:
        copied = [n for n in ORIGINAL_NAMES if (out_dir / n).exists()]

    numeric = sorted(
        p.stem for p in CORPUS.glob("*.md") if p.stem not in HIERARCHICAL_TWINS
    )
    for stem in numeric:
        build_one(stem, out_dir)

    manifest = {
        "dataset_version": "v1-extended-127",
        "frozen_at": date.today().isoformat(),
        "originals": copied,
        "hierarchical_twins": HIERARCHICAL_TWINS,
        "project_only": numeric,
        "total_documents": len(copied) + len(numeric),
        "app_corpus_touched": False,
        "source_app_corpus": str(CORPUS),
        "source_originals": str(originals_dir),
        "originals_note": "one-time import; rebuild with --skip-originals does not need this path",
    }

    def sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()

    files = {p.name: sha256(p) for p in sorted(out_dir.glob("*.md"))}
    combined = hashlib.sha256(
        "\n".join(f"{k}:{v}" for k, v in sorted(files.items())).encode("utf-8")
    ).hexdigest()
    manifest["files_sha256"] = files
    manifest["combined_sha256"] = combined
    (out_dir / "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
