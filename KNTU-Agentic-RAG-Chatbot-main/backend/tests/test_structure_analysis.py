"""Focused unit tests for the conservative legal-structure analyzer.

Scope: `services/ingestion_service.py` classification helpers and
`parse_structure_and_chunks` preview tree. No DB, no Gemini, no network, no
filesystem, no publishing. Run standalone:

    python -m backend.tests.test_structure_analysis
    # or, from the `backend/` directory:
    python tests/test_structure_analysis.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.ingestion_service import (  # noqa: E402
    _review_summary,
    classify_legal_heading,
    classify_legal_text_line,
    classify_legal_lettered_section,
    parse_structure_and_chunks,
)

# ---------------------------------------------------------------------------
# Classification unit tests
# ---------------------------------------------------------------------------

def test_article_persian_digits():
    assert classify_legal_text_line("ماده ۱: شرح ماده اول...")[0] == "article"

def test_article_ascii_digits():
    assert classify_legal_text_line("ماده 1: انگلیسی...")[0] == "article"

def test_article_bold_wrapper():
    kind, number, conf = classify_legal_text_line("**ماده ۲:** متن ماده دوم.")
    assert kind == "article"
    assert conf == "high"

def test_article_bold_no_space():
    assert classify_legal_text_line("**ماده ۳:** ت")[0] == "article"

def test_inline_cross_reference_not_article():
    # Must NOT classify — "ماده" appears mid-sentence.
    line = "در اجرای ماده ۲ قانون اهداف، وظایف و تشکیلات وزارت علوم"
    result = classify_legal_text_line(line)
    assert result is None

def test_inline_cross_reference_with_leading_word():
    assert classify_legal_text_line("مطابق ماده ۵ مقرر شد امروز…") is None

def test_unnumbered_note_is_low():
    kind, number, conf = classify_legal_text_line("تبصره: در صورت نیاز…")
    assert kind == "note"
    assert conf == "low"

def test_numbered_note_is_high():
    kind, number, conf = classify_legal_text_line("تبصره ۲: شرح تبصره دوم")
    assert kind == "note"
    assert conf == "high"

def test_ordinary_body_text_is_none():
    assert classify_legal_text_line("گزارش عملکرد سال ۱۴۰۳ به شرح زیر است.") is None

def test_with_leading_bullet_not_classified():
    # A `۱.` or `-` bullet prefix is body text formatting, not a legal marker.
    assert classify_legal_text_line("۱. متن اولین بند فهرست") is None

def test_numbering_not_required_to_be_sequential():
    # Out-of-order / repeated numbers must still classify; sequence warnings
    # belong to a separate layer.
    assert classify_legal_text_line("ماده ۷: ...")[0] == "article"
    assert classify_legal_text_line("ماده ۳: ...")[0] == "article"
    assert classify_legal_text_line("ماده ۳: ... again")[0] == "article"

def test_lettered_section_supported_shape():
    letter, rest = classify_legal_lettered_section("الف- دوره کارشناسی (پیوسته و ناپیوسته)")
    assert letter == "الف"

def test_lettered_section_bold():
    letter, rest = classify_legal_lettered_section("**ب- دوره کارشناسی ارشد ناپیوسته**")
    assert letter == "ب"

def test_lettered_section_plain_letter_only_not_classified():
    # A standalone «الف» isn't enough evidence.
    assert classify_legal_lettered_section("الف") is None

def test_heading_premature_stopword_not_article():
    # A heading starting with unrelated text is not an article.
    kind, _, _ = classify_legal_heading("هیئت رئیسه ماده ۴")
    assert kind is None

def test_documented_heading_path_still_works():
    kind, number, conf = classify_legal_heading("ماده ۴")
    assert kind == "article" and conf == "high"

# ---------------------------------------------------------------------------
# Tree fixture — parent/child positions asserted explicitly.
# Sample mimics the actual converted-Markdown shape from `job_3/raw.md`.
# ---------------------------------------------------------------------------

SAMPLE_MD = """# آیین‌نامه نمونه

### مقدمه

در اجرای بند ۵ بخش ج از ماده ۲ قانون اهداف، مصوبات زیر ابلاغ می‌شود:

تعاریف: به منظور رعایت اختصار، واژه‌های زیر به کار می‌رود:
**وزارت:** وزارت علوم، تحقیقات و فناوری؛

---

**ماده ۱:** برگزیدگان علمی حائز شرایط زیر معرفی می‌شوند.

#### الف - دوره کارشناسی (پیوسته و ناپیوسته)
۱. دارندگان نشان طلا با معرفی مراجع ذی‌ربط؛

#### ب - دوره کارشناسی ارشد ناپیوسته
۱. برگزیدگان رتبه‌های اول تا پانزدهم مرحله نهایی؛

---

**ماده ۲:** سازمان سنجش موظف است حداکثر معادل ۱۰ درصد ظرفیت را اختصاص دهد.

**ماده 3:** آزمون سراسری برای سال تحصیلی ۱۴۰۴ به بعد است.

**تبصره ۱:** منظور از برگزیده، رتبه‌های برتر المپیادهای علمی است.

page 3

بسمه تعالی

جمهوری اسلامی ایران

وزارت علوم، تحقیقات و فناوری

تاریخ: ۱۳۹۳/۰۵/۰۵

شماره: ۲۶/۷۷۸۹۷

**ماده ۴:** افراد مشمول مجازند حداکثر تا یک سال از تسهیلات بهره‌مند شوند.

**ماده ۵:** این آیین‌نامه مشتمل بر یک مقدمه و پنج ماده است.
"""


def test_expected_tree_shape():
    tree = parse_structure_and_chunks(SAMPLE_MD, doc_id="t")
    root = tree["tree"]

    summary = tree["summary"]
    assert summary["articles_count"] == 5, f"articles={summary['articles_count']}"
    assert summary["notes_count"] == 1

    # Article structures
    art_nodes = {}
    def walk(node, parent, out):
        for ch in node.get("children", []):
            out[id(ch)] = (parent, ch)
            walk(ch, ch, out)
    flat = {}
    walk(root, root, flat)

    # Article 2 exists and carries a distinct parent from preamble
    arts = [(p, n) for p, n in flat.values() if n.get("legal_type") == "article"]
    assert len(arts) == 5

    by_number = {}
    for p, n in arts:
        by_number[n["legal_number"]] = (p, n)

    # Article 1 exists
    assert "۱" in by_number or "1" in by_number
    # Article 4 uses ASCII digit
    assert "3" in by_number
    # Article 4 and 5 exist
    assert "۴" in by_number
    assert "۵" in by_number

    m1_parent, m1 = by_number["۱"]
    # ماده ۱ nests under the document-title node (H1 child of the virtual
    # root), NOT under the preamble heading.
    assert m1_parent["id"] != tree["tree"]["children"][0]["children"][0]["id"]
    assert m1_parent["depth"] == 1  # document-title level

    # الف/ب sections under ماده ۱ (children of the article, not of preamble)
    m1_children = m1["children"]
    letter_titles = [c["title"] for c in m1_children if "الف" in c["title"] or "ب" in c["title"]]
    assert len(letter_titles) == 2, f"got {len(letter_titles)}={letter_titles}"
    assert any("الف" in t for t in letter_titles)
    assert any("ب" in t for t in letter_titles)

    # Lettered sections exist only under article 1, not duplicated elsewhere
    for parent, n in flat.values():
        if n.get("legal_type") == "lettered_section":
            assert parent.get("legal_type") == "article", (
                f"lettered section «{n['title']}» parented under non-article"
            )


def test_no_second_copy_of_content():
    """Cross-reference line in the preamble is preserved exactly once.
    Text-marker articles keep the whole source line in the node TITLE
    (single documented copy — no duplication into content)."""
    tree = parse_structure_and_chunks(SAMPLE_MD, doc_id="t")
    root = tree["tree"]
    contents, titles = [], []
    def walk(n):
        if n.get("content"):
            contents.append(n["content"])
        titles.append(n["title"])
        for c in n.get("children", []):
            walk(c)
    walk(root)

    joined_content = "\n".join(contents)
    joined_titles = "\n".join(titles)
    # Cross-reference text appears once (inside preamble content).
    assert joined_content.count("بند ۵ بخش ج از ماده ۲") == 1
    # Marker-line article sentence appears exactly once, in the title only.
    assert joined_titles.count("سازمان سنجش موظف است حداکثر معادل ۱۰ درصد") == 1
    assert joined_content.count("سازمان سنجش موظف است حداکثر معادل ۱۰ درصد") == 0


def test_source_order_preserved():
    """Order of article nodes follows the source, and repeated letterhead
    content does not reorder anything."""
    tree = parse_structure_and_chunks(SAMPLE_MD, doc_id="t")
    root = tree["tree"]
    numbers = []
    def walk(n):
        if n.get("legal_type") == "article":
            numbers.append(n["legal_number"])
        for c in n.get("children", []):
            walk(c)
    walk(root)
    assert numbers == ["۱", "۲", "3", "۴", "۵"]


def test_coverage_of_nonempty_lines():
    """Every non-empty content line lands in exactly one node's content (the
    strongest coverage invariant supported without raw-line retention)."""
    tree = parse_structure_and_chunks(SAMPLE_MD, doc_id="t")
    summary = tree["summary"]
    assert summary["text_coverage_ok"], f"warnings={summary['warnings']}"


def test_warnings_carry_locations():
    tree = parse_structure_and_chunks(SAMPLE_MD, doc_id="t")
    root = tree["tree"]
    all_warnings = []
    def walk(n, ):
        for w in n.get("warnings", []):
            all_warnings.append(w)
        for c in n.get("children", []):
            walk(c)
    walk(root)
    all_warnings.extend(tree["summary"]["warnings"])

    uncertain = [w for w in all_warnings if w.get("type") == "legal_type_uncertain"]
    if uncertain:
        assert all("line" in w for w in uncertain)


def test_repeated_numbers_only_warn_not_reclassify():
    md = "# سند\n\n**ماده ۲:** الف\n\n**ماده ۲:** ب\n"
    tree = parse_structure_and_chunks(md, doc_id="t")
    summary = tree["summary"]
    assert summary["articles_count"] == 2  # both classified, not deduped/rejected


def test_inline_cross_reference_makes_no_article_node():
    md = "# سند\n\nمتن طولانی که به ماده ۳ قانون قبلی اشاره می‌کند و ادامه دارد.\n"
    tree = parse_structure_and_chunks(md, doc_id="t")
    summary = tree["summary"]
    assert summary["articles_count"] == 0


def test_no_heading_path_still_clears_coverage():
    md = "# سند\n\nخلاصه: این سند با موفقیت بارگذاری شد.\n"
    tree = parse_structure_and_chunks(md, doc_id="t")
    assert tree["summary"]["text_coverage_ok"]


def test_consecutive_notes_are_siblings():
    """تبصره‌های پیاپی زیر یک ماده باید هم‌سطح باشند، نه زنجیره‌ای تو در تو."""
    md = (
        "## ماده ۸. شرایط حذف پزشکی\n\n"
        "متن ماده هشت.\n\n"
        "**تبصره:** یک\n\n"
        "**تبصره ۱:** دو\n\n"
        "**تبصره ۲:** سه\n"
    )
    tree = parse_structure_and_chunks(md, doc_id="t")
    summary = tree["summary"]
    assert summary["articles_count"] == 1
    assert summary["notes_count"] == 3

    root = tree["tree"]
    article = next(n for n in root["children"] if n.get("is_article"))
    notes = [c for c in article["children"] if c.get("is_note")]
    assert len(notes) == 3, f"expected 3 sibling notes, got {len(notes)}"
    assert all(n["depth"] == article["depth"] + 1 for n in notes)
    # No note may be a child of another note.
    assert all(not any(c.get("is_note") for c in n["children"]) for n in notes)
    # A note's breadcrumb must not include any *previous* note's title.
    assert notes[1]["title"] not in notes[2]["breadcrumb"]
    assert notes[0]["title"] not in notes[2]["breadcrumb"]


def test_notes_under_lettered_clause_are_siblings():
    """تبصره‌های زیر یک بند باید هم‌سطح همان بند باشند، نه تو در تو."""
    md = (
        "## ماده ۲. شرایط عمومی\n\n"
        "**الف- بند اول**\n\nمتن بند.\n\n"
        "**تبصره:** توضیح.\n\n"
        "**تبصره ۲:** توضیح دوم.\n"
    )
    tree = parse_structure_and_chunks(md, doc_id="t")
    root = tree["tree"]
    article = next(n for n in root["children"] if n.get("is_article"))
    clause = next(n for n in article["children"] if n.get("legal_type") == "lettered_section")
    notes = [c for c in clause["children"] if c.get("is_note")]
    assert len(notes) == 2
    assert all(n["depth"] == clause["depth"] + 1 for n in notes)
    assert notes[0]["title"] not in notes[1]["breadcrumb"]


def _table_block(rows: int = 40) -> str:
    header = "| نیمسال | نام درس | واحد |"
    sep = "| :--- | :--- | :--- |"
    body = [
        f"| نیمسال {i} | درس شماره {i} با نام نسبتاً طولانی برای پر کردن حجم | {i} |"
        for i in range(1, rows + 1)
    ]
    return "\n".join([header, sep] + body)


def _table_markdown(rows: int = 40) -> str:
    return "## جدول دروس پیشنهادی\n\n" + _table_block(rows) + "\n"


def _table_node(preview):
    """Return the first-class Table node under the first heading."""
    heading = preview["tree"]["children"][0]
    return next(c for c in heading["children"] if c["type"] == "Table")


def test_preview_table_becomes_its_own_node():
    md = "## ماده ۱. جدول شهریه\n\nمتن ماده.\n\n" + _table_block(3) + "\n"
    preview = parse_structure_and_chunks(md, doc_id="t")
    article = preview["tree"]["children"][0]

    table = _table_node(preview)
    assert table["depth"] == article["depth"] + 1
    assert table["title"].startswith("جدول:")
    assert table["breadcrumb"].endswith(table["title"])
    # The table no longer lives inside the article's text.
    assert "|" not in article["content"]
    assert "متن ماده." in article["content"]
    assert preview["summary"]["text_coverage_ok"] is True


def test_preview_table_is_split_by_rows_with_header_repeated():
    """جدول بزرگ باید بین سطرها شکسته شود، نه از وسط سلول."""
    md = _table_markdown(40)
    preview = parse_structure_and_chunks(md, doc_id="t")
    table = _table_node(preview)
    assert table["chunks"], "table node must have chunks"

    parts = table["chunks"]
    assert len(parts) > 1, "40-row table must be split"
    for chunk in parts:
        first_line = chunk["text"].splitlines()[0]
        assert first_line.startswith("|"), f"part must start with header: {first_line!r}"
        assert "نیمسال" in first_line
        assert chunk["rule"] == "table"
        # A part must never begin in the middle of a cell.
        assert not first_line.startswith("درس شماره")
    assert [c["part"] for c in parts] == list(range(1, len(parts) + 1))
    assert all(c["total_parts"] == len(parts) for c in parts)


def test_preview_small_table_is_a_single_chunk():
    md = (
        "## جدول کوچک\n\n"
        "| نام | مقدار |\n| --- | --- |\n| الف | ۱ |\n"
    )
    preview = parse_structure_and_chunks(md, doc_id="t")
    table = _table_node(preview)
    assert len(table["chunks"]) == 1
    assert table["chunks"][0]["rule"] == "table"
    assert "الف" in table["chunks"][0]["text"]


def test_preview_reports_tables_count():
    md = _table_markdown(3)
    preview = parse_structure_and_chunks(md, doc_id="t")
    assert preview["summary"]["tables_count"] == 1


def test_preview_table_payload_exposes_columns_and_rows():
    md = (
        "## جدول شهریه\n\n"
        "| نام | مقدار |\n| --- | --- |\n| الف | ۱ |\n| ب | |\n"
    )
    preview = parse_structure_and_chunks(md, doc_id="t")
    table = _table_node(preview)

    assert table["is_table"] is True
    assert table["table"]["headers"] == ["نام", "مقدار"]
    assert table["table"]["rows"] == [["الف", "۱"], ["ب", ""]]
    assert table["table"]["column_count"] == 2
    assert table["table"]["row_count"] == 2


def test_preview_table_payload_keeps_escaped_pipe_inside_a_cell():
    md = (
        "## جدول\n\n"
        "| نام | توضیح |\n| --- | --- |\n| الف | یک \\| دو |\n"
    )
    preview = parse_structure_and_chunks(md, doc_id="t")
    table = _table_node(preview)
    assert table["table"]["rows"] == [["الف", "یک \\| دو"]]


def test_review_summary_counts_tables_as_reviewable_items():
    md = _table_markdown(3)
    preview = parse_structure_and_chunks(md, doc_id="t")
    summary = _review_summary(preview)

    assert summary["tables_total"] == 1
    assert summary["tables_pending"] == 1
    assert summary["tables_approved"] == 0
    assert summary["pending"] >= 1

    _table_node(preview)["review_approved"] = True
    approved = _review_summary(preview)
    assert approved["tables_approved"] == 1
    assert approved["tables_pending"] == 0


def test_table_without_article_parent_is_still_a_review_item():
    # A table directly under a generic heading is not covered by any
    # ماده/تبصره approval, so it must be counted on its own.
    md = "## پیوست\n\n" + _table_block(2) + "\n"
    preview = parse_structure_and_chunks(md, doc_id="t")
    summary = _review_summary(preview)
    assert summary["tables_total"] == 1
    assert summary["total"] == 1



def test_preview_prose_after_table_stays_with_the_article():
    """متنِ بعد از جدول نباید در گره جدول بیفتد."""
    md = _table_markdown(30) + "\nتهیه و تنظیم: معاونت آموزشی\n"
    preview = parse_structure_and_chunks(md, doc_id="t")
    article = preview["tree"]["children"][0]
    table = _table_node(preview)

    assert all(c["rule"] == "table" for c in table["chunks"])
    assert "تهیه و تنظیم" in article["content"]
    assert all("تهیه و تنظیم" not in c["text"] for c in table["chunks"])
    assert any("تهیه و تنظیم" in c["text"] for c in article["chunks"])


def test_preview_oversized_prose_splits_on_lines_not_characters():
    lines = [f"خط شماره {i} با چند کلمه توضیح برای پر کردن حجم" for i in range(120)]
    md = "## ماده ۱. متن بلند\n\n" + "\n".join(lines) + "\n"
    preview = parse_structure_and_chunks(md, doc_id="t")
    node = preview["tree"]["children"][0]
    assert len(node["chunks"]) > 1
    for chunk in node["chunks"]:
        for line in chunk["text"].splitlines():
            if line.startswith("خط شماره"):
                assert line.rstrip(".") in lines or line.endswith("..."), line


def main():
    import traceback
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in tests:
        try:
            fn()
            passed += 1
            print(f"PASS {fn.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL {fn.__name__}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {len(tests)} total")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
