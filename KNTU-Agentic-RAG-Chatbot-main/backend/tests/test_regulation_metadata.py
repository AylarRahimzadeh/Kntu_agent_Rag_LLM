"""Focused tests for regulation metadata extraction and front-matter helpers.

Run standalone (no DB, no network):

    backend\\.venv\\Scripts\\python.exe -m tests.test_regulation_metadata
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import regulation_metadata as rm  # noqa: E402

EXAM_MD = """بسمه تعالی

تاسیس ۱۳۰۷
دانشگاه صنعتی خواجه نصیرالدین طوسی
خدمات آموزشی دانشگاه
دستورالعمل اجرایی امتحانات مقطع کارشناسی
صفحه ۱ از ۴

---

## ماده ۱. هدف

متن ماده.

## ماده ۲. شرایط

متن.

این دستورالعمل در ۱۰ ماده و ۸ تبصره در جلسه شورای آموزشی دانشگاه به شماره
۱۴۱/۹۲-۳۷۳ مورخ ۱۳۹۲/۱۰/۰۹ به تصویب رسید و از تاریخ ابلاغ لازم الاجرا است.
"""

ADDENDUM_MD = """# الحاقیه دستورالعمل اجرایی دوره‌ی دکتری (Ph.D.) (پژوهش محور)

این دستورالعمل بصورت الحاقیه به دستورالعمل اجرایی دوره دکترای آموزشی-پژوهشی
مصوب تاریخ ۱۳۹۳/۱۱/۲۱ شورای دانشگاه پیوست می‌گردد.

این الحاقیه که در جلسه مورخه ۱۳۹۴/۲/۱ شورای دانشگاه به تصویب نهایی رسید،
پیوست دستورالعمل اجرایی دوره دکترای آموزشی-پژوهشی مصوب مورخه ۱۳۹۳/۱۱/۲۱
شورای دانشگاه می‌باشد.
"""


def test_exam_regulation_extraction():
    result = rm.extract_candidates(EXAM_MD, "6_text.pdf")
    suggested = result["suggested"]
    assert suggested["regulation_year"] == 1392, suggested
    assert suggested["approval_date"] == "1392/10/09"
    assert "امتحانات" in suggested["regulation_title"]
    assert suggested["issued_by"] == "شورای آموزشی دانشگاه"
    # The founding year must never be treated as the regulation year.
    assert suggested["regulation_year"] != 1307


def test_addendum_prefers_its_own_final_approval():
    result = rm.extract_candidates(ADDENDUM_MD, "6_text.pdf")
    suggested = result["suggested"]
    assert suggested["regulation_year"] == 1394, suggested
    assert suggested["approval_date"] == "1394/02/01"
    # Both dates remain available as candidates for the officer to choose.
    dates = {c["date"] for c in result["date_candidates"]}
    assert {"1393/11/21", "1394/02/01"}.issubset(dates), dates


def test_entry_year_is_not_a_regulation_year():
    md = "برنامه پیشنهادی دروس مشترک دوره کارشناسی مهندسی برق ورودی 1400 و..."
    result = rm.extract_candidates(md, "4_text.pdf")
    assert result["suggested"]["regulation_year"] is None


def test_frontmatter_roundtrip_preserves_body():
    metadata = {
        "regulation_title": "دستورالعمل اجرایی امتحانات مقطع کارشناسی",
        "regulation_year": 1392,
        "approval_date": "1392/10/09",
        "issued_by": "شورای آموزشی دانشگاه",
        "is_current": True,
    }
    markdown = rm.upsert_frontmatter(EXAM_MD, metadata)
    assert markdown.startswith("---\n")
    parsed = rm.parse_frontmatter(markdown)
    assert parsed["regulation_year"] == 1392
    assert parsed["approval_date"] == "1392/10/09"
    assert parsed["is_current"] is True
    _meta, body = rm.split_frontmatter(markdown)
    assert body.strip() == EXAM_MD.strip()

    # Re-writing must replace, not duplicate, the block.
    rewritten = rm.upsert_frontmatter(
        markdown,
        {**metadata, "regulation_year": 1395, "approval_date": "1395/01/02"},
    )
    assert rewritten.count("regulation_year:") == 1
    assert rm.parse_frontmatter(rewritten)["regulation_year"] == 1395


def test_date_drives_year_and_validation():
    data = rm.validate_metadata(
        {"regulation_title": "آیین‌نامه تست", "approval_date": "۱۳۹۳/۴/۲۵"}
    )
    assert data["regulation_year"] == 1393
    assert data["approval_date"] == "1393/04/25"

    try:
        rm.validate_metadata({"regulation_year": 1200})
    except Exception as exc:  # HTTPException
        assert "سال" in getattr(exc, "detail", "")
    else:
        raise AssertionError("invalid year must be rejected")

    try:
        rm.validate_metadata({"approval_date": "not-a-date"})
    except Exception as exc:  # HTTPException
        assert "تاریخ" in getattr(exc, "detail", "")
    else:
        raise AssertionError("invalid date must be rejected")


def test_warning_is_advisory_not_blocking():
    assert rm.metadata_warning({"regulation_year": None}, False) is not None
    assert "تأیید نشده" in rm.metadata_warning({"regulation_year": 1392}, False)
    assert rm.metadata_warning({"regulation_year": 1392}, True) is None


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
