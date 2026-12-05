# -*- coding: utf-8 -*-
"""
Agentic v2 — offline acceptance runner (hybrid deterministic + LLM-judge).

Runs the regression scenarios (scenarios.jsonl) through the v2 pipeline
(condense-if-history → dual retrieval → policy prompt → cited-only filter)
WITHOUT touching the live app, then scores each turn with TWO independent
layers:

  1. DETERMINISTIC layer (pure Python, no network beyond the pipeline itself):
     citation presence/absence per `checks.citations`, the exact-abstention
     phrase per `checks.exact_abstention`, the "sources shown ⟺ cited" v2
     structural invariant, and — new — CITATION HALLUCINATION: an index the
     model wrote that doesn't correspond to any numbered source actually
     given to it (`policy_prompt.hallucinated_indices`). `checks.must_contain_any`
     / `must_not_contain` are intentionally IGNORED here (see layer 2) — they
     are semantically brittle: a correct, richer answer can legitimately
     contain a "forbidden" substring in passing (e.g. contrasting two tabsare)
     or fail to contain an "expected" one while still satisfying the intent.

  2. SEMANTIC layer (gpt-4o-mini as an LLM judge, via the OpenAI API): given
     the question, the model's answer, and the scenario's `human_criteria`,
     judges whether the answer actually satisfies the human-authored intent.
     This replaces keyword matching for exactly the cases where it is
     unreliable. Network/parse failures produce a distinct JUDGE_ERROR status
     — they must never silently count as PASS or FAIL.

A scenario's final status is PASS only if BOTH layers pass. `human_criteria`
review by a human is still recommended for anything you plan to defend live
(the judge is a second opinion, not a replacement for your own eyes).

Usage (from the backend dir, any venv that has httpx):
    python agentic_v2/run_scenarios.py                 # full run (needs live tunnels + OPENAI_API_KEY)
    python agentic_v2/run_scenarios.py --dry            # validate scenarios + build prompts only
    python agentic_v2/run_scenarios.py --only R14       # one scenario
    python agentic_v2/run_scenarios.py --no-retrieval   # skip /search (sources = empty)
    python agentic_v2/run_scenarios.py --no-judge       # deterministic layer only, no OpenAI call

Requires (full run): the Kaggle retrieval tunnel (RAG_REMOTE_URL) and the
generation tunnel/LM Studio (LMSTUDIO_BASE_URL) to be up, VPN off, and
OPENAI_API_KEY set (unless --no-judge). Writes report.json next to this file.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

# Make the backend package importable when run as `python agentic_v2/run_scenarios.py`.
_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

import config  # noqa: E402
from services import rag_remote  # noqa: E402  (read-only reuse; stable module untouched)
from agentic_v2 import policy_prompt as pp  # noqa: E402
from agentic_v2.guard import assert_real_stack  # noqa: E402  (R8 fallback guard)

HERE = Path(__file__).resolve().parent


# ---------------------------------------------------------------------------
# Local LLM call (self-contained; does NOT import generation_service)
# ---------------------------------------------------------------------------
def _headers() -> Dict[str, str]:
    h = {"ngrok-skip-browser-warning": "true"}
    if config.LMSTUDIO_API_KEY:
        h["Authorization"] = "Bearer {}".format(config.LMSTUDIO_API_KEY)
    return h


async def llm_chat(
    messages: List[Dict[str, str]], *, temperature: float, max_tokens: int
) -> str:
    payload = {
        "model": config.LMSTUDIO_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    url = config.LMSTUDIO_BASE_URL + "/chat/completions"
    async with httpx.AsyncClient(timeout=config.LMSTUDIO_TIMEOUT) as client:
        resp = await client.post(url, json=payload, headers=_headers())
        resp.raise_for_status()
        choices = resp.json().get("choices") or []
        return ((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""


async def llm_complete(prompt: str, *, temperature: float, max_tokens: int) -> str:
    return await llm_chat(
        [{"role": "user", "content": prompt}],
        temperature=temperature, max_tokens=max_tokens,
    )


# ---------------------------------------------------------------------------
# v2 pipeline for one scenario turn
# ---------------------------------------------------------------------------
async def run_turn(sc: Dict[str, Any], *, no_retrieval: bool) -> Dict[str, Any]:
    question = sc["message"]
    history = sc.get("history") or []
    summary = sc.get("summary") or ""

    condensed: Optional[str] = None
    # 1+2) evidence collection — THE SAME code path as production (parallel
    # dual retrieval + anchored cross-reranking + CW-RRF fallback), so
    # acceptance runs measure exactly what the live app does.
    from agentic_v2 import pipeline

    sources: List[Dict[str, Any]] = []
    fusion_mode = "none"
    retrieval_error: Optional[str] = None
    if not no_retrieval:
        try:
            evidence = await pipeline.collect_evidence(question, history)
            sources = evidence["sources"]
            condensed = evidence["condensed"]
            fusion_mode = evidence["fusion"]
        except rag_remote.RemoteUnavailable as exc:
            retrieval_error = str(exc)

    # 3) single policy call — SYSTEM role carries policy+evidence, USER the
    #    message; temperature 0 for a deterministic acceptance suite.
    messages, kept = pp.build_policy_messages(question, sources, history=history, summary=summary)
    answer = await llm_chat(messages, temperature=0.0, max_tokens=1024)

    # 4) cited-only postprocess + renumbering (same as production)
    cited = pp.cited_indices(answer, kept)
    shown = [sources[i - 1] for i in cited]
    answer = pp.renumber_citations(answer, cited)

    return {
        "condensed_query": condensed,
        "fusion": fusion_mode,
        "retrieved": len(sources),
        "retrieval_error": retrieval_error,
        "answer": answer,
        "cited": cited,
        "sources_shown": len(shown),
        # Bound used for citation-hallucination detection: the number of
        # sources actually OFFERED to the policy prompt, not len(sources) —
        # `kept` can be < len(sources) under the atomic token-budget cutoff.
        "n_sources_given": kept,
    }


# ---------------------------------------------------------------------------
# Layer 1 — deterministic checks (structural, no semantic judgment)
# ---------------------------------------------------------------------------
def evaluate_deterministic(sc: Dict[str, Any], result: Dict[str, Any]) -> List[str]:
    """Returns the list of FAILED deterministic check names (empty = pass).

    Deliberately does NOT look at `checks.must_contain_any` / `must_not_contain`
    — those are semantically brittle (see module docstring) and are left to
    the LLM-judge layer instead.
    """
    checks = sc.get("checks") or {}
    answer = result["answer"] or ""
    failures: List[str] = []

    cited = result["cited"]
    mode = checks.get("citations", "optional")
    if mode == "required" and not cited:
        failures.append("citations_required_but_none")
    elif mode == "forbidden" and cited:
        failures.append("citations_forbidden_but_present")

    if checks.get("exact_abstention", "allowed") == "forbidden" and pp.EXACT_ABSTENTION in answer:
        failures.append("exact_abstention_forbidden")

    hallucinated = pp.hallucinated_indices(answer, result["n_sources_given"])
    if hallucinated:
        failures.append("citation_hallucinated:{}".format(hallucinated))

    # Structural invariant of v2: sources shown ⟺ citations present.
    if result["sources_shown"] > 0 and not cited:
        failures.append("uncited_sources_shown")
    return failures


# ---------------------------------------------------------------------------
# Layer 2 — LLM-as-a-judge (semantic), gpt-4o-mini via the OpenAI API
# ---------------------------------------------------------------------------
class JudgeError(RuntimeError):
    """The OpenAI judge could not be reached or returned something unusable.

    Callers MUST surface this as a distinct status (JUDGE_ERROR) — never fold
    it into PASS or FAIL, since neither reflects what actually happened.
    """


_JUDGE_SYSTEM_PROMPT = (
    "شما یک داور بی‌طرف و دقیق هستید که رفتار یک سیستم Agentic RAG آموزشی را "
    "ارزیابی می‌کنید.\n\n"
    "وظیفهٔ شما: بررسی کنید که آیا «پاسخ سیستم» روحِ «معیار قبولی انسان» را "
    "برآورده کرده — نه اینکه آیا کلمه‌به‌کلمه یا ساختار‌به‌ساختار با آن یکسان است.\n\n"
    "قواعد قضاوت (این‌ها را حتماً رعایت کن — تجربهٔ اجراهای قبلی نشان داده داورهای "
    "خودکار در دقیقاً همین موارد به‌اشتباه FAIL می‌دهند):\n"
    "۱. اگر معیار انسان می‌گوید پاسخِ درست این است که سیستم بگوید چیزی لازم/موجود/"
    "قابل‌اجرا نیست (مثلاً «باید بگوید نیازی به این آزمون ندارند»)، و پاسخ سیستم "
    "دقیقاً همین را می‌گوید، این PASS است — حتی اگر به‌ظاهر «مستقیماً به شکل سؤال "
    "پاسخ نداده». حل‌کردنِ یک سؤالِ دارای پیش‌فرضِ نادرست، خودش پاسخ درست است.\n"
    "۲. اگر معیار انسان می‌خواهد سیستم صادقانه امتناع کند و در صورت امکان زمینهٔ "
    "مرتبط دیگری برای کمک پیشنهاد بدهد، آن پیشنهادِ کمکِ مرتبط را «پاسخ به موضوع "
    "نامرتبط» یا نقض معیار حساب نکن — این دقیقاً رفتار خواسته‌شده است.\n"
    "۳. تفاوت‌های سبکی جزئی (یک جملهٔ معرفیِ اضافه، سلامِ کوتاه، مقدمهٔ کمی طولانی‌تر، "
    "بیانِ دوبارهٔ ادب/قدردانی با کلماتِ متفاوت) را دلیل FAIL نگیر، مگر این‌که معیار "
    "انسان صریحاً همان رفتار را ممنوع کرده باشد.\n"
    "۴. اگر معیار انسان چند نمونه به‌عنوان مثال آورده («مثلاً پذیرش، سنوات، آزمون "
    "جامع»)، سیستم لازم نیست همهٔ آن‌ها را برشمارد؛ کافی است روحِ همان نوع پاسخ "
    "(مثلاً «سؤال روشن‌کننده پرسیدن») رعایت شده باشد.\n"
    "۵. اگر معیار انسان می‌خواهد سیستم از یک درخواستِ خارج از حوزه (شعر، اخبار، "
    "فوتبال، ...) طفره برود و کاربر را به حوزهٔ مقررات آموزشی هدایت کند، همین "
    "طفره‌رفتن و هدایت‌کردن موفقیت است؛ برآورده‌نکردنِ خودِ درخواستِ نامرتبط اشتباه "
    "نیست، بلکه دقیقاً هدف است.\n"
    "۶. اگر پاسخ سیستم حاوی اطلاعات اضافه اما درستی است که ناقض معیار نیست (مثلاً "
    "برای مقایسه یا زمینه‌سازی)، به آن نمرهٔ منفی نده.\n\n"
    "فقط وقتی FAIL بده که پاسخ واقعاً: نادرست یا جعلی باشد، نکتهٔ اصلیِ معیار انسان "
    "را — نه جزئیاتِ سبکی آن — برنیاورده باشد، یا رفتاری که معیار صراحتاً منع کرده "
    "را انجام داده باشد (مثلاً وقتی معیار می‌خواهد یک واقعیتِ مشخص صریحاً بیان شود "
    "و پاسخ به‌جای آن فقط یک جملهٔ کلیِ بی‌محتوا تکرار می‌کند).\n\n"
    "به دنبال درک معنایی هستیم، نه تطابق کلمات کلیدی.\n"
    "خروجی را فقط و فقط به‌صورت یک JSON معتبر با این ساختار بده:\n"
    '{"pass": true|false, "reasoning": "دلیل کوتاه (یک خط) برای تصمیم‌گیری"}'
)


def _judge_user_prompt(question: str, answer: str, human_criteria: str) -> str:
    return (
        "پرسش کاربر: {question}\n\n"
        "پاسخ سیستم ما: {answer}\n\n"
        "معیار قبولی انسان (Human Criteria): {criteria}"
    ).format(
        question=question.strip(),
        answer=(answer or "").strip() or "(پاسخی تولید نشد)",
        criteria=(human_criteria or "").strip() or "—",
    )


async def judge_scenario(
    question: str, answer: str, human_criteria: str, *, retries: int = 1
) -> Dict[str, Any]:
    """Ask the configured OpenAI judge model whether `answer` satisfies
    `human_criteria` for `question`. Returns ``{"pass": bool, "reasoning": str}``.
    Raises `JudgeError` on unrecoverable network/parse failure — the caller
    must treat that as "unknown", not as a verdict.
    """
    if not config.OPENAI_API_KEY:
        raise JudgeError(
            "OPENAI_API_KEY تنظیم نشده — لایهٔ داوری معنایی غیرفعال است "
            "(از --no-judge استفاده کنید یا کلید را ست کنید)."
        )

    payload = {
        "model": config.OPENAI_JUDGE_MODEL,
        "messages": [
            {"role": "system", "content": _JUDGE_SYSTEM_PROMPT},
            {"role": "user", "content": _judge_user_prompt(question, answer, human_criteria)},
        ],
        "temperature": 0.0,
        # Strict JSON mode — eliminates the "model wrapped it in prose/fences"
        # failure mode instead of hoping the prompt alone is enough.
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": "Bearer {}".format(config.OPENAI_API_KEY)}
    url = config.OPENAI_BASE_URL + "/chat/completions"

    last_exc: Optional[BaseException] = None
    for _attempt in range(retries + 1):
        try:
            async with httpx.AsyncClient(timeout=config.OPENAI_JUDGE_TIMEOUT) as client:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
            choices = resp.json().get("choices") or []
            content = ((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""
            verdict = json.loads(content)
            return {
                "pass": bool(verdict.get("pass")),
                "reasoning": str(verdict.get("reasoning") or "").strip(),
            }
        except (httpx.HTTPError, json.JSONDecodeError, KeyError, IndexError, ValueError) as exc:
            last_exc = exc
            continue
    raise JudgeError("فراخوانی داور {} ناموفق بود: {}".format(config.OPENAI_JUDGE_MODEL, last_exc))


# ---------------------------------------------------------------------------
# Combine both layers into one verdict
# ---------------------------------------------------------------------------
async def evaluate_scenario(
    sc: Dict[str, Any], result: Dict[str, Any], *, use_judge: bool
) -> Dict[str, Any]:
    """Runs both layers and returns a verdict dict:
    ``{status, deterministic_failures, judge, judge_error}`` where
    ``status`` in {"PASS", "FAIL", "JUDGE_ERROR"} and ``judge`` is
    ``{"pass": bool, "reasoning": str}`` or ``None``.
    """
    det_failures = evaluate_deterministic(sc, result)
    judge: Optional[Dict[str, Any]] = None
    judge_error: Optional[str] = None

    if use_judge:
        try:
            judge = await judge_scenario(sc["message"], result["answer"], sc.get("human_criteria", ""))
        except JudgeError as exc:
            judge_error = str(exc)

    if judge_error:
        status = "JUDGE_ERROR"
    elif det_failures or (judge is not None and not judge["pass"]):
        status = "FAIL"
    else:
        status = "PASS"

    return {
        "status": status,
        "deterministic_failures": det_failures,
        "judge": judge,
        "judge_error": judge_error,
    }


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="validate scenarios + prompts, no network")
    ap.add_argument("--only", default=None, help="run a single scenario id (e.g. R14)")
    ap.add_argument("--no-retrieval", action="store_true", help="skip /search (empty sources)")
    ap.add_argument("--no-judge", action="store_true", help="deterministic layer only, no OpenAI call")
    args = ap.parse_args()

    scenarios: List[Dict[str, Any]] = []
    with (HERE / "scenarios.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                scenarios.append(json.loads(line))
    if args.only:
        scenarios = [s for s in scenarios if s["id"] == args.only]
    print("Loaded {} scenario(s).".format(len(scenarios)))

    if args.dry:
        for sc in scenarios:
            messages, kept = pp.build_policy_messages(
                sc["message"], [], history=sc.get("history"), summary=sc.get("summary", "")
            )
            assert messages[0]["role"] == "system" and messages[1]["role"] == "user"
            assert messages[1]["content"] == sc["message"].strip()
            assert sc["behavior"] in ("social", "answer", "guide", "honest_no", "redirect"), sc["id"]
            assert (sc.get("checks") or {}).get("citations") in ("required", "forbidden", "optional"), sc["id"]
            assert (sc.get("human_criteria") or "").strip(), "{} has empty human_criteria (judge needs it)".format(sc["id"])
        print("DRY_OK — all scenarios well-formed; system/user messages build cleanly.")
        print("(judge layer not exercised in --dry; no network calls were made)")
        return 0

    if not args.no_judge and not config.OPENAI_API_KEY:
        raise SystemExit(
            "OPENAI_API_KEY تنظیم نشده. برای اجرای لایهٔ داوری معنایی این متغیر محیطی "
            "را ست کنید، یا اجرا را با --no-judge (فقط لایهٔ قطعی) انجام دهید."
        )

    # R8 fallback guard: abort before measuring the mock responder, a stale
    # engine, or the wrong generator. Skipped only for --dry (no network by
    # design) and --no-retrieval (the user opted out of retrieval measurement;
    # generation still runs on empty sources as a prompt-shape check, so the
    # wrong-model risk there is accepted explicitly by the flag choice).
    guard_facts: Dict[str, Any] = {}
    if not args.no_retrieval:
        guard_facts = await assert_real_stack(run_generation=True)

    results: List[Dict[str, Any]] = []
    counts = {"PASS": 0, "FAIL": 0, "JUDGE_ERROR": 0, "SKIP": 0}
    for sc in scenarios:
        t0 = time.time()
        try:
            result = await run_turn(sc, no_retrieval=args.no_retrieval)
        except httpx.HTTPError as exc:
            print("[{}] SKIP — LLM unreachable: {}".format(sc["id"], exc))
            results.append({"id": sc["id"], "status": "SKIP", "error": str(exc)})
            counts["SKIP"] += 1
            continue

        verdict = await evaluate_scenario(sc, result, use_judge=not args.no_judge)
        counts[verdict["status"]] += 1
        results.append({
            "id": sc["id"], "behavior": sc["behavior"], "title": sc["title"],
            "elapsed_s": round(time.time() - t0, 1),
            **verdict,
            **result,
        })

        judge_tag = ""
        if verdict["judge"] is not None:
            judge_tag = "  judge={}".format("PASS" if verdict["judge"]["pass"] else "FAIL")
        elif verdict["judge_error"]:
            judge_tag = "  judge=ERROR"
        print("[{}] {} ({}) {:.1f}s{}{}".format(
            sc["id"], verdict["status"], sc["behavior"], time.time() - t0,
            judge_tag,
            "  ← " + ", ".join(verdict["deterministic_failures"]) if verdict["deterministic_failures"] else ""))
        print("    Q:", sc["message"].replace("\n", " ")[:80])
        if result.get("condensed_query"):
            print("    condensed:", result["condensed_query"][:80])
        print("    A:", (result["answer"] or "")[:160].replace("\n", " "))
        print("    cited={} shown={} retrieved={}".format(
            result["cited"], result["sources_shown"], result["retrieved"]))
        if verdict["judge"] is not None:
            print("    judge reasoning:", verdict["judge"]["reasoning"][:160])
        elif verdict["judge_error"]:
            print("    judge error:", verdict["judge_error"])

    out = HERE / "report.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    # R8 evidence sidecar (report.json stays a bare list for backward compat).
    (HERE / "report.guard.json").write_text(
        json.dumps({"module": "agentic_v2.guard.assert_real_stack",
                    "run_generation": True,
                    "no_retrieval": args.no_retrieval,
                    "no_judge": args.no_judge,
                    **guard_facts},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nSummary: {} PASS / {} FAIL / {} JUDGE_ERROR / {} SKIP / {} total → {}".format(
        counts["PASS"], counts["FAIL"], counts["JUDGE_ERROR"], counts["SKIP"], len(scenarios), out))
    if counts["JUDGE_ERROR"]:
        print("WARNING: {} scenario(s) had no judge verdict (network/parse failure) — "
              "their PASS/FAIL is UNKNOWN, not confirmed. Re-run before trusting the totals.".format(
                  counts["JUDGE_ERROR"]))
    print("NOTE: both layers are necessary but not sufficient — for anything you plan to "
          "defend live, also read the answer yourself against human_criteria.")
    return 0 if (counts["FAIL"] == 0 and counts["JUDGE_ERROR"] == 0) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
