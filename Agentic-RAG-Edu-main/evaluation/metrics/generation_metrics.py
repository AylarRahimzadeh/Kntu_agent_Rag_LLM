"""Generation metrics for the Persian Agentic RAG evaluation harness.

Pure module: given, per query, the generated answer + reference + gold node-ids
+ which source chunks the answer cited (as ``covered_node_ids`` sets) + the
context shown to the generator, it returns the metric numbers.  The only
external capability is an injected :class:`~evaluation.judges.BaseJudge` for the
LLM-scored metrics — so the deterministic metrics are fully testable offline and
the judge-scored ones are tested with a ``FakeJudge``.

Metric set (agreed design)
--------------------------
Headline:

* **Citation F1** — from citation *recall* at the **node** level
  (gold nodes covered by the cited chunks / |gold|) and citation *precision* at
  the **chunk** level (cited chunks that hit ≥1 gold node / #cited chunks).
  This mirrors the retrieval design: a merged chunk that also carries
  neighbouring nodes is not penalised, and we never need to know *which* node
  inside a cited chunk was meant (that disambiguation is a display-time concern).
* **Faithfulness** (judge, 1–5) — is the answer grounded in the context?
* **Correctness** (judge, 1–5) — does the answer match ``ground_truth_answer``?

Negatives (no answer in the corpus) are scored only on **abstention**:

* ``abstention_rate``        — negatives where the model correctly abstained.
* ``false_abstention_rate``  — answerable questions where it wrongly abstained.

Abstention detection is *dynamic* via ``abstention_mode``: ``"substring"``
(deterministic match against the prompt's fixed «… یافت نشد» phrase) or
``"llm_judge"`` (ask the judge).  Supplementary/log: answer-relevance (judge),
ROUGE-L (injected tokeniser).  BERTScore is intentionally omitted (weak on
Persian; correctness-by-judge supersedes it).

Aggregation is macro (every query equal); results are overall + per-category.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional, Sequence

from evaluation.judges import BaseJudge

# The exact abstention sentence the generation prompt instructs the model to
# emit, plus tolerant variants.  Matching is whitespace/ZWNJ-normalised.
DEFAULT_ABSTENTION_PHRASES: tuple[str, ...] = (
    "پاسخ این سوال در مستندات موجود یافت نشد",
    "در مستندات موجود یافت نشد",
    "در مستندات یافت نشد",
    "یافت نشد",
)

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_CITATION_RE = re.compile(r"\[(\d+)\]")
_WS_RE = re.compile(r"\s+")


# ---------------------------------------------------------------------------
# Per-query input
# ---------------------------------------------------------------------------

@dataclass
class GenSample:
    """Everything needed to score one query's generated answer — pure data.

    Attributes:
        answer:        The full generated answer text.
        reference:     ``ground_truth_answer`` (``""`` for negatives).
        question:      The question text (for relevance / correctness judging).
        gold_node_ids: Gold ``node_id``s (empty for negatives).
        cited_chunks:  One entry per chunk the answer cited (via ``[i]``); each
            entry is that chunk's ``covered_node_ids``.  Built by the runner
            from the parsed citations + the answer's sources.
        context:       The source text shown to the generator (for faithfulness).
        category:      Gold category (factual/numeric/conditional/multi_hop/negative).
        is_negative:   True for questions whose answer is not in the corpus.
        query_id:      Gold record id (for the per-query log).
    """

    answer: str
    reference: str = ""
    question: str = ""
    gold_node_ids: set[str] = field(default_factory=set)
    cited_chunks: list[set[str]] = field(default_factory=list)
    context: str = ""
    category: str = ""
    is_negative: bool = False
    query_id: str = ""

    def __post_init__(self) -> None:
        self.gold_node_ids = set(self.gold_node_ids)
        self.cited_chunks = [set(c) for c in self.cited_chunks]


# ---------------------------------------------------------------------------
# Citation parsing + metrics (deterministic)
# ---------------------------------------------------------------------------

def parse_citations(answer: str, num_sources: int) -> set[int]:
    """Extract valid ``[i]`` source indices (1-based) from the answer.

    Persian digits are normalised first; indices outside ``1..num_sources``
    (hallucinated references) are dropped.
    """
    normalised = answer.translate(_DIGIT_MAP)
    found = {int(m) for m in _CITATION_RE.findall(normalised)}
    return {i for i in found if 1 <= i <= num_sources}


def _cited_nodes(sample: GenSample) -> set[str]:
    cited: set[str] = set()
    for chunk in sample.cited_chunks:
        cited |= chunk
    return cited


def citation_recall(sample: GenSample) -> float:
    """Node-level: gold nodes covered by the cited chunks / |gold|."""
    if not sample.gold_node_ids:
        return 0.0
    return len(sample.gold_node_ids & _cited_nodes(sample)) / len(sample.gold_node_ids)


def citation_precision(sample: GenSample) -> float:
    """Chunk-level: cited chunks that hit ≥1 gold node / #cited chunks."""
    if not sample.cited_chunks:
        return 0.0
    relevant = sum(1 for c in sample.cited_chunks if c & sample.gold_node_ids)
    return relevant / len(sample.cited_chunks)


def citation_f1(sample: GenSample) -> float:
    """Harmonic mean of node-recall and chunk-precision."""
    p, r = citation_precision(sample), citation_recall(sample)
    return 2 * p * r / (p + r) if (p + r) > 0 else 0.0


# ---------------------------------------------------------------------------
# ROUGE-L (deterministic, injected tokeniser)
# ---------------------------------------------------------------------------

def _lcs_length(a: Sequence[str], b: Sequence[str]) -> int:
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    for x in a:
        curr = [0] * (len(b) + 1)
        for j, y in enumerate(b, 1):
            curr[j] = prev[j - 1] + 1 if x == y else max(prev[j], curr[j - 1])
        prev = curr
    return prev[-1]


def rouge_l(answer: str, reference: str,
            tokenize: Callable[[str], list[str]] = str.split,
            normalize: Optional[Callable[[str], str]] = None) -> float:
    """ROUGE-L F1 over tokens from ``tokenize`` (default whitespace).

    Both strings are first passed through ``normalize`` (when given) so Persian
    orthographic variants — Arabic «ي/ك» vs Persian «ی/ک», ZWNJ/half-space —
    don't deflate the lexical score; the runner injects ``pipeline.normalize_text``
    (the same normaliser the corpus saw).  The runner also passes a hazm word
    tokeniser; the whitespace + no-op defaults keep this function dependency-free
    for tests.
    """
    if normalize is not None:
        answer, reference = normalize(answer), normalize(reference)
    a, b = tokenize(answer), tokenize(reference)
    if not a or not b:
        return 0.0
    lcs = _lcs_length(a, b)
    if lcs == 0:
        return 0.0
    precision, recall = lcs / len(a), lcs / len(b)
    return 2 * precision * recall / (precision + recall)


# ---------------------------------------------------------------------------
# Abstention (dynamic: substring | llm_judge)
# ---------------------------------------------------------------------------

def _normalise(text: str) -> str:
    return _WS_RE.sub(" ", text.replace("‌", " ")).strip()


_ABSTENTION_PROMPT = (
    "آیا متنِ زیر اعلام می‌کند که پاسخ در مستندات موجود نیست یا اطلاعاتِ کافی "
    "وجود ندارد؟ فقط «بله» یا «خیر» را بنویس.\n\n[متن]\n{answer}\n\nجواب:"
)


def is_abstention(
    answer: str,
    *,
    mode: str = "substring",
    judge: Optional[BaseJudge] = None,
    phrases: Sequence[str] = DEFAULT_ABSTENTION_PHRASES,
    normalize: Optional[Callable[[str], str]] = None,
) -> bool:
    """Whether ``answer`` declines to answer (no info in the corpus).

    ``mode="substring"`` matches the fixed abstention phrase(s) deterministically
    (both answer and phrases are run through ``normalize`` first, so an Arabic
    «ي» in «يافت نشد» still matches the Persian canned phrase); ``mode="llm_judge"``
    asks the injected judge.  Switching modes lets us fall back to the judge if
    the model drifts from the canned wording.
    """
    if mode == "substring":
        prep = (lambda s: _normalise(normalize(s))) if normalize else _normalise
        norm = prep(answer)
        return any(prep(p) in norm for p in phrases)
    if mode == "llm_judge":
        if judge is None:
            raise ValueError("abstention_mode='llm_judge' requires a judge")
        return _parse_yes_no(judge.complete(_ABSTENTION_PROMPT.format(answer=answer)))
    raise ValueError(f"unknown abstention_mode: {mode!r}")


# ---------------------------------------------------------------------------
# Judge-scored metrics (1–5) — rubric prompts in Persian, score parsed
# ---------------------------------------------------------------------------

_FAITHFULNESS_PROMPT = (
    "تو یک ارزیابِ بی‌طرف هستی. فقط بر اساس [مستندات]، میزانِ پشتیبانیِ [پاسخ] "
    "را با عددی از ۱ (کاملاً بی‌پشتوانه/توهم) تا ۵ (کاملاً مستند) ارزیابی کن. "
    "فقط همان عدد را بنویس.\n\n[مستندات]\n{context}\n\n[پاسخ]\n{answer}\n\nنمره (۱ تا ۵):"
)
_CORRECTNESS_PROMPT = (
    "تو یک ارزیابِ بی‌طرف هستی. میزانِ هم‌خوانیِ [پاسخ] با [پاسخ مرجع] برای "
    "[سوال] را با عددی از ۱ (کاملاً نادرست) تا ۵ (کاملاً درست) بده. فقط عدد.\n\n"
    "[سوال] {question}\n[پاسخ مرجع] {reference}\n[پاسخ] {answer}\n\nنمره (۱ تا ۵):"
)
_RELEVANCE_PROMPT = (
    "میزانِ مرتبط‌بودنِ [پاسخ] به [سوال] را با عددی از ۱ تا ۵ بده. فقط عدد.\n\n"
    "[سوال] {question}\n[پاسخ] {answer}\n\nنمره (۱ تا ۵):"
)


def _parse_score(text: str, lo: int = 1, hi: int = 5) -> Optional[float]:
    """First integer in ``[lo, hi]`` found in ``text`` (Persian digits ok)."""
    for token in re.findall(r"\d+", text.translate(_DIGIT_MAP)):
        value = int(token)
        if lo <= value <= hi:
            return float(value)
    return None


def _parse_yes_no(text: str) -> bool:
    norm = _normalise(text)
    if any(w in norm for w in ("بله", "بلی", "آره", "yes", "true")):
        return True
    return False


def faithfulness(sample: GenSample, judge: BaseJudge) -> Optional[float]:
    return _parse_score(judge.complete(
        _FAITHFULNESS_PROMPT.format(context=sample.context, answer=sample.answer)))


def correctness(sample: GenSample, judge: BaseJudge) -> Optional[float]:
    return _parse_score(judge.complete(_CORRECTNESS_PROMPT.format(
        question=sample.question, reference=sample.reference, answer=sample.answer)))


def answer_relevance(sample: GenSample, judge: BaseJudge) -> Optional[float]:
    return _parse_score(judge.complete(
        _RELEVANCE_PROMPT.format(question=sample.question, answer=sample.answer)))


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def _mean(values: Iterable[Optional[float]]) -> float:
    nums = [v for v in values if v is not None]
    return sum(nums) / len(nums) if nums else 0.0


def _score_sample(
    sample: GenSample,
    judge: Optional[BaseJudge],
    *,
    abstention_mode: str,
    abstention_phrases: Sequence[str],
    tokenize: Callable[[str], list[str]],
    normalize: Optional[Callable[[str], str]],
    run_judge: bool,
) -> dict:
    """Compute every metric for one sample exactly once (judge called per metric)."""
    abstained = is_abstention(sample.answer, mode=abstention_mode, judge=judge,
                              phrases=abstention_phrases, normalize=normalize)
    rec: dict = {
        "id": sample.query_id,
        "category": sample.category,
        "is_negative": sample.is_negative,
        "abstained": abstained,
    }
    if sample.is_negative:
        return rec

    rec["citation_recall"] = citation_recall(sample)
    rec["citation_precision"] = citation_precision(sample)
    rec["citation_f1"] = citation_f1(sample)
    rec["rouge_l"] = rouge_l(sample.answer, sample.reference, tokenize, normalize) \
        if sample.reference else None
    if run_judge:
        if judge is None:
            raise ValueError("run_judge=True requires a judge")
        rec["faithfulness"] = faithfulness(sample, judge)
        rec["answer_relevance"] = answer_relevance(sample, judge)
        rec["correctness"] = correctness(sample, judge) if sample.reference else None
    return rec


_POS_METRICS = ("citation_recall", "citation_precision", "citation_f1",
                "rouge_l", "faithfulness", "answer_relevance", "correctness")


def _aggregate(records: list[dict]) -> dict:
    out: dict = {"n": len(records)}
    for key in _POS_METRICS:
        if any(key in r for r in records):
            out[key] = _mean(r.get(key) for r in records)
    return out


def evaluate_full(
    samples: Iterable[GenSample],
    judge: Optional[BaseJudge] = None,
    *,
    abstention_mode: str = "substring",
    abstention_phrases: Sequence[str] = DEFAULT_ABSTENTION_PHRASES,
    tokenize: Optional[Callable[[str], list[str]]] = None,
    normalize: Optional[Callable[[str], str]] = None,
    run_judge: bool = True,
) -> dict:
    """Score all samples; return overall + per-category + negative-honesty.

    ``normalize`` (e.g. ``pipeline.normalize_text``) is applied to both sides of
    the lexical comparisons (ROUGE-L and substring abstention) so Persian
    orthographic variants don't distort them; it defaults to a no-op.

    Result shape (JSON-ready)::

        {"overall": {...}, "by_category": {cat: {...}},
         "negatives": {"n", "abstention_rate", "false_abstention_rate"},
         "abstention_mode": str, "per_query": [ ... ]}
    """
    tokenize = tokenize or str.split
    records = [
        _score_sample(s, judge, abstention_mode=abstention_mode,
                      abstention_phrases=abstention_phrases,
                      tokenize=tokenize, normalize=normalize, run_judge=run_judge)
        for s in samples
    ]
    positives = [r for r in records if not r["is_negative"]]
    negatives = [r for r in records if r["is_negative"]]

    categories = sorted({r["category"] for r in positives if r["category"]})
    return {
        "abstention_mode": abstention_mode,
        "overall": _aggregate(positives),
        "by_category": {c: _aggregate([r for r in positives if r["category"] == c])
                        for c in categories},
        "negatives": {
            "n": len(negatives),
            "abstention_rate": _mean(1.0 if r["abstained"] else 0.0 for r in negatives),
            "false_abstention_rate": _mean(
                1.0 if r["abstained"] else 0.0 for r in positives),
        },
        "per_query": records,
    }
