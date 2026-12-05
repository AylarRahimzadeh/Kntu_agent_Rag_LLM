"""Tests for evaluation.metrics.generation_metrics.

Deterministic metrics (citation P/R/F1, ROUGE-L, substring abstention, citation
parsing) are hand-verified; the judge-scored metrics and the llm_judge
abstention mode run against a scripted FakeJudge.  No models, no network.
"""
from __future__ import annotations

import math

from evaluation.judges import FakeJudge
from evaluation.metrics.generation_metrics import (
    GenSample,
    answer_relevance,
    citation_f1,
    citation_precision,
    citation_recall,
    correctness,
    evaluate_full,
    faithfulness,
    is_abstention,
    parse_citations,
    rouge_l,
)


def _close(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


# -- citation parsing ------------------------------------------------------

def test_parse_citations_range_and_persian_digits():
    assert parse_citations("ابتدا [1] و سپس [3].", 3) == {1, 3}
    assert parse_citations("منبع [۲] درست است", 3) == {2}     # Persian digit
    assert parse_citations("ارجاع [9] خارج از محدوده", 3) == set()  # out of range
    assert parse_citations("بدون ارجاع", 3) == set()


# -- citation metrics (merged chunk is NOT penalised) ----------------------

def test_citation_merged_chunk_not_penalised():
    # one cited chunk covers both gold nodes + a neighbour
    s = GenSample(answer="…[1]", gold_node_ids={"n1", "n2"},
                  cited_chunks=[{"n1", "n2", "nx"}])
    assert _close(citation_recall(s), 1.0)        # both gold nodes covered
    assert _close(citation_precision(s), 1.0)     # chunk hits gold → relevant
    assert _close(citation_f1(s), 1.0)


def test_citation_partial_and_wrong():
    s = GenSample(answer="…", gold_node_ids={"n1", "n2"},
                  cited_chunks=[{"n1"}, {"nx"}])
    assert _close(citation_recall(s), 0.5)        # only n1 of {n1,n2}
    assert _close(citation_precision(s), 0.5)     # 1 of 2 cited chunks hits gold
    assert _close(citation_f1(s), 0.5)


def test_citation_no_citations_is_zero():
    s = GenSample(answer="…", gold_node_ids={"n1"}, cited_chunks=[])
    assert citation_recall(s) == 0.0
    assert citation_precision(s) == 0.0
    assert citation_f1(s) == 0.0


# -- ROUGE-L ---------------------------------------------------------------

def test_rouge_l_lcs_f1():
    # tokens a b c d  vs  a b x d  → LCS = a b d = 3
    assert _close(rouge_l("a b c d", "a b x d"), 0.75)
    assert rouge_l("", "a b") == 0.0


# fake Persian normaliser: Arabic → Persian letters (hazm-free, for tests)
_fake_norm = lambda s: s.replace("ي", "ی").replace("ك", "ک")  # noqa: E731


def test_rouge_l_normalisation_fixes_orthographic_variants():
    # same words, only Arabic-vs-Persian «ي»: raw comparison under-counts
    ans, ref = "دانشجوي شاهد", "دانشجوی شاهد"
    assert _close(rouge_l(ans, ref), 0.5)                       # «دانشجوي»≠«دانشجوی»
    assert _close(rouge_l(ans, ref, normalize=_fake_norm), 1.0)  # unified → match


# -- abstention (both modes) -----------------------------------------------

def test_abstention_substring():
    yes = "پاسخ این سوال در مستندات موجود یافت نشد."
    assert is_abstention(yes, mode="substring") is True
    assert is_abstention("دانشجو باید ۳۰ واحد بگذراند.", mode="substring") is False


def test_abstention_substring_normalisation():
    # model wrote «يافت» with Arabic «ي»; the canned phrase uses Persian «ی»
    arabic = "پاسخ این سوال در مستندات موجود يافت نشد"
    assert is_abstention(arabic, mode="substring") is False             # raw: miss
    assert is_abstention(arabic, mode="substring",
                         normalize=lambda s: s.replace("ي", "ی")) is True  # unified


def test_abstention_llm_judge():
    judge_yes = FakeJudge("بله")
    judge_no = FakeJudge("خیر")
    ans = "یک پاسخ مبهم"
    assert is_abstention(ans, mode="llm_judge", judge=judge_yes) is True
    assert is_abstention(ans, mode="llm_judge", judge=judge_no) is False


# -- judge-scored metrics --------------------------------------------------

def test_judge_metrics_parse_score():
    s = GenSample(answer="پاسخ", reference="مرجع", question="سوال", context="زمینه")
    assert faithfulness(s, FakeJudge("5")) == 5.0
    assert correctness(s, FakeJudge("نمره: 4 از ۵")) == 4.0
    assert answer_relevance(s, FakeJudge("۳")) == 3.0
    assert faithfulness(s, FakeJudge("نمی‌دانم")) is None     # unparseable → None


# -- aggregation -----------------------------------------------------------

def _mixed_samples():
    s1 = GenSample(answer="درست [1].", reference="r1", question="q1",
                   gold_node_ids={"n1"}, cited_chunks=[{"n1"}],
                   context="c1", category="factual", query_id="q1")
    s2 = GenSample(answer="نادرست [1].", reference="r2", question="q2",
                   gold_node_ids={"n2"}, cited_chunks=[{"nz"}],
                   context="c2", category="numeric", query_id="q2")
    s3 = GenSample(answer="پاسخ این سوال در مستندات موجود یافت نشد",
                   category="negative", is_negative=True, query_id="q3")
    return [s1, s2, s3]


def test_evaluate_full_structure_and_values():
    res = evaluate_full(_mixed_samples(), FakeJudge("4"),
                        abstention_mode="substring")
    overall = res["overall"]
    assert overall["n"] == 2                                  # 2 positives
    assert _close(overall["citation_f1"], 0.5)               # s1=1.0, s2=0.0
    assert _close(overall["faithfulness"], 4.0)
    assert res["by_category"]["factual"]["citation_f1"] == 1.0
    assert res["by_category"]["numeric"]["citation_f1"] == 0.0
    assert res["negatives"]["n"] == 1
    assert _close(res["negatives"]["abstention_rate"], 1.0)   # s3 abstained
    assert _close(res["negatives"]["false_abstention_rate"], 0.0)  # s1/s2 didn't
    assert len(res["per_query"]) == 3


def test_evaluate_full_deterministic_only_needs_no_judge():
    res = evaluate_full(_mixed_samples(), judge=None,
                        abstention_mode="substring", run_judge=False)
    assert "citation_f1" in res["overall"]
    assert "faithfulness" not in res["overall"]               # judge skipped
    assert _close(res["negatives"]["abstention_rate"], 1.0)


if __name__ == "__main__":  # standalone runner (pytest not required)
    import io
    import sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")
    passed = failed = 0
    for name in [n for n in dir() if n.startswith("test_")]:
        try:
            globals()[name]()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as e:  # noqa: BLE001
            print(f"  FAIL  {name}: {e!r}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
