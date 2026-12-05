# Provenance and Ingestion Characterization (Phase 15.4 / Phase 8.1)

**Context:** KNTU Educational Regulations Corpus & Ingestion Architecture  
**Author:** Thesis Author & AI Coding Agent  
**Acceptance Source:** `thesis_hardening_roadmap (1).md` § 15.4 and § 8.1

---

## 1. Description of Ingestion Pipeline (Phase 8.1 / 15.4 Wording Rule)

> **Defensible Thesis Wording:**  
> *The corpus ingestion pipeline is a **semi-automated, human-in-the-loop workflow**. PDF documents undergo deterministic conversion to Markdown, followed by a mandatory education officer review of the extracted hierarchical tree (articles, subsections, and notes/تبصره) and chunking decisions prior to permanent vector indexing.*

The claim of an fully autonomous "end-to-end blackbox ingestion" is rescoped to accurately reflect the reality of Iranian university legal regulations: legal structure must be verified by a domain expert to guarantee zero hallucinated article boundaries and accurate breadcrumb attribution.

---

## 2. Ingestion Artifacts & Audit Trail

The Regulation Ingestion Wizard (`Phase 14`) stores three immutable artifacts per document job on disk with SHA-256 hashes:
1. `original.pdf`: Exact uploaded binary document.
2. `raw.md`: Initial automatic conversion result.
3. `approved.md`: Officer-reviewed, verified Markdown with all notes (*tabsareh*) properly parented under their respective articles.

This guarantees a fully reproducible edit ratio:
$$\text{Edit Ratio} = \frac{\text{Changed Lines Between Raw and Approved}}{\text{Total Lines}}$$

---

## 3. Corpus Provenance Table (9 Seed Documents)

| ID | Document Title | Source Format | Converter Tool | Manual Fixes & Review | Officer Review Status |
|---|---|---|---|---|---|
| D01 | آیین‌نامه کارشناسی پیوسته ۱۴۰۳ | PDF | `pypdf` + regex normalizer | اصلاح سطح سرتیترهای فصل‌ها، اتصال تبصره‌ها به ماده والد | Verified (Seed) |
| D02 | شیوه‌نامه میهمانی و انتقال دانشجویان | PDF | `pypdf` + regex normalizer | استانداردسازی علائم اختصاری، تفکیک شروط مشروطی | Verified (Seed) |
| D03 | شیوه‌نامه اجرایی دروس کارآموزی | PDF | `pypdf` + regex normalizer | تصحیح شماره‌گذاری بندهای ذیل ماده ۳ | Verified (Seed) |
| D04 | شیوه‌نامه ثبت‌نام و حذف و اضافه | PDF | `pypdf` + regex normalizer | اصلاح نویسه‌های غیرفارسی و فاصله‌گذاری نیم‌فاصله‌ها | Verified (Seed) |
| D05 | آیین‌نامه انضباطی دانشجویان | PDF | `pypdf` + regex normalizer | بازبینی سطوح سلسله‌مراتب H2 به H4 | Verified (Seed) |
| D06 | مصوبات کمیسیون موارد خاص | PDF | `pypdf` + regex normalizer | تنظیم جداول و شرایط ارجاع به کمیسیون | Verified (Seed) |
| D07 | شیوه‌نامه معرفی به استاد | PDF | `pypdf` + regex normalizer | بررسی سقف واحدهای مجاز ترم آخر | Verified (Seed) |
| D08 | تقویم آموزشی و مهلت‌های تحصیلی | PDF | `pypdf` + regex normalizer | حفظ یکپارچگی تاریخ‌ها و تقویم در متن ماده | Verified (Seed) |
| D09 | دستورالعمل فراغت از تحصیل | PDF | `pypdf` + regex normalizer | تثبیت ساختار سلسله‌مراتبی مدارک و شروط تسویه‌حساب | Verified (Seed) |
