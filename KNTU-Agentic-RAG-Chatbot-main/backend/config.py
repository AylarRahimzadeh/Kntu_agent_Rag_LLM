import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Loads backend/.env (if present) into the process environment before any
# os.environ.get() call below runs. Copy backend/.env.example → backend/.env
# and fill in the values you need; .env itself is gitignored.
load_dotenv(BASE_DIR / ".env")

# Phase 5: deployment can relocate state (and optionally use Postgres) purely
# through the environment. Defaults are byte-for-byte the previous behaviour.
DATA_DIR = Path(os.environ.get("KNTU_DATA_DIR", str(BASE_DIR))).expanduser()

# `DATABASE_URL` wins over the SQLite default. Examples:
#   sqlite:///D:/data/kntu_rag.db
#   postgresql+psycopg2://kntu:secret@127.0.0.1:5432/kntu
DATABASE_URL = os.environ.get("DATABASE_URL") or f"sqlite:///{DATA_DIR / 'kntu_rag.db'}"

UPLOAD_DIR = Path(os.environ.get("KNTU_UPLOAD_DIR", str(DATA_DIR / "uploaded_docs")))

# ---------------------------------------------------------------------------
# Phase 3 — admin knowledge-base browser.
#
# The frozen dataset lives next to the two application repos:
#   <project>/dataset-audit/manifest.csv
#   <project>/dataset-audit/knowledge/{articles,outline}.jsonl
#   <project>/final_database/<source_path>
#   <project>/final_database_md/assets/<image_path>
# Every path is overridable so a deployment can mount the dataset read-only
# elsewhere without changing code.
# ---------------------------------------------------------------------------
PROJECT_ROOT = BASE_DIR.parent.parent
DATASET_DIR = Path(
    os.environ.get("KNTU_DATASET_DIR", str(PROJECT_ROOT / "dataset-audit"))
).expanduser()
FINAL_DATABASE_DIR = Path(
    os.environ.get("KNTU_FINAL_DATABASE_DIR", str(PROJECT_ROOT / "final_database"))
).expanduser()
DATASET_MD_DIR = Path(
    os.environ.get("KNTU_DATASET_MD_DIR", str(PROJECT_ROOT / "final_database_md"))
).expanduser()
DATASET_ASSETS_DIR = DATASET_MD_DIR / "assets"
DATASET_MANIFEST = DATASET_DIR / "manifest.csv"
DATASET_ARTICLES = DATASET_DIR / "knowledge" / "articles.jsonl"
DATASET_OUTLINE = DATASET_DIR / "knowledge" / "outline.jsonl"
DATASET_CHUNKS = DATASET_DIR / "knowledge" / "chunks.jsonl"
DATASET_TABLE_CHUNKS = Path(
    os.environ.get(
        "KNTU_TABLE_CHUNKS",
        str(DATASET_DIR / "knowledge_table_v2" / "chunks_table.jsonl"),
    )
).expanduser()
DATASET_FORMS_REGISTRY = Path(
    os.environ.get(
        "KNTU_FORMS_REGISTRY",
        str(DATASET_DIR / "knowledge" / "forms_registry.json"),
    )
).expanduser()
DATASET_OVERRIDES = Path(
    os.environ.get(
        "KNTU_DATASET_OVERRIDES",
        str(DATASET_DIR / "knowledge" / "metadata_overrides.json"),
    )
).expanduser()

# Persisted, admin-editable RAG settings (mock — mirrors the engine's settings.yaml)
SETTINGS_FILE = Path(
    os.environ.get("KNTU_SETTINGS_FILE", str(DATA_DIR / "rag_settings.json"))
)

# Persisted user store. Seeded from DEMO_USERS on first run; mutations
# (password changes, profile edits, new accounts) are written back here so
# they survive a server restart during the demo.
USERS_FILE = Path(os.environ.get("KNTU_USERS_FILE", str(DATA_DIR / "users_state.json")))

# Tracks whether the documents need a full re-index (e.g. the admin switched the
# embedding model → the new model's collection is empty until "rebuild all").
INDEX_STATE_FILE = Path(
    os.environ.get("KNTU_INDEX_STATE_FILE", str(DATA_DIR / "index_state.json"))
)

ALLOWED_EXTENSIONS = {".md", ".pdf", ".txt", ".docx"}

# ---------------------------------------------------------------------------
# Gemini PDF→Markdown conversion (Phase 14 — ingested from the thesis MVP at
# D:\Thesis\MVP). The ingestion wizard's step 1 converts the uploaded PDF with
# the Gemini API instead of the earlier local pypdf path.
#
# Gemini is MANDATORY: it is the engine for every upload. There is no local
# fallback — if GEMINI_API_KEY is unset the conversion fails with a clear error
# (see services/gemini_converter.py). The key and proxy URL are read from the
# environment only and never hardcoded.
#
# GEMINI_PROXY_URL is the local outbound proxy the MVP used (v2rayN, default
# 127.0.0.1:10808). Set it empty to call Gemini directly.
# ---------------------------------------------------------------------------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_PROXY_URL = os.environ.get("GEMINI_PROXY_URL", "http://127.0.0.1:10808")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_TIMEOUT_SECONDS = int(os.environ.get("GEMINI_TIMEOUT_SECONDS", "90"))
GEMINI_RPM_LIMIT = int(os.environ.get("GEMINI_RPM_LIMIT", "15"))
GEMINI_TPM_LIMIT = int(os.environ.get("GEMINI_TPM_LIMIT", "250000"))
# Maximum upload size for the conversion, in megabytes. A single Gemini call
# accepts only a small inline payload, so the converter sends large PDFs in
# parts (see CONVERT_PART_* below); this ceiling is the whole-document limit.
CONVERT_MAX_FILE_SIZE_MB = int(os.environ.get("CONVERT_MAX_FILE_SIZE_MB", "128"))
# Page ceiling for a single document converted by Gemini. The converter splits
# a document into CONVERT_PART_MAX_PAGES-sized calls, so this only guards
# against pathological uploads, not the model's per-call context.
CONVERT_MAX_PAGES = int(os.environ.get("CONVERT_MAX_PAGES", "1000"))
# Per-call part limits. Gemini's inline request ceiling is ~20MB and a single
# response has a bounded output budget, so a part stays well below both: at
# most this many pages and roughly this many megabytes.
CONVERT_PART_MAX_PAGES = int(os.environ.get("CONVERT_PART_MAX_PAGES", "10"))
CONVERT_PART_MAX_MB = int(os.environ.get("CONVERT_PART_MAX_MB", "12"))


def gemini_enabled() -> bool:
    """True when a Gemini API key is configured.

    The wizard is mandatory-Gemini, so this only drives a clear startup warning;
    the conversion itself raises a descriptive error when the key is missing.
    """
    return bool(GEMINI_API_KEY)

# ---------------------------------------------------------------------------
# Demo users (Phase 1). Replace with a real users table + hashed passwords
# when authentication is wired to the production backend.
#
# admin_level:
#     "super"   → site-wide manager: can create / edit / disable any account,
#                 including other admins.
#     "faculty" → faculty education officer: can manage students, but cannot
#                 touch other admin accounts.
# (Field is ignored for role="student".)
# ---------------------------------------------------------------------------
DEMO_USERS = {
    "supervisor": {
        "password": os.environ.get("DEMO_PASSWORD_SUPERVISOR", "super123"),
        "role": "admin",
        "admin_level": "super",
        "name": "مدیر سامانه",
        "email": "system.admin@kntu.ac.ir",
        "id_code": "STAFF-1000",
        "faculty": "ستاد مرکزی",
        "active": True,
        "joined": "1403-06-15",
    },
    "admin": {
        "password": os.environ.get("DEMO_PASSWORD_ADMIN", "admin123"),
        "role": "admin",
        "admin_level": "faculty",
        "name": "مسئول آموزش — دانشکده برق",
        "email": "education.ee@kntu.ac.ir",
        "id_code": "STAFF-1001",
        "faculty": "مهندسی برق",
        "active": True,
        "joined": "1403-07-01",
    },
    "admin_cs": {
        "password": os.environ.get("DEMO_PASSWORD_ADMIN_CS", "cs123"),
        "role": "admin",
        "admin_level": "faculty",
        "name": "مسئول آموزش — دانشکده کامپیوتر",
        "email": "education.cs@kntu.ac.ir",
        "id_code": "STAFF-1002",
        "faculty": "مهندسی کامپیوتر",
        "active": True,
        "joined": "1403-07-05",
    },
    "student": {
        "password": os.environ.get("DEMO_PASSWORD_STUDENT", "student123"),
        "role": "student",
        "name": "دانشجو نمونه",
        "email": "student@email.kntu.ac.ir",
        "id_code": "40012345",
        "faculty": "مهندسی کامپیوتر",
        "active": True,
        "joined": "1403-07-10",
    },
    "sara": {
        "password": os.environ.get("DEMO_PASSWORD_SARA", "sara123"),
        "role": "student",
        "name": "سارا محمدی",
        "email": "s.mohammadi@email.kntu.ac.ir",
        "id_code": "40067890",
        "faculty": "مهندسی برق",
        "active": True,
        "joined": "1403-08-02",
    },
    "ali": {
        "password": os.environ.get("DEMO_PASSWORD_ALI", "ali123"),
        "role": "student",
        "name": "علی رضایی",
        "email": "a.rezaei@email.kntu.ac.ir",
        "id_code": "40054321",
        "faculty": "مهندسی کامپیوتر",
        "active": False,
        "joined": "1403-08-20",
    },
}

# Clickable example prompts shown on the empty chat state.
SUGGESTED_QUESTIONS = [
    "حداقل واحد لازم برای فارغ‌التحصیلی دوره کارشناسی چقدر است؟",
    "شرایط و سقف مجاز مرخصی تحصیلی چیست؟",
    "دانشجوی مشروط چه محدودیت‌هایی دارد و چند بار می‌توان مشروط شد؟",
    "نحوه و مهلت حذف اضطراری درس چگونه است؟",
    "مقررات انتقال و مهمان شدن در دانشگاه دیگر چیست؟",
    "حداکثر سنوات مجاز تحصیل در دوره کارشناسی چند نیمسال است؟",
]

# Default RAG engine settings — admin-editable through the settings page.
# These keys intentionally mirror the engine's config/settings.yaml so the
# panel doubles as a live view of the thesis pipeline configuration.
DEFAULT_RAG_SETTINGS = {
    "chunking_strategy": "adaptive",     # adaptive | hierarchical
    "chunking_mode": "auto",             # auto (min/overlap derived from max) | manual
    "max_chunk_tokens": 512,
    "min_chunk_tokens": 384,             # used only in manual mode
    "overlap_tokens": 64,                # used only in manual mode
    "retrieval_top_k": 8,
    "rerank_enabled": True,
    "rerank_top_k": 4,
    # hybrid-55 — the Phase-1 LOCKED finding (balanced weights maximise recall
    # under the reranker; dense-heavy 60/40 was superseded by the ablation).
    "dense_weight": 0.5,
    "sparse_weight": 0.5,
    "reranker_model": "safora/reranker-xlm-roberta-large",
    "embedding_model": "HooshvareLab/bert-fa-base-uncased",
    "agent_mode_default": "rag",         # rag | multi
    # --- Generation knobs (read LOCALLY for the LM Studio call, not by the
    # retrieval engine). Editable on the settings page. ---
    # Temperature 0 = the configuration the Agentic-V2 acceptance suite was
    # frozen at (deterministic policy behaviour). Admin-tunable.
    "temperature": 0.0,
    "max_tokens": 1024,                  # max answer length the LLM may produce
    # --- Agentic V2 (evidence-first pipeline) — laptop-side flag; toggled live
    # from the settings page for the defense-day A/B demo. ---
    "agentic_v2_enabled": True,
    # --- C1 evidence sufficiency gate. Supervisor-only toggle; default OFF.
    # When enabled, insufficient evidence becomes decline/clarify. Calibrate
    # before turning it on for users.
    "evidence_sufficiency_enabled": False,
}

# ---------------------------------------------------------------------------
# Remote RAG engine (Option A — remote retrieval service)
#
# The heavy pre-generation pipeline (embedding + hybrid retrieval + rerank)
# runs on a GPU host that exposes a small FastAPI wrapping the thesis
# RAGOrchestrator. This laptop-side backend is a *thin HTTP client*: it never
# loads a model. Generation is connected separately (LM Studio, local) in a
# later phase.
#
# Configure via environment so the URL/secret never live in the repo:
#     RAG_REMOTE_URL       e.g. https://abc123.ngrok-free.app  (empty = disabled)
#     RAG_REMOTE_API_KEY   optional bearer token for the tunnel
#     RAG_REMOTE_TIMEOUT   seconds (default 30)
#
# When RAG_REMOTE_URL is empty OR the service is unreachable, the backend
# transparently falls back to the built-in mock so the app still runs
# standalone for development and offline demos.
# ---------------------------------------------------------------------------
RAG_REMOTE_URL = os.environ.get("RAG_REMOTE_URL", "").rstrip("/")
RAG_REMOTE_API_KEY = os.environ.get("RAG_REMOTE_API_KEY", "")
RAG_REMOTE_TIMEOUT = float(os.environ.get("RAG_REMOTE_TIMEOUT", "30"))

# D3 — remote resilience. The tunnel (ngrok free) is the flakiest hop, so the
# client retries transport errors with jitter inside a fixed budget, then opens
# a circuit breaker instead of queueing more doomed calls. 0 disables a knob.
RAG_REMOTE_RETRIES = int(os.environ.get("RAG_REMOTE_RETRIES", "2"))
RAG_REMOTE_RETRY_BACKOFF = float(os.environ.get("RAG_REMOTE_RETRY_BACKOFF", "0.5"))
RAG_REMOTE_RETRY_MAX_DELAY = float(os.environ.get("RAG_REMOTE_RETRY_MAX_DELAY", "4"))
RAG_REMOTE_BREAKER_THRESHOLD = int(os.environ.get("RAG_REMOTE_BREAKER_THRESHOLD", "5"))
RAG_REMOTE_BREAKER_COOLDOWN = float(os.environ.get("RAG_REMOTE_BREAKER_COOLDOWN", "30"))

# Short-lived in-process cache for /search responses (repeated questions,
# retries and identical condensed queries). Invalidation is automatic on any
# settings/document mutation through rag_remote; TTL bounds engine-side changes.
RAG_SEARCH_CACHE_ENABLED = os.environ.get(
    "RAG_SEARCH_CACHE_ENABLED", "1"
).strip().lower() in ("1", "true", "yes", "on")
RAG_SEARCH_CACHE_TTL_SECONDS = float(
    os.environ.get("RAG_SEARCH_CACHE_TTL_SECONDS", "60")
)
RAG_SEARCH_CACHE_MAX_ENTRIES = int(
    os.environ.get("RAG_SEARCH_CACHE_MAX_ENTRIES", "256")
)

# Short-lived cache for the deterministic (temperature 0) condensation rewrite.
# The key is the exact rendered condense prompt, so different histories never
# collide; failures are never cached.
CONDENSE_CACHE_ENABLED = os.environ.get(
    "CONDENSE_CACHE_ENABLED", "1"
).strip().lower() in ("1", "true", "yes", "on")
CONDENSE_CACHE_TTL_SECONDS = float(
    os.environ.get("CONDENSE_CACHE_TTL_SECONDS", "300")
)
CONDENSE_CACHE_MAX_ENTRIES = int(
    os.environ.get("CONDENSE_CACHE_MAX_ENTRIES", "128")
)

# D3 — whole-turn deadline. 0 disables it. Sum of retrieval + generation on the
# GPU host can legitimately take a while, hence the generous default.
TURN_DEADLINE_SECONDS = float(os.environ.get("TURN_DEADLINE_SECONDS", "180"))

# D1: the two retrieval arms of the agentic pipeline skip the engine-side
# cross-encoder, because the client sends ONE batched /rerank over both arms.
# Set to 1 to restore the historical per-arm engine reranking.
DUAL_RETRIEVAL_ENGINE_RERANK = os.environ.get(
    "DUAL_RETRIEVAL_ENGINE_RERANK", "0"
).strip().lower() in ("1", "true", "yes", "on")

# Phase 2 — opt-in node-aware retrieval/reranking (default OFF preserves the
# Phase 1 behavior byte-for-byte).  When enabled, the agentic pipeline fetches
# a deeper hybrid candidate pool, reranks it via the remote /rerank endpoint
# with compact hierarchy-path context, and optionally applies a small node/entity
# intent boost and exact duplicate suppression.
NODE_AWARE_RETRIEVAL = os.environ.get(
    "NODE_AWARE_RETRIEVAL", "0"
).strip().lower() in ("1", "true", "yes", "on")
NODE_AWARE_POOL_K = int(os.environ.get("NODE_AWARE_POOL_K", "32"))
NODE_AWARE_PATH_CONTEXT = os.environ.get(
    "NODE_AWARE_PATH_CONTEXT", "1"
).strip().lower() in ("1", "true", "yes", "on")
NODE_AWARE_BOOST_ALPHA = float(os.environ.get("NODE_AWARE_BOOST_ALPHA", "0.05"))
NODE_AWARE_DEDUP = os.environ.get("NODE_AWARE_DEDUP", "path").strip().lower()

# Adaptive rerank budget (deterministic complexity classifier in query_router).
# Default OFF preserves the fixed Phase-2 pools byte-for-byte.  Rollback = set
# ADAPTIVE_RERANK_ENABLED=0 (or remove it) + restart kntu-backend.
ADAPTIVE_RERANK_ENABLED = os.environ.get(
    "ADAPTIVE_RERANK_ENABLED", "0"
).strip().lower() in ("1", "true", "yes", "on")
# Optional two-stage screening inside a single-arm node-aware rerank call:
# score a small screening prefix first, short-circuit when the top score is
# high and well separated, otherwise expand to the full pool.  Kept behind a
# flag so the default adaptive behaviour is a single batched /rerank call.
ADAPTIVE_RERANK_TWO_STAGE_ENABLED = os.environ.get(
    "ADAPTIVE_RERANK_TWO_STAGE_ENABLED", "0"
).strip().lower() in ("1", "true", "yes", "on")
RERANK_SIMPLE_POOL_K = max(1, int(os.environ.get("RERANK_SIMPLE_POOL_K", "8")))
RERANK_NORMAL_POOL_K = max(1, int(os.environ.get("RERANK_NORMAL_POOL_K", "12")))
RERANK_COMPLEX_POOL_K = max(1, int(os.environ.get("RERANK_COMPLEX_POOL_K", "20")))
RERANK_DUAL_MAX_PER_ARM = max(
    1, int(os.environ.get("RERANK_DUAL_MAX_PER_ARM", "8"))
)
RERANK_FOLLOWUP_SELF_POOL_K = max(
    1, int(os.environ.get("RERANK_FOLLOWUP_SELF_POOL_K", "9"))
)
# Fast path for truly dependent but elliptically worded follow-ups (e.g.
# «شرایطش چیه؟»): retrieve and rerank with the condensed query only (one arm,
# one rerank query) instead of dual-arm anchored scoring. Default OFF preserves
# the existing dual-arm behaviour. Rollback = 0 + restart kntu-backend.
ADAPTIVE_FOLLOWUP_SINGLE_ARM = os.environ.get(
    "ADAPTIVE_FOLLOWUP_SINGLE_ARM", "0"
).strip().lower() in ("1", "true", "yes", "on")
# Overlap the condensation LLM call with the raw-question retrieval arm on
# dual-arm follow-ups (same candidates/queries, lower wall-clock latency).
ADAPTIVE_FOLLOWUP_OVERLAP_CONDENSE = os.environ.get(
    "ADAPTIVE_FOLLOWUP_OVERLAP_CONDENSE", "0"
).strip().lower() in ("1", "true", "yes", "on")
RERANK_FOLLOWUP_SINGLE_POOL_K = max(
    1, int(os.environ.get("RERANK_FOLLOWUP_SINGLE_POOL_K", "9"))
)
RERANK_TWO_STAGE_SCREEN_K = max(
    1, int(os.environ.get("RERANK_TWO_STAGE_SCREEN_K", "6"))
)
RERANK_TWO_STAGE_HIGH_SCORE = float(
    os.environ.get("RERANK_TWO_STAGE_HIGH_SCORE", "0.85")
)
RERANK_TWO_STAGE_GAP = float(
    os.environ.get("RERANK_TWO_STAGE_GAP", "0.12")
)
RERANK_TWO_STAGE_LOW_SCORE = float(
    os.environ.get("RERANK_TWO_STAGE_LOW_SCORE", "0.35")
)

# C1 — evidence sufficiency (LLM classifier over the retrieved sources).
# The on/off gate is the supervisor setting `evidence_sufficiency_enabled`
# (DEFAULT_RAG_SETTINGS below, persisted in rag_settings.json, editable from
# the settings page; default OFF), not an environment variable.  The removed
# `EVIDENCE_SUFFICIENCY_MODE` env flag was dead code; see
# docs/FEATURE_FLAGS.md ("Feature Flag Register").  Only the confidence
# threshold remains env-tunable:
#   none ⇒ decline, partial ⇒ clarify (only when confidence >= threshold;
#   unknown/low-confidence assessments fail open and leave the answer alone).
EVIDENCE_SUFFICIENCY_MIN_CONFIDENCE = float(
    os.environ.get("EVIDENCE_SUFFICIENCY_MIN_CONFIDENCE", "0.6")
)

# ---------------------------------------------------------------------------
# Chat concurrency / DB pool
# ---------------------------------------------------------------------------
# Each chat turn holds one DB connection for the duration of retrieval +
# generation, so the pool must be larger than the number of admitted turns.
# Requests above CHAT_MAX_CONCURRENCY wait in a bounded queue and receive a
# controlled 503 instead of exhausting SQLAlchemy's pool.
DB_POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "10"))
DB_MAX_OVERFLOW = int(os.environ.get("DB_MAX_OVERFLOW", "20"))
DB_POOL_TIMEOUT = int(os.environ.get("DB_POOL_TIMEOUT", "10"))

CHAT_MAX_CONCURRENCY = int(os.environ.get("CHAT_MAX_CONCURRENCY", "20"))
CHAT_QUEUE_TIMEOUT_SECONDS = float(os.environ.get("CHAT_QUEUE_TIMEOUT_SECONDS", "30"))
# Per-user sliding window. 0 disables the limit (useful for load tests).
CHAT_RATE_LIMIT_PER_MINUTE = int(os.environ.get("CHAT_RATE_LIMIT_PER_MINUTE", "120"))

# ---------------------------------------------------------------------------
# Chat token budget / quota
# ---------------------------------------------------------------------------
# A conservative chars-per-token ratio for Persian: len//4 underestimates the
# real tokenizer, so 1.6 chars/token (~25% safety margin over 2.0) is used for
# admission/accounting and matches prompt_contract.json for the live prompts.
# Provider usage is used when the endpoint reports it (estimated=false).
TOKEN_ESTIMATE_CHARS_PER_TOKEN = float(os.environ.get("TOKEN_ESTIMATE_CHARS_PER_TOKEN", "1.6"))
CHAT_MAX_INPUT_TOKENS = int(os.environ.get("CHAT_MAX_INPUT_TOKENS", "10000"))
CHAT_MAX_OUTPUT_TOKENS = int(os.environ.get("CHAT_MAX_OUTPUT_TOKENS", "1024"))
CHAT_MAX_QUESTION_CHARS = int(os.environ.get("CHAT_MAX_QUESTION_CHARS", "2000"))
# PE-T20 structured policy:
#   off     → no structured decision work; free-text generation path only
#   shadow  → derive + log decision/confidence/version; answer unchanged
#             (except the C1 evidence toggle, when enabled, may downgrade)
#   enforce → JSON-only structured policy prompt + one repair retry + the
#             deterministic policy/citation enforcement (see
#             agentic_v2/policy_decision.py); answer comes from validated JSON
STRUCTURED_POLICY_MODE = os.environ.get("STRUCTURED_POLICY_MODE", "shadow").strip().lower()
if STRUCTURED_POLICY_MODE not in ("off", "shadow", "enforce"):
    STRUCTURED_POLICY_MODE = "shadow"
STRUCTURED_POLICY_MIN_CONFIDENCE = float(
    os.environ.get("STRUCTURED_POLICY_MIN_CONFIDENCE", "0.6")
)
STRUCTURED_POLICY_MISSING_CITATION_ACTION = os.environ.get(
    "STRUCTURED_POLICY_MISSING_CITATION_ACTION", "clarify"
).strip().lower()
if STRUCTURED_POLICY_MISSING_CITATION_ACTION not in ("clarify", "decline"):
    STRUCTURED_POLICY_MISSING_CITATION_ACTION = "clarify"

# C4 deterministic pre-router:
#   off     → disabled
#   shadow  → classify + log, still call retrieval/LLM
#   enforce → empty/social/out-of-scope/no-source answered without an LLM call
DETERMINISTIC_ROUTER_MODE = os.environ.get(
    "DETERMINISTIC_ROUTER_MODE", "enforce"
).strip().lower()
if DETERMINISTIC_ROUTER_MODE not in ("off", "shadow", "enforce"):
    DETERMINISTIC_ROUTER_MODE = "enforce"

# PE-T31 citation verifier scaffold: off (default) | log.
CITATION_VERIFIER_MODE = os.environ.get(
    "CITATION_VERIFIER_MODE", "off"
).strip().lower()
if CITATION_VERIFIER_MODE not in ("off", "log"):
    CITATION_VERIFIER_MODE = "off"
# Conservative per-turn reservation = max input + max output; settled to actual
# estimated usage after the turn. 0 disables the daily quota.
CHAT_DAILY_TOKEN_QUOTA = int(os.environ.get("CHAT_DAILY_TOKEN_QUOTA", "1000000"))

# Phase 2: a RUNNING reindex job whose heartbeat is older than this lease is
# considered dead (crashed process) and recovered as INTERRUPTED on next start.
REINDEX_JOB_LEASE_SECONDS = int(os.environ.get("REINDEX_JOB_LEASE_SECONDS", "300"))

# Phase 5: where the daily quota counter lives.
#   memory → current single-process behaviour (default)
#   db     → shared `token_usage_daily` table (required for >1 worker)
TOKEN_QUOTA_BACKEND = os.environ.get("TOKEN_QUOTA_BACKEND", "memory").strip().lower()
if TOKEN_QUOTA_BACKEND not in ("memory", "db"):
    TOKEN_QUOTA_BACKEND = "memory"


def remote_enabled() -> bool:
    """True when a remote RAG service URL is configured."""
    return bool(RAG_REMOTE_URL)


# ---------------------------------------------------------------------------
# Local generation (LM Studio)
#
# Generation runs LOCALLY on this laptop via LM Studio's OpenAI-compatible
# server. Retrieval (embedding + hybrid + rerank) still runs on the remote GPU
# host; this backend stitches the two: remote /search → build a numbered-[i]
# citation prompt → stream tokens from LM Studio.
#
# Configure via environment (defaults match a stock LM Studio install):
#     LMSTUDIO_BASE_URL    OpenAI-compatible endpoint (default localhost:1234)
#     LMSTUDIO_MODEL       model id as shown in LM Studio's "Local Server" tab
#     LMSTUDIO_TIMEOUT     seconds before the first token (generation is slower
#                          than retrieval; a 4B model can take a few seconds)
#
# The benchmark winner is Gemma-4-E4B with thinking OFF; load that GGUF (Q4_K_M)
# in LM Studio and put its exact id here. If the model id is left as the default
# and differs from what LM Studio serves, LM Studio still answers with whatever
# model is loaded (it ignores the field when only one model is up).
# ---------------------------------------------------------------------------
LMSTUDIO_BASE_URL = os.environ.get("LMSTUDIO_BASE_URL", "http://localhost:1234/v1").rstrip("/")
LMSTUDIO_MODEL = os.environ.get("LMSTUDIO_MODEL", "gemma-4-e4b")
LMSTUDIO_TIMEOUT = float(os.environ.get("LMSTUDIO_TIMEOUT", "120"))
# Optional OpenAI-compatible reasoning control (e.g. "none" for Gemma on
# AvalAI so reasoning tokens do not consume max_tokens/latency). Empty = omit.
LLM_REASONING_EFFORT = os.environ.get("LLM_REASONING_EFFORT", "").strip()
# #6: bound the wait for the FIRST streamed token separately from the overall
# read timeout. If no content token arrives within this window, the stream is
# aborted with reason="first_token_timeout" so the turn falls back/fails fast
# instead of waiting LMSTUDIO_TIMEOUT (120s). 0 disables the watchdog.
LLM_FIRST_TOKEN_TIMEOUT_SECONDS = float(
    os.environ.get("LLM_FIRST_TOKEN_TIMEOUT_SECONDS", "30")
)
# Optional bearer token — empty for local LM Studio, set it when the generation
# server is the remote Kaggle (llama-cpp-python) tunnel started with --api_key.
LMSTUDIO_API_KEY = os.environ.get("LMSTUDIO_API_KEY", "")


# ---------------------------------------------------------------------------
# LLM-as-a-judge (agentic_v2 eval only — NEVER used in the live chat path)
#
# `agentic_v2/run_scenarios.py` uses a hosted OpenAI model as a semantic judge
# for the behavioral acceptance suite, replacing brittle keyword matching for
# the "does this answer satisfy human_criteria" question. This is the ONLY
# place in the project that calls an external paid API — retrieval/rerank run
# on Kaggle and generation runs on LM Studio, both under our own control.
#
# Configure via environment (NO hardcoded fallback for the key — unlike the
# other *_API_KEY values above, this is a real billable secret, not an
# internal tunnel-auth token, so it must never have a committed default):
#     OPENAI_API_KEY        required for the judge layer; unset = judge
#                            disabled (run_scenarios.py falls back to
#                            deterministic-only and tells you to pass
#                            --no-judge or set the key)
#     OPENAI_JUDGE_MODEL     default "gpt-4o-mini"
#     OPENAI_BASE_URL        default the official API (override for a proxy)
#     OPENAI_JUDGE_TIMEOUT   seconds (default 30)
# ---------------------------------------------------------------------------
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_JUDGE_MODEL = os.environ.get("OPENAI_JUDGE_MODEL", "gpt-4o-mini")
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_JUDGE_TIMEOUT = float(os.environ.get("OPENAI_JUDGE_TIMEOUT", "30"))


# ---------------------------------------------------------------------------
# Model registry (offline mirror of the engine-side registry).
#
# Decision: per-model *intrinsic* params (query/passage prefixes, pooling,
# dim, trust_remote_code) are NOT admin-editable — they are fixed properties
# of each model and live in the engine's code-side registry
# (modules/embedding/sentence_transformer_embedder.py::EMBEDDER_PRESETS and the
# reranker table). The engine remains the single source of truth via its
# GET /models endpoint; this static copy is only the standalone fallback so the
# admin model-pickers still render when the remote service is unreachable.
#
# Switching the EMBEDDING model requires a re-index into that model's own Chroma
# collection (vectors of different models are not comparable). Switching the
# RERANKER is a hot swap — no re-index.
# ---------------------------------------------------------------------------
# max_tokens = each model's native context capacity (drives the dynamic
# "max_chunk_tokens" slider ceiling on the settings page).
EMBEDDING_MODELS = {
    "HooshvareLab/bert-fa-base-uncased": {"label": "ParsBERT (bert-fa-base)", "dim": 768, "max_tokens": 512},
    "BAAI/bge-m3": {"label": "BGE-M3 (چندزبانه)", "dim": 1024, "max_tokens": 8192},
    "intfloat/multilingual-e5-large": {"label": "Multilingual E5-Large", "dim": 1024, "max_tokens": 512},
    "safora/persian-e5-large-scientific-retrieval": {"label": "Persian-E5 (علمی)", "dim": 1024, "max_tokens": 512},
}

RERANKER_MODELS = {
    "safora/reranker-xlm-roberta-large": {"label": "SaforA XLM-R Large (فارسی)"},
    "BAAI/bge-reranker-v2-m3": {"label": "BGE Reranker v2-m3"},
    "cross-encoder/ms-marco-MiniLM-L-12-v2": {"label": "MiniLM-L12 (چندزبانه سبک)"},
}
