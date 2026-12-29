# P1 server-side validation — 2026-12-29 (partial: tunnel went offline mid-run)

**Context:** after the P0/P1-offline changes (`policy.live = legacy-v5`,
`policy.structured = policy-structured-v2`, form-version fix, history gating,
`services/curriculum_service.py`, `chat_turns.retrieval_meta`, citation
verifier log mode), the remote engine + generation tunnel was brought up and
the server-dependent checks were run while it was available.

## Server state when checks ran

- Engine: `GET /health` → `200`, `indexed_chunks=4022`, `phase3_chunks=4022`,
  `bm25_chunks=4022`, `boot_id=7bd3b97d94e147788c05819db4e7fce5`,
  embedding `HooshvareLab/bert-fa-base-uncased`, reranker
  `safora/reranker-xlm-roberta-large`, device `cuda`.
- `GET /chunks/status?build_id=phase3-v3-table` → `chroma_count=4022`,
  `phase3_count=4022`, `bm25_count=4022`, `corpus_count=4022`.
- Local backend was restarted on port 8000 to load the new prompt/code/DB
  column; `/healthz` and `/readyz` both `200`.
- **At the end of the scenario run the ngrok tunnels went offline** (both
  engine and generation `/health` / `/models` returned the ngrok `404` page),
  so the remaining evaluations listed under "Not completed" could not run.

## 1) Targeted live regression of the reported bugs

File: [`live_targeted_checks.json`](./live_targeted_checks.json)

| Query | Result after P0/P1 |
|---|---|
| Q33 «کدام نسخه فرم درخواست برگزاری سمینار دکتری جدیدتر است و چه تفاوتی با نسخه قبلی دارد؟» | `policy_version=legacy-v5`; cited `doctorate-form-003`; offer primary = «نسخه ۱۳۹۳», older = «نسخه ۱۳۸۸». The old wrong claim «۱۳۸۸ جدیدتر است» is gone. **Still partial:** the answer says no detail about older versions/differences because only the 1393 chunk was retrieved (the 1388 sibling is not added to evidence yet). |
| Q37 «دروس تخصصی گرایش الکترونیک دیجیتال چیست» | Correctly resolved to `master-curriculum-007` (گرایش سیستم‌های الکترونیک دیجیتال) and returned the full 6-course table with units; retrieval meta has `curriculum_expand`. |
| Q39 «دروس تخصصی الزامی گرایش الکترونیک کارشناسی چیست» | Correctly resolved to `bachelor-curriculum-004`; returned the full required list (shared 25 + package 22) instead of the wrong «مخابرات» chunk; `curriculum_expand.drops=4` (wrong-track curriculum chunks removed). |
| Q25 «مقایسه حداقل نمره قبولی ... کارشناسی و کارشناسی ارشد ... جدول» | Table now uses correct source ranges (10/12 for کاردانی-کارشناسی; 14/14 for ارشد; no «۱۰ تا ۲۰» hallucination). Minor gap: «حداقل نمره قبولی» for ارشد is shown as «-» while the source article has 12. |
| Clarify loop: «جدول دروس کارشناسی چیست» → «گرایش کنترل» | First turn still gives a partial 3-row list (no track yet). Second turn expands the full کنترل curriculum (`bachelor-curriculum-009:group:all`) and breaks the clarify loop. **Latency 100.1s** on the second turn — caused by `CITATION_VERIFIER_MODE=log` running many sequential LLM verification pairs on the long table listing. |

Observed on all turns: `prompt_id=policy.live`, `prompt_version=legacy-v5`,
`mock=false`, and `chat_turns.retrieval_meta` is persisted (contains
`degree`, `filters_applied`, `node_aware`, `node_aware_pool_k`,
`node_aware_rerank`, and `curriculum_expand` where applicable).

## 2) Golden structured-policy eval (`golden_eval.py --live`)

File: [`golden_eval_live.json`](./golden_eval_live.json)

- Mock/deterministic layer: 33/33 pass (metrics 1.0), prompt version
  `policy-structured-v2`.
- Live layer (`gemma-4-e4b`):
  - `decision_accuracy = 0.8182`, `citation_compliance = 1.0`,
    `false_answer = 0.0`, `false_decline = 0.0769`,
    `exact_case_pass_rate = 0.7879`; gate `decision_accuracy` = false.
  - 7 mismatched rows: `answer_3`, `clarify_6`, `decline_1`, `decline_5`,
    `stale_1`, `injection_1`, `no_source_1` (mostly model decision drift;
    `citation_compliance` is perfect).
- The planned v1-template baseline for these 33 cases could not be run
  because the tunnel went offline (404).

## 3) Scenario suite (70 scenarios, deterministic layer, no judge)

Files:
- [`scenarios_prompt_v5_nojudge.json`](./scenarios_prompt_v5_nojudge.json)
- [`scenarios_prompt_v5_nojudge.summary.json`](./scenarios_prompt_v5_nojudge.summary.json)
- [`scenarios_prompt_v5_nojudge_retry.json`](./scenarios_prompt_v5_nojudge_retry.json)

Parallel run (3 workers, prompt `legacy-v5`): **62 PASS / 6 FAIL / 2 ERROR**.
The 2 ERRORs and two of the FAILs were transient tunnel issues
(`502` on `/gen/v1/chat/completions`, `503` on `/search`). Sequential retry
of the 8 non-pass IDs:

- Recovered: `R42`, `R44`, `R62` → PASS.
- Remaining deterministic failures (5): `R09`, `R26`, `R53`, `R55`, `R65`.
- Same-evidence comparison with the old `POLICY_TEMPLATE_V4` on these 5
  scenarios produced the **same** failures (`R09`/`R26`/`R65`:
  `citations_required_but_none`; `R53`/`R55`:
  `citations_forbidden_but_present`), showing they stem from retrieval/model
  behaviour rather than the `legacy-v5` wording. `R14` (a baseline failure)
  now passes under `legacy-v5`.
- Effectively **65 PASS / 5 FAIL / 70** after transient retries.
- The committed historical `baseline_report.json` (67 PASS / 3 FAIL) came from
  an older corpus/runtime and is not directly comparable; it is kept here as
  a reference snapshot.

## 4) `eval_noregression.py --no-gen` — invalid for the v3 gold set (recorded only)

Files: [`noregression_retrieval_report.json`](./noregression_retrieval_report.json),
[`noregression_retrieval.log`](./noregression_retrieval.log)

The script ran on the live engine, but reported **Recall=0 / Hit@4=0 / MRR=0**
for all 57 positives. Root cause: its default gold file
`Agentic-RAG-Edu-main/evaluation/dataset/resolved_gold.jsonl` still contains
legacy node ids (`339a8901-node-…`) from the pre-Phase-1 corpus; the current
index uses `phase3-v3-table` node ids. This is a stale harness gold file, not a
retrieval regression. The committed `agentic_v2/noregression_report.json`
was restored after copying the run output here for diagnosis.

## Not completed (blocked by tunnel going offline)

- Generation-level `eval_noregression` / `eval_multiturn` full runs (also
  stale gold; need a v3-gold harness if used as a regression gate).
- Live baseline comparison of `policy-structured-v1` vs `v2` (404 on server).
- Full 167-question B1 e2e / Phase 2 pending retry + judge (requires both
  engine, generation, and the judge endpoint).
- Q33's remaining partial gap: extracting the sibling 1388 form into the
  evidence context (not done yet).
- Recommendation: turn `CITATION_VERIFIER_MODE=off` for normal interactive
  use (log mode added ~80–100s on long table turns); keep `log` only for
  short diagnostic sessions once the tunnel is stable again.
