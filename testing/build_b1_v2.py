# -*- coding: utf-8 -*-
"""Build the B1 v2 candidate set (192 questions) from frozen inputs.

This does NOT claim human verification.  The 127-question base keeps its
original provenance; the 65 additions are either selected from the legacy
500-question set (``llm_generated_unverified``) or authored here from visible
table rows (``ai_drafted_pending_human``).  Run ``b1_annotation.validate`` and
``freeze`` afterwards; the freeze manifest must stay ``accepted=false`` until
two annotators verify it and kappa is recorded.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "Agentic-RAG-Edu-main" / "evaluation" / "dataset"
OUT = ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"

sys.path.insert(0, str(ROOT / "testing"))
import b1_annotation  # noqa: E402

TIME_RE = re.compile(r"سال|تاریخ|مهلت|نیمسال|اعتبار|مدت|حداکثر|حداقل|چند نیمسال|بازنگری|ابلاغ|تصویب")

TIME_IDS = [
    "q139", "q141", "q159", "q164", "q175", "q176", "q184", "q185",
    "q196", "q199", "q206", "q208", "q212", "q213", "q214", "q217",
    "q218", "q226", "q234", "q264",
]
NEGATIVE_IDS = [
    "q186", "q205", "q256", "q361", "q449", "q450",
    "q451", "q452", "q493", "q494", "q495", "q496",
]
MULTI_IDS = [
    "q148", "q202", "q224", "q299", "q301", "q302", "q305",
    "q309", "q310", "q311", "q317", "q319", "q324",
]

_DOCTORATE_DOCS = {"Dastour_Alamal_PhD.md", "elhaghiyeh_phd_pajouresh_mehvar.md", "elhaghiyeh_phd_pajouhesh_mehvar.md"}
_BACHELOR_DOCS = {"taghir_reshteh_dakheli.md", "dastoorolamal_emtehanat.md"}
_ALL_DOCS = {
    "shiveh_nameh_amoozesh.md", "shiveh_nameh_dastyar_amoozeshi.md",
    "tashilat_shahed_isarghar.md", "aeen_nameh_kahad.md",
    "paziresh_esteedad_derakhshan.md",
}

TABLE_QUESTIONS = [
    # 3_text: common semester plan
    ("3_text.md", "نیمسال اول > ریاضی 1", "درس «ریاضی ۱» در برنامه پیشنهادی دروس مشترک چند واحد است؟", "۳ واحد", "| نیمسال اول | ریاضی 1 | ۳ |"),
    ("3_text.md", "نیمسال دوم > مدارهای الکتریکی 1", "درس «مدارهای الکتریکی ۱» در چه نیم‌سالی پیشنهاد شده و چند واحد است؟", "نیمسال دوم، ۳ واحد", "| نیمسال دوم | مدارهای الکتریکی 1 | ۳ |"),
    ("3_text.md", "نیمسال دوم > معادلات دیفرانسیل", "پیش‌نیاز درس «معادلات دیفرانسیل» چیست؟", "ریاضی ۲", "| نیمسال دوم | معادلات دیفرانسیل | ۳ | پایه | ریاضی 2 |"),
    ("3_text.md", "نیمسال دوم > مدارهای الکتریکی 1", "هم‌نیاز درس «مدارهای الکتریکی ۱» چیست؟", "معادلات دیفرانسیل", "| نیمسال دوم | مدارهای الکتریکی 1 | ۳ | اصلی | فیزیک 2 | معادلات دیفرانسیل |"),
    ("3_text.md", "نیمسال دوم > تربیت بدنی 1", "درس «تربیت بدنی ۱» چند واحد است؟", "۱ واحد", "| نیمسال دوم | تربیت بدنی 1 | ۱ | عمومی |"),
    # 10_text: Electronics curriculum
    ("10_text.md", "جدول دروس > الکترونیک ۳", "درس «الکترونیک ۳» در گرایش الکترونیک چند واحد است؟", "۳ واحد", "| الکترونیک ۳ (۳) |"),
    ("10_text.md", "جدول دروس > آز الکترونیک ۳", "درس «آز الکترونیک ۳» چند واحد است؟", "۱ واحد", "| آز الکترونیک ۳ * (۱) |"),
    ("10_text.md", "جدول دروس > مدارهای مجتمع CMOS", "درس «مدارهای مجتمع CMOS» در گرایش الکترونیک چند واحد است؟", "۳ واحد", "| مدارهای مجتمع CMOS (۳) |"),
    ("10_text.md", "جدول دروس > پروژه", "درس «پروژه» در گرایش الکترونیک چند واحد است؟", "۱ واحد", "| پروژه (۱) |"),
    ("10_text.md", "جدول دروس > کارآموزی", "درس «کارآموزی» در گرایش الکترونیک چند واحد است؟", "۲ واحد", "| کارآموزی (۲) |"),
    # 11_text: Digital systems summary
    ("11_text.md", "جمع واحدها > دروس عمومی", "جمع واحدهای دروس عمومی در برنامه گرایش سیستم‌های دیجیتال چند واحد است؟", "۲۲ واحد", "**جمع واحدهای دروس عمومی**: ۲۲"),
    ("11_text.md", "جمع واحدها > دروس تخصصی الزامی مشترک", "جمع واحدهای دروس تخصصی الزامی مشترک در این برنامه چند واحد است؟", "۵۵ واحد", "**جمع واحدهای دروس تخصصی الزامی (دروس مشترک)**: ۵۵"),
    ("11_text.md", "جمع واحدها > دروس تخصصی الزامی مختص بسته", "جمع واحدهای دروس تخصصی الزامی مختص هر بسته چند واحد است؟", "۱۵ واحد", "**جمع واحدهای دروس تخصصی الزامی (مختص هر بسته)**: ۱۵"),
    ("11_text.md", "جمع واحدها > دروس تخصصی اختیاری", "جمع واحدهای دروس تخصصی اختیاری چند واحد است؟", "۱۶ واحد", "**جمع واحدهای دروس تخصصی اختیاری**: ۱۶"),
    # 14_text: Communication curriculum
    ("14_text.md", "جدول دروس > میدان‌ها و امواج", "درس «میدان‌ها و امواج» در گرایش مخابرات چند واحد است؟", "۳ واحد", "میدانها و امواج | ۳"),
    ("14_text.md", "جدول دروس > مخابرات دیجیتال", "درس «مخابرات دیجیتال» چند واحد است؟", "۳ واحد", "مخابرات دیجیتال | ۳"),
    ("14_text.md", "جدول دروس > آز مخابرات دیجیتال", "درس «آز مخابرات دیجیتال» چند واحد است؟", "۱ واحد", "آز مخابرات دیجیتال* | ۱"),
    # 15_text: Bioelectric curriculum
    ("15_text.md", "جدول دروس > فیزیولوژی ۱", "درس «فیزیولوژی ۱» در گرایش بیوالکتریک چند واحد است؟", "۳ واحد", "فیزیولوژی ۱ (۳)"),
    ("15_text.md", "جدول دروس > مبانی بیوالکترونیک", "درس «مبانی بیوالکترونیک» چند واحد است؟", "۳ واحد", "مبانی بیوالکترونیک (۳)"),
    ("15_text.md", "جدول دروس > تجهیزات عمومی بیمارستانی", "درس «تجهیزات عمومی بیمارستانی» چند واحد است؟", "۳ واحد", "تجهیزات عمومی بیمارستانی (۳)"),
]


def _load(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _infer_degree(question: str, relevant) -> str:
    suggested = b1_annotation.suggest_labels(question)["degree_suggested"]
    if suggested:
        return suggested
    docs = {str(item.get("doc") or "") for item in (relevant or [])}
    if docs & _DOCTORATE_DOCS:
        return "doctorate"
    if docs & _BACHELOR_DOCS:
        return "bachelor"
    if docs & _ALL_DOCS:
        return "all"
    if docs:
        return "all"
    return "all"


def _label(row: dict, *, time_sensitive: bool = False, table_based: bool = False) -> dict:
    question = str(row.get("question") or "")
    suggestion = b1_annotation.suggest_labels(question)
    category = str(row.get("category") or "")
    return {
        "degree": _infer_degree(question, row.get("relevant")),
        "time_sensitive": bool(time_sensitive or suggestion["time_sensitive_suggested"] or TIME_RE.search(question)),
        "table_based": bool(table_based),
        "multi_part": bool(category == "multi_hop" or suggestion["multi_part_suggested"]),
    }


def _base_rows():
    rows = _load(DATASET / "gold_qa_extended.jsonl")
    out = []
    for row in rows:
        labels = _label(row)
        out.append({
            **row,
            **labels,
            "annotation_status": row.get("source", "unknown"),
        })
    return out


def _selected_rows(rows_by_id, ids, prefix, *, time_sensitive=False):
    out = []
    for index, source_id in enumerate(ids, start=1):
        row = dict(rows_by_id[source_id])
        labels = _label(row, time_sensitive=time_sensitive)
        out.append({
            **row,
            "id": "b1v2-{}-{:03d}".format(prefix, index),
            **labels,
            "source_id": source_id,
            "annotation_status": "candidate_pending_human",
        })
    return out


def _table_rows():
    out = []
    for index, (doc, node, question, answer, evidence) in enumerate(TABLE_QUESTIONS, start=1):
        out.append({
            "id": "b1v2-table-{:03d}".format(index),
            "question": question,
            "ground_truth_answer": answer,
            "relevant": [{"doc": doc, "node": node}],
            "category": "numeric",
            "lexical_overlap": "high",
            "degree": "bachelor",
            "time_sensitive": False,
            "table_based": True,
            "multi_part": False,
            "source": "ai_drafted_pending_human",
            "annotation_status": "candidate_pending_human",
            "evidence_quote": evidence,
        })
    return out


def main() -> int:
    extended = _load(DATASET / "gold_qa_extended.jsonl")
    legacy = {row["id"]: row for row in _load(DATASET / "gold_qa_500.jsonl")}
    rows = _base_rows()
    rows += _selected_rows(legacy, NEGATIVE_IDS, "neg")
    rows += _selected_rows(legacy, MULTI_IDS, "multi")
    rows += _selected_rows(legacy, TIME_IDS, "time", time_sensitive=True)
    rows += _table_rows()

    seen = set()
    for row in rows:
        if row["id"] in seen:
            raise SystemExit("duplicate id: {}".format(row["id"]))
        seen.add(row["id"])

    out_path = OUT / "gold_qa_b1_v2_candidate.jsonl"
    out_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
        newline="\n",
    )

    validation = b1_annotation.validate(out_path, OUT / "validate_v2_candidate.json")
    freeze = b1_annotation.freeze(
        out_path, OUT / "freeze_v2_candidate.json", "v2-b1-192-candidate"
    )
    freeze.update({
        "status": "candidate_pending_human",
        "mechanical_validation": bool(freeze.get("accepted")),
        "accepted": False,
        "human_verified_base": sum(1 for r in rows if r.get("annotation_status") == "human_verified"),
        "pending_human": sum(1 for r in rows if r.get("annotation_status") != "human_verified"),
        "kappa": None,
        "note": "Do not treat as final until two annotators verify labels and kappa is recorded.",
    })
    (OUT / "freeze_v2_candidate.json").write_text(
        json.dumps(freeze, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(json.dumps({
        "total": len(rows),
        "validation": validation,
        "freeze": freeze,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
