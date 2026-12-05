"""Build `gold_qa_extended.jsonl` (original 62 + new questions for 14 docs).

The extended corpus is ``evaluation/dataset/eval_corpus`` (23 docs).  Every new
`relevant` pair is resolved with the project's own NodeResolver; the script
refuses to write the file if any pair is unresolved/ambiguous.

Provenance policy (decision 4-الف, 2026-11-14):
  * the 65 new questions were reviewed and approved by the researcher, so they
    are written as ``source: human_verified``;
  * use ``--unverified`` only to regenerate a *draft* (e.g. after editing the
    wording) before the next review round.

Run:
    python evaluation/dataset/build_extended_gold.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT))

from evaluation.node_resolver import NodeResolver  # noqa: E402
from modules.ingestion.ingestion_pipeline import IngestionPipeline  # noqa: E402

DATASET = Path(__file__).resolve().parent
CORPUS = DATASET / "eval_corpus"
ORIGINAL_GOLD = DATASET / "gold_qa.jsonl"
OUT_GOLD = DATASET / "gold_qa_extended.jsonl"
OUT_RESOLVED = DATASET / "resolved_gold_extended.jsonl"
OUT_PROBLEMS = DATASET / "resolved_gold_extended_problems.txt"
OUT_MANIFEST = DATASET / "EXTENDED_MANIFEST.json"
DATASET_VERSION = "v1-extended-127"
NEW_SOURCE = "human_verified"

# Exact table-node titles computed by the hierarchy extractor.
T10 = "جدول: دروس عمومی / دروس پایه / دروس تخصصی الزامی (دروس مشترک بین همه بسته های تخصصی)"
T11 = T10
T13 = "جدول: دروس عمومی / دروس پایه / دروس تخصصی الزامی (دروس مشترک)"
T14 = T10
T15 = "جدول: دروس عمومی / دروس پایه / دروس تخصصی الزامی (مشترک بین همه بسته های تخصصی)"
T3 = "جدول دروس پیشنهادی > جدول: نیمسال ها / نام درس / تعداد واحد"
T4 = "دروس عمومی: > جدول: ردیف / گرایش / کد درس"
T7A = "بخش اول: مقدمه و مواد ۱ و ۲ > جدول: شماره و عنوان / شرح / زمان‌بندی / مسئول انجام"
T7B = "بخش دوم: ادامه ماده ۲ و مواد ۳ تا ۷ > جدول: شماره و عنوان / شرح / زمان‌بندی / مسئول انجام"
T7O = "ماده ۳ > جدول: مقطع نوع / کارشناسی ارشد / دکتری"
T2_ELEC1 = "جدول: الف) عنوان درس به فارسی: مدارهای الکتریکی 1"
T2_ELEC2 = "جدول: الف) عنوان درس به فارسی: مدارهای الکتریکی 2"
T2_EM = "جدول: الف) عنوان درس به فارسی: الکترومغناطیس"
T2_MATH = "جدول: الف) عنوان درس به فارسی: ریاضیات مهندسی"
T2_PROB = "جدول: الف ( عنوان درس به فارسی: احتمال مهندسی / Engineering Probability / نوع درس و واحد"

NEW = [
    # ---------------- 4_OCR: شیوه‌نامه اجرایی دوره دکتری ----------------
    dict(q="دانشجوی دورهٔ دکتری می‌تواند رشتهٔ خود را تغییر دهد یا به دانشگاه دیگری منتقل شود؟",
         a="خیر؛ تغییر رشته و انتقال دانشجوی دورهٔ دکتری تخصصی در همان دانشگاه یا به سایر دانشگاه‌ها، اعم از دولتی و غیردولتی، ممنوع است.",
         rel=[("4_OCR.md", "ماده ۴")], cat="factual", lex="high"),
    dict(q="در دورهٔ دکتری آموزشی-پژوهشی چند واحد درسی در مرحلهٔ آموزشی گذرانده می‌شود و این مرحله حداکثر چند نیمسال است؟",
         a="۱۲ واحد درسی که باید حداکثر در ۲ نیمسال گذرانده شود؛ در دورهٔ پژوهش‌محور این تعداد ۶ واحد است.",
         rel=[("4_OCR.md", "ماده ۱۰")], cat="numeric", lex="mixed"),
    dict(q="حداقل نمرهٔ قبولی هر درس و حداقل میانگین کل در مرحلهٔ آموزشی دکتری چقدر است؟",
         a="حداقل نمرهٔ قبولی در هر درس ۱۴ از ۲۰ و میانگین کل نباید از ۱۶ کمتر باشد.",
         rel=[("4_OCR.md", "ماده ۱۲"), ("4_OCR.md", "ماده ۱۳")], cat="numeric", lex="high"),
    dict(q="آزمون جامع دکتری در چه نیمسالی برگزار می‌شود و برای ورود به آن چه میانگینی لازم است؟",
         a="آزمون جامع در نیمسال سوم برگزار می‌شود و کسب میانگین کل حداقل ۱۶ از واحدهای آموزشی گذرانده الزامی است.",
         rel=[("4_OCR.md", "ماده ۱۵"), ("4_OCR.md", "ماده ۱۶")], cat="numeric", lex="mixed"),
    dict(q="دفاع از طرح پیشنهادی رساله حداکثر تا چه زمانی باید انجام شود؟",
         a="برگزاری ارزیابی پژوهشی تا پایان ترم قبولی در آزمون جامع (ترم سوم) امکان‌پذیر است و آخرین مهلت، پایان نیمسال چهارم است.",
         rel=[("4_OCR.md", "ماده ۲۲")], cat="numeric", lex="high"),
    dict(q="برای اخذ مجوز دفاع از رساله چند مقاله لازم است و چه نمایه‌ای باید داشته باشد؟",
         a="دانشجوی آموزشی-پژوهشی حداقل ۲ مقاله و دانشجوی پژوهش‌محور حداقل ۳ مقاله؛ حداقل یکی از آن‌ها باید در مجلات دارای نمایهٔ ISI و ضریب تأثیر (JCR) باشد.",
         rel=[("4_OCR.md", "ماده ۳۳")], cat="numeric", lex="mixed"),
    dict(q="نتیجهٔ جلسهٔ دفاع از رساله می‌تواند چه مواردی باشد؟",
         a="پذیرش رساله، پذیرش پس از اصلاحات جزئی، اصلاحات کلی و دفاع مجدد بدون تغییر هیئت داوران با فاصلهٔ ۲ ماه، یا غیرقابل قبول.",
         rel=[("4_OCR.md", "ماده ۴۱")], cat="factual", lex="high"),
    dict(q="مدت مجاز تحصیل در دورهٔ دکتری تخصصی حداقل و حداکثر چند نیمسال است؟",
         a="حداقل ۶ و حداکثر ۸ نیمسال تحصیلی.",
         rel=[("4_OCR.md", "ماده ۴۴")], cat="numeric", lex="high"),
    dict(q="در چه مواردی دانشجوی دکتری از ادامهٔ تحصیل محروم می‌شود؟",
         a="میانگین کل کمتر از ۱۶، عدم احراز صلاحیت پس از دو بار آزمون جامع، عدم احراز صلاحیت پس از دو بار ارزیابی پژوهشی، و ارزیابی رساله به‌صورت غیرقابل قبول.",
         rel=[("4_OCR.md", "ماده ۴۸")], cat="factual", lex="mixed"),

    # ---------------- 6_OCR: مواد ۲۶ تا ۵۲ ----------------
    dict(q="مدت مجاز تحصیل در دورهٔ کارشناسی ارشد چند نیمسال است؟",
         a="۴ نیمسال تحصیلی و تحصیل در این دوره تمام‌وقت است.",
         rel=[("6_OCR.md", "ماده ۲۶")], cat="numeric", lex="high"),
    dict(q="حداقل نمرهٔ قبولی هر درس و میانگین قابل قبول هر نیمسال در دورهٔ کارشناسی ارشد چقدر است؟",
         a="حداقل نمرهٔ قبولی ۱۲ و میانگین قابل قبول هر نیمسال ۱۴ است.",
         rel=[("6_OCR.md", "ماده ۲۹")], cat="numeric", lex="high"),
    dict(q="در دورهٔ کارشناسی ارشد هر نیمسال حداقل و حداکثر چند واحد می‌توان اخذ کرد؟",
         a="حداقل ۸ و حداکثر ۱۴ واحد درسی.",
         rel=[("6_OCR.md", "ماده ۳۰")], cat="numeric", lex="high"),
    dict(q="دانشجوی کارشناسی ارشد تا چه زمانی باید پیشنهاد (پروپوزال) خود را به تصویب دانشگاه برساند و در صورت تأخیر چه می‌شود؟",
         a="تا قبل از شروع نیمسال سوم؛ اگر تا پایان نیمسال چهارم به تصویب نرساند، از ادامهٔ تحصیل محروم می‌شود.",
         rel=[("6_OCR.md", "ماده ۳۲")], cat="conditional", lex="mixed"),
    dict(q="دانشجوی کارشناسی ارشد که در رشتهٔ غیرمرتبط پذیرفته شده، حداکثر چند واحد جبرانی باید بگذراند؟",
         a="حداکثر ۱۲ واحد درسی جبرانی طبق نظر گروه آموزشی.",
         rel=[("6_OCR.md", "ماده ۳۳")], cat="numeric", lex="high"),
    dict(q="ارزشیابی پایان‌نامهٔ کارشناسی ارشد چگونه است و حداقل نمرهٔ قبولی آن چقدر است؟",
         a="ارزشیابی کیفی است؛ نمرهٔ کمتر از ۱۴ مردود است و قبولی با درجات متوسط، خوب، خیلی خوب و عالی تعیین می‌شود.",
         rel=[("6_OCR.md", "ماده ۳۶")], cat="numeric", lex="mixed"),
    dict(q="آیا دانشجوی دکتری می‌تواند علاوه بر استاد راهنمای اصلی، استاد راهنمای دوم داشته باشد؟",
         a="بله؛ با درخواست دانشجو و از میان اعضای هیئت علمی دارای شرایط دانشگاه با مرتبهٔ حداقل استادیاری و با تأیید گروه آموزشی.",
         rel=[("6_OCR.md", "ماده ۴۵")], cat="factual", lex="high"),
    dict(q="مسئولیت حسن اجرای شیوه‌نامه و تفسیر مفاد آن بر عهدهٔ چه کسانی است؟",
         a="حسن اجرا بر عهدهٔ معاونت آموزشی و تحصیلات تکمیلی دانشکده، نظارت و تهیهٔ فرم‌ها بر عهدهٔ مدیریت‌های ستادی مرتبط، و تفسیر مفاد بر عهدهٔ شورای آموزشی و تحصیلات تکمیلی دانشگاه است.",
         rel=[("6_OCR.md", "ماده ۵۱")], cat="factual", lex="mixed"),

    # ---------------- 7_OCR: حمایت از پروژه‌های عملی ----------------
    dict(q="مرجع تشخیص نوع پروژه (الف یا ب) کیست؟",
         a="شورای گروه تخصصی و شورای دانشکده، هنگام تصویب پیشنهاد پروژه.",
         rel=[("7_OCR.md", "ماده ۲")], cat="factual", lex="high"),
    dict(q="سقف تسهیلات پروژهٔ کارشناسی ارشد نوع الف و پروژهٔ دکتری نوع ب چقدر است؟",
         a="سقف تسهیلات کارشناسی ارشد نوع الف ۱۲٬۰۰۰٬۰۰۰ ریال و دکتری نوع ب ۱۲٬۰۰۰٬۰۰۰ ریال است.",
         rel=[("7_OCR.md", T7O)], cat="numeric", lex="mixed"),
    dict(q="تسهیلات پروژه‌های کارشناسی ارشد از چه منبعی پرداخت می‌شود؟",
         a="از بودجهٔ تخصیص‌یافته در حوزهٔ معاونت پژوهش و فناوری دانشگاه، به‌عنوان حمایت از پایان‌نامه‌های میدانی و آزمایشگاهی و ساخت.",
         rel=[("7_OCR.md", "ماده ۳")], cat="factual", lex="mixed"),
    dict(q="لیست دانشجویان متقاضی تسهیلات پروژه در چه زمانی جمع‌بندی و ارسال می‌شود؟",
         a="در انتهای آبان یا اردیبهشت‌ماه، بر اساس مصوبات شورای گروه‌های تخصصی و شورای دانشکده.",
         rel=[("7_OCR.md", "ماده ۴")], cat="conditional", lex="mixed"),

    # ---------------- 5_OCR: روندنمای همانندجویی و دفاع ----------------
    dict(q="اگر هم‌پوشانی پایان‌نامه در همانندجویی بیشتر از ۲۰٪ باشد چه اقدامی لازم است؟",
         a="باید مشابهت‌های پایان‌نامه زیر نظر استاد تصحیح و همانندجویی مجدد انجام شود.",
         rel=[("5_OCR.md", "مرحله ۱: همانندجویی و بررسی هم‌پوشانی")], cat="conditional", lex="high"),
    dict(q="صورت‌جلسهٔ دفاع را چه کسی تنظیم و به نمایندهٔ تحصیلات تکمیلی ارائه می‌کند؟",
         a="کارشناس آموزش.",
         rel=[("5_OCR.md", "مرحله ۲: هماهنگی و تشکیل جلسه دفاع")], cat="factual", lex="high"),
    dict(q="ثبت نمره در سامانهٔ گلستان و بارگذاری گواهی تأیید ایرانداک برای دانش‌آموختگی توسط چه کسانی انجام می‌شود؟",
         a="ثبت نمره توسط کارشناس آموزش و بارگذاری گواهی تأیید ایرانداک توسط دانشجو.",
         rel=[("5_OCR.md", "مرحله ۳: ثبت نمره و دانش‌آموختگی")], cat="factual", lex="mixed"),

    # ---------------- 7_text: دستورالعمل پروژه کارشناسی ----------------
    dict(q="دانشجوی کارشناسی برای انتخاب درس پروژه باید چند واحد از دروس دوره را گذرانده باشد؟",
         a="۱۰۰ واحد از درس‌های دوره، اعم از عمومی، اصلی و ... .",
         rel=[("7_text.md", T7A)], cat="numeric", lex="high"),
    dict(q="مدت انجام پروژهٔ کارشناسی چقدر است و آیا قابل تمدید است؟",
         a="یک نیمسال تحصیلی است و در نیمسال بعدی قابل تمدید است؛ گرفتن پروژه و تمدید آن هر یک ۵ ماهه است.",
         rel=[("7_text.md", T7A)], cat="numeric", lex="mixed"),
    dict(q="حداکثر تعداد نفرات برای تعریف پروژهٔ ساخت به‌صورت اشتراکی چقدر است؟",
         a="حداکثر ۲ نفر، مشروط به تأیید و تصویب در جلسهٔ گروه.",
         rel=[("7_text.md", T7A)], cat="numeric", lex="high"),
    dict(q="اگر دانشجو واحد پروژه را در نیمسال اول انتخاب کند و برای نیمسال بعد تمدید نکند، آخرین مهلت دفاع چه زمانی است؟",
         a="پایان بهمن‌ماه؛ در صورت تمدید ۳۱ تیرماه و در صورت عدم دفاع تا پایان شهریور با کسر هفته‌ای ۰/۲۵ نمره.",
         rel=[("7_text.md", T7A)], cat="conditional", lex="mixed"),
    dict(q="سقف تعداد دانشجویان پروژهٔ کارشناسی برای هر عضو هیئت علمی چقدر است؟",
         a="حداکثر ۴ نفر؛ در موارد خاص با تأیید گروه و شورای دانشکده افزایش یک دانشجو امکان‌پذیر است.",
         rel=[("7_text.md", T7B)], cat="numeric", lex="high"),
    dict(q="ملاک ارزشیابی پروژهٔ کارشناسی از چه بازه‌ای است و نمرهٔ قبولی چند است؟",
         a="از صفر تا بیست و نمرهٔ قبولی ۱۰ است.",
         rel=[("7_text.md", T7B)], cat="numeric", lex="high"),

    # ---------------- 2_text: برنامه درسی کارشناسی مهندسی برق ----------------
    dict(q="درس مدارهای الکتریکی ۱ چند واحد است و پیش‌نیاز آن چیست؟",
         a="۳ واحد و پیش‌نیاز آن فیزیک ۲ است.",
         rel=[("2_text.md", T2_ELEC1)], cat="numeric", lex="high"),
    dict(q="درس مدارهای الکتریکی ۲ چند واحد است و پیش‌نیاز آن چیست؟",
         a="۲ واحد و پیش‌نیاز آن مدارهای الکتریکی ۱ است.",
         rel=[("2_text.md", T2_ELEC2)], cat="numeric", lex="high"),
    dict(q="درس الکترومغناطیس چند واحد است و چه پیش‌نیازهایی دارد؟",
         a="۳ واحد و پیش‌نیازهای آن ریاضی عمومی ۲ و فیزیک ۲ است.",
         rel=[("2_text.md", T2_EM)], cat="numeric", lex="mixed"),
    dict(q="درس احتمال مهندسی چند واحد است و پیش‌نیاز آن چیست؟",
         a="۳ واحد و پیش‌نیاز آن ریاضی عمومی ۲ است.",
         rel=[("2_text.md", T2_PROB)], cat="numeric", lex="high"),
    dict(q="درس ریاضیات مهندسی چند واحد است و چه پیش‌نیازهایی دارد؟",
         a="۳ واحد و پیش‌نیازهای آن ریاضی عمومی ۲ و معادلات دیفرانسیل است.",
         rel=[("2_text.md", T2_MATH)], cat="numeric", lex="mixed"),
    dict(q="تعداد ساعت درس مدارهای الکتریکی ۱ چقدر است؟",
         a="۴۸ ساعت.",
         rel=[("2_text.md", T2_ELEC1)], cat="numeric", lex="high"),

    # ---------------- 10_text: گرایش الکترونیک ----------------
    dict(q="در گرایش الکترونیک، جمع واحدهای دروس پایه چقدر است؟",
         a="۲۶ واحد.",
         rel=[("10_text.md", T10)], cat="numeric", lex="high"),
    dict(q="درس الکترونیک ۳ در گرایش الکترونیک چند واحد است؟",
         a="۳ واحد.",
         rel=[("10_text.md", T10)], cat="numeric", lex="high"),
    dict(q="جمع واحدهای دروس تخصصی اختیاری در گرایش الکترونیک چقدر است؟",
         a="۱۶ واحد.",
         rel=[("10_text.md", T10)], cat="numeric", lex="high"),

    # ---------------- 11_text: گرایش سیستم‌های دیجیتال ----------------
    dict(q="در گرایش سیستم‌های دیجیتال، جمع واحدهای دروس عمومی چقدر است؟",
         a="۲۲ واحد.",
         rel=[("11_text.md", T11)], cat="numeric", lex="high"),
    dict(q="درس مدارهای الکتریکی ۱ در گرایش سیستم‌های دیجیتال چند واحد است؟",
         a="۳ واحد.",
         rel=[("11_text.md", T11)], cat="numeric", lex="high"),
    dict(q="جمع واحدهای پروژه در گرایش سیستم‌های دیجیتال چقدر است؟",
         a="۳ واحد.",
         rel=[("11_text.md", T11)], cat="numeric", lex="high"),

    # ---------------- 12_text: گرایش قدرت ----------------
    dict(q="در گرایش قدرت، جمع واحدهای دروس پایه چقدر است؟",
         a="۲۶ واحد.",
         rel=[("12_text.md", "دروس پایه > جدول: نام درس / تعداد واحد")], cat="numeric", lex="high"),
    dict(q="درس تاسیسات الکتریکی در گرایش قدرت چند واحد است؟",
         a="۳ واحد.",
         rel=[("12_text.md", "دروس تخصصی الزامی (مختص هر بسته تخصصی) > جدول: نام درس / تعداد واحد")], cat="numeric", lex="high"),
    dict(q="جمع واحدهای دروس تخصصی اختیاری در گرایش قدرت چقدر است؟",
         a="۱۶ واحد.",
         rel=[("12_text.md", "دروس تخصصی اختیاری > جدول: نام درس / تعداد واحد / نام درس")], cat="numeric", lex="high"),

    # ---------------- 13_text: گرایش کنترل ----------------
    dict(q="در گرایش کنترل، جمع واحدهای دروس تخصصی الزامی (مختص هر بسته) چقدر است؟",
         a="۱۵ واحد.",
         rel=[("13_text.md", T13)], cat="numeric", lex="high"),
    dict(q="درس سیستم‌های کنترل مدرن در گرایش کنترل چند واحد است؟",
         a="۳ واحد.",
         rel=[("13_text.md", T13)], cat="numeric", lex="high"),
    dict(q="جمع واحدهای دروس تخصصی اختیاری در گرایش کنترل چقدر است؟",
         a="۱۶ واحد.",
         rel=[("13_text.md", T13)], cat="numeric", lex="high"),

    # ---------------- 14_text: گرایش مخابرات ----------------
    dict(q="در گرایش مخابرات، درس مخابرات دیجیتال چند واحد است؟",
         a="۳ واحد.",
         rel=[("14_text.md", T14)], cat="numeric", lex="high"),
    dict(q="درس پردازش سیگنال‌های دیجیتال در گرایش مخابرات چند واحد است؟",
         a="۳ واحد.",
         rel=[("14_text.md", T14)], cat="numeric", lex="high"),
    dict(q="جمع واحدهای دروس پایه در گرایش مخابرات چقدر است؟",
         a="۲۶ واحد.",
         rel=[("14_text.md", T14)], cat="numeric", lex="high"),

    # ---------------- 15_text: گرایش بیوالکتریک ----------------
    dict(q="در گرایش بیوالکتریک، درس مبانی بیوالکترونیک چند واحد است؟",
         a="۳ واحد.",
         rel=[("15_text.md", T15)], cat="numeric", lex="high"),
    dict(q="درس فیزیولوژی ۱ در گرایش بیوالکتریک چند واحد است؟",
         a="۳ واحد.",
         rel=[("15_text.md", T15)], cat="numeric", lex="high"),
    dict(q="جمع واحدهای دروس تخصصی الزامی (مختص هر بسته) در گرایش بیوالکتریک چقدر است؟",
         a="۱۵ واحد.",
         rel=[("15_text.md", T15)], cat="numeric", lex="high"),

    # ---------------- 3_text: برنامه پیشنهادی دروس مشترک ----------------
    dict(q="طبق برنامهٔ پیشنهادی، درس پروژه در چه نیمسالی و با گذراندن چند واحد قابل اخذ است؟",
         a="در نیمسال هفتم و با گذراندن حداقل ۱۰۰ واحد.",
         rel=[("3_text.md", T3)], cat="conditional", lex="mixed"),
    dict(q="پیش‌نیاز درس مدارهای الکتریکی ۱ چیست؟",
         a="فیزیک ۲؛ هم‌نیاز آن معادلات دیفرانسیل است.",
         rel=[("3_text.md", T3)], cat="factual", lex="high"),
    dict(q="جمع کل واحدهای لازم برای فارغ‌التحصیلی در برنامهٔ پیشنهادی چند واحد است؟",
         a="۱۴۰ واحد.",
         rel=[("3_text.md", T3)], cat="numeric", lex="high"),

    # ---------------- 4_text: دروس عمومی ----------------
    dict(q="درس اندیشه اسلامی ۱ چند واحد است و کد آن چیست؟",
         a="۲ واحد و کد آن ۵۵-۰۵-۱۲۸ است.",
         rel=[("4_text.md", T4)], cat="numeric", lex="high"),
    dict(q="جمع واحدهای دروس عمومی چقدر است؟",
         a="۲۲ واحد.",
         rel=[("4_text.md", T4)], cat="numeric", lex="high"),
    dict(q="کد درس زبان فارسی چیست و چند واحد است؟",
         a="کد ۵۵-۱۲-۰۰۱ و ۳ واحد.",
         rel=[("4_text.md", T4)], cat="numeric", lex="high"),

    # ---------------- cross-document multi-hop ----------------
    dict(q="تفاوت حداقل نمرهٔ قبولی در دورهٔ کارشناسی و دورهٔ دکتری چقدر است؟",
         a="در کارشناسی حداقل نمرهٔ قبولی ۱۰ و در دکتری ۱۴ است؛ یعنی ۴ نمره تفاوت.",
         rel=[("6_OCR.md", "ماده ۱۶"), ("4_OCR.md", "ماده ۱۲")], cat="multi_hop", lex="mixed"),
    dict(q="حداقل میانگین قابل قبول در کارشناسی ارشد و دکتری چقدر است؟",
         a="در کارشناسی ارشد میانگین قابل قبول هر نیمسال ۱۴ و در دکتری میانگین کل نباید از ۱۶ کمتر باشد.",
         rel=[("6_OCR.md", "ماده ۲۹"), ("4_OCR.md", "ماده ۱۳")], cat="multi_hop", lex="mixed"),

    # ---------------- negatives (answer absent from corpus) ----------------
    dict(q="شمارهٔ تماس دفتر آموزش دانشکدهٔ مهندسی برق چند است؟",
         a="این اطلاعات در پیکرهٔ اسناد موجود نیست.",
         rel=[], cat="negative", lex="none"),
    dict(q="شهریهٔ دورهٔ کهاد برای نیمسال آینده چقدر است؟",
         a="این اطلاعات در پیکرهٔ اسناد موجود نیست.",
         rel=[], cat="negative", lex="none"),
    dict(q="ظرفیت پذیرش دورهٔ دکتری برای سال ۱۴۰۶ چند نفر است؟",
         a="این اطلاعات در پیکرهٔ اسناد موجود نیست.",
         rel=[], cat="negative", lex="none"),
]


DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
SPACE = re.compile(r"\s+")


def norm_digits(s: str) -> str:
    return s.translate(DIGIT_MAP)


def words(s: str) -> set[str]:
    s = norm_digits(s).lower()
    s = re.sub(r"[^\w\u0600-\u06FF ]+", " ", s)
    return {w for w in SPACE.sub(" ", s).split() if len(w) >= 3}


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--unverified", action="store_true",
                    help="mark the new questions as llm_generated_unverified (draft)")
    args = ap.parse_args(argv)
    new_source = "llm_generated_unverified" if args.unverified else NEW_SOURCE

    original = [json.loads(l) for l in ORIGINAL_GOLD.read_text(encoding="utf-8").splitlines() if l.strip()]

    pipeline = IngestionPipeline()
    resolver = NodeResolver(normalizer=pipeline.normalize_text)
    content_by_id: dict[str, str] = {}
    for f in sorted(CORPUS.glob("*.md")):
        tree = pipeline.run(f.read_text(encoding="utf-8"))
        resolver.add_tree(f.name, tree)

        def walk(n):
            content_by_id[n.node_id] = n.content or ""
            for c in n.children:
                walk(c)
        walk(tree.root)

    new_records = []
    failures = []
    grounding = []
    for i, item in enumerate(NEW, start=63):
        rec = {
            "id": f"q{i:03d}",
            "question": item["q"],
            "ground_truth_answer": item["a"],
            "relevant": [{"doc": d, "node": n} for d, n in item["rel"]],
            "category": item["cat"],
            "lexical_overlap": item["lex"],
            "source": new_source,
        }
        new_records.append(rec)
        resolved_ids = []
        for d, n in item["rel"]:
            res = resolver.resolve(d, n)
            if res.status != "resolved":
                failures.append((rec["id"], d, n, res.status))
            elif res.node_id:
                resolved_ids.append(res.node_id)
        if item["rel"]:
            joined = " ".join(content_by_id.get(nid, "") for nid in resolved_ids)
            if not joined.strip():
                grounding.append((rec["id"], "empty node content"))
                continue
            a_nums = set(re.findall(r"\d+(?:/\d+)?", norm_digits(item["a"])))
            c_nums = set(re.findall(r"\d+(?:/\d+)?", norm_digits(joined)))
            missing_nums = {x for x in a_nums if x not in c_nums and x not in {"1", "2", "3", "4"}}
            if item["cat"] in {"numeric", "multi_hop"} and missing_nums:
                grounding.append((rec["id"], f"numbers not in node: {sorted(missing_nums)}"))
            aw = words(item["a"])
            cw = words(joined)
            if aw and len(aw & cw) / len(aw) < 0.25:
                grounding.append((rec["id"], f"low lexical grounding {len(aw & cw)}/{len(aw)}"))

    print(f"original={len(original)} new={len(new_records)} total={len(original) + len(new_records)}")
    print(f"unresolved pairs={len(failures)}")
    for f in failures[:20]:
        print("  FAIL", f)
    print(f"grounding warnings={len(grounding)}")
    for g in grounding[:40]:
        print("  WARN", g)

    if failures:
        print("\nNOT writing files: resolve failures present.")
        return 1

    all_records = original + new_records
    OUT_GOLD.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in all_records) + "\n",
        encoding="utf-8",
    )
    report = resolver.export_resolved(all_records, OUT_RESOLVED, problems_path=OUT_PROBLEMS)
    print(f"resolved: {report.resolved}/{report.total_pairs} "
          f"(ambiguous={report.ambiguous}, unresolved={report.unresolved})")

    def sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()

    corpus_manifest_path = CORPUS / "MANIFEST.json"
    corpus_manifest = json.loads(corpus_manifest_path.read_text(encoding="utf-8")) if corpus_manifest_path.exists() else {}
    categories = Counter(r["category"] for r in all_records)
    sources = Counter(r["source"] for r in all_records)
    files = {
        p.name: sha256(p)
        for p in [OUT_GOLD, OUT_RESOLVED, OUT_PROBLEMS] + sorted(CORPUS.glob("*.md"))
    }
    manifest = {
        "dataset_version": DATASET_VERSION,
        "decision": "4-الف: legacy 500/multiturn kept; extended 23-doc benchmark created",
        "frozen_at": date.today().isoformat(),
        "documents": len(list(CORPUS.glob("*.md"))),
        "questions_total": len(all_records),
        "questions_original": len(original),
        "questions_new": len(new_records),
        "pairs_total": report.total_pairs,
        "pairs_resolved": report.resolved,
        "pairs_ambiguous": report.ambiguous,
        "pairs_unresolved": report.unresolved,
        "categories": dict(categories),
        "sources": dict(sources),
        "eval_corpus_combined_sha256": corpus_manifest.get("combined_sha256"),
        "files_sha256": files,
        "app_corpus_touched": False,
        "legacy_benchmarks": [
            "gold_qa_500.jsonl",
            "resolved_gold_500.jsonl",
            "multiturn_gold.jsonl",
            "resolved_multiturn_gold.jsonl",
        ],
    }
    OUT_MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("wrote", OUT_MANIFEST)
    print("wrote", OUT_GOLD)
    print("wrote", OUT_RESOLVED)
    return 0 if report.unresolved == 0 and report.ambiguous == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
