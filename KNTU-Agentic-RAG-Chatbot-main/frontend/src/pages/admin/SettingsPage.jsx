import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  AdjustmentsVerticalIcon,
  ArrowPathIcon,
  BellAlertIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CpuChipIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  MagnifyingGlassCircleIcon,
  ShieldCheckIcon,
  SparklesIcon,
  Squares2X2Icon,
  TrashIcon,
  XCircleIcon,
} from "@heroicons/react/24/outline";
import PageHeader from "../../components/layout/PageHeader";
import ContentContainer from "../../components/layout/ContentContainer";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import Toggle from "../../components/ui/Toggle";
import Slider from "../../components/ui/Slider";
import Badge from "../../components/ui/Badge";
import { Field, Input, Select } from "../../components/ui/Field";
import EmptyState from "../../components/ui/EmptyState";
import Skeleton, { SkeletonTable, SkeletonText } from "../../components/ui/Skeleton";
import Table, {
  THead,
  TBody,
  TR,
  TH,
  TD,
} from "../../components/ui/Table";
import ConfirmDialog from "../../components/ui/ConfirmDialog";
import ReindexBanner from "../../components/admin/ReindexBanner";
import { useToast } from "../../context/ToastContext";
import useResource from "../../hooks/useResource";
import * as adminService from "../../services/adminService";
import * as documentService from "../../services/documentService";
import { formatJalali, toPersianDigits } from "../../utils/jalali";

// Chunking is a strategy (not a registry model). Only adaptive + hierarchical
// are implemented in the engine, so we don't offer the semantic stub.
const CHUNKING = [
  { value: "adaptive", label: "تطبیقی سلسله‌مراتبی (Adaptive)" },
  { value: "hierarchical", label: "سلسله‌مراتبی (Hierarchical)" },
];

// Used only if GET /admin/models fails entirely (backend already falls back to
// its own static mirror, so this is a second safety net).
const FALLBACK_MODELS = {
  embedding: {
    "HooshvareLab/bert-fa-base-uncased": {
      label: "ParsBERT (bert-fa-base)",
      max_tokens: 512,
    },
    "BAAI/bge-m3": { label: "BGE-M3 (چندزبانه)", max_tokens: 8192 },
  },
  reranker: {
    "safora/reranker-xlm-roberta-large": {
      label: "SaforA XLM-R Large (فارسی)",
    },
    "BAAI/bge-reranker-v2-m3": { label: "BGE Reranker v2-m3" },
  },
};

const SECTIONS = [
  {
    id: "core",
    label: "هسته",
    icon: CpuChipIcon,
    title: "هستهٔ پاسخ‌گویی",
    subtitle: "خط لولهٔ فعال و حالت پیش‌فرض عامل",
    hasAdvanced: true,
  },
  {
    id: "chunking",
    label: "تکه‌بندی",
    icon: Squares2X2Icon,
    title: "تکه‌بندی اسناد",
    subtitle: "نحوهٔ تقسیم اسناد به قطعات قابل بازیابی",
    hasAdvanced: true,
  },
  {
    id: "retrieval",
    label: "بازیابی",
    icon: MagnifyingGlassCircleIcon,
    title: "بازیابی",
    subtitle: "جست‌وجوی ترکیبی برداری و کلیدواژه‌ای",
    hasAdvanced: true,
  },
  {
    id: "reranking",
    label: "رتبه‌بندی",
    icon: AdjustmentsVerticalIcon,
    title: "بازرتبه‌بندی",
    subtitle: "رتبه‌بندی مجدد نتایج با Cross-Encoder",
    hasAdvanced: true,
  },
  {
    id: "generation",
    label: "تولید",
    icon: SparklesIcon,
    title: "تولید پاسخ",
    subtitle: "رفتار مدل زبانی در تولید پاسخ نهایی",
    hasAdvanced: false,
  },
  {
    id: "health",
    label: "سلامت",
    icon: BellAlertIcon,
    title: "سلامت سامانه",
    subtitle: "وضعیت موتور، پیکربندی فعلی و رویدادهای خطا",
    hasAdvanced: false,
  },
];

const SECTION_IDS = SECTIONS.map((section) => section.id);
const CHUNK_KEYS = [
  "chunking_strategy",
  "chunking_mode",
  "max_chunk_tokens",
  "min_chunk_tokens",
  "overlap_tokens",
];

const LIMITS = {
  retrieval_top_k: [1, 20],
  rerank_top_k: [1, 10],
  max_tokens: [256, 4096],
  temperature: [0, 2],
};

const LEVEL_LABELS = { warning: "هشدار", error: "خطا" };
const SEVERITY_OPTIONS = [
  { value: "all", label: "همه" },
  { value: "warning", label: "هشدار" },
  { value: "error", label: "خطا" },
];

function toOptions(dict) {
  return Object.entries(dict || {}).map(([value, meta]) => ({
    value,
    label: (meta && meta.label) || value,
  }));
}

// Make sure the currently-selected value is always a visible option, even if the
// engine registry doesn't list it (otherwise the <select> would silently jump).
function withCurrent(options, current) {
  if (current && !options.some((option) => option.value === current)) {
    return [{ value: current, label: current }, ...options];
  }
  return options;
}

function formatDateTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  const day = formatJalali(String(value).slice(0, 10));
  const time = new Intl.DateTimeFormat("fa-IR", {
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
  return `${day}، ${time}`;
}

function ResourceError({ title, description, onRetry, testId }) {
  return (
    <div data-testid={testId}>
      <Card className="p-5">
        <div className="flex items-start gap-3">
          <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 flex-shrink-0 text-kntu-orange" />
          <div className="min-w-0">
            <p className="text-sm font-semibold text-kntu-gray-900 dark:text-night-text">
              {title}
            </p>
            <p className="mt-1 text-xs leading-relaxed text-kntu-gray-600 dark:text-night-muted">
              {description}
            </p>
            <Button
              variant="outline"
              className="mt-3"
              data-testid={testId ? `${testId}-retry` : undefined}
              icon={ArrowPathIcon}
              onClick={onRetry}
            >
              تلاش دوباره
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}

function SectionCard({ section, children }) {
  const Icon = section.icon;
  return (
    <div data-testid={`settings-section-${section.id}`}>
      <Card className="p-4 sm:p-5">
        <div className="mb-5 flex items-start gap-3">
          <div className="rounded-lg bg-kntu-navy/10 p-2 dark:bg-kntu-navyLight/10">
            <Icon className="h-5 w-5 text-kntu-navy dark:text-kntu-navyLight" />
          </div>
          <div className="min-w-0">
            <h2 className="font-semibold text-kntu-gray-900 dark:text-night-text">
              {section.title}
            </h2>
            <p className="mt-0.5 text-xs text-kntu-gray-600 dark:text-night-muted">
              {section.subtitle}
            </p>
          </div>
        </div>
        <div className="space-y-5">{children}</div>
      </Card>
    </div>
  );
}

function AdvancedNote({ onShow }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-kntu-gray-200 bg-kntu-gray-50 p-3 text-xs leading-relaxed text-kntu-gray-700 dark:border-night-border dark:bg-night-800 dark:text-night-muted">
      <span className="flex min-w-0 items-center gap-1.5">
        <InformationCircleIcon className="h-4 w-4 flex-shrink-0 text-kntu-navy dark:text-kntu-navyLight" />
        پارامترهای بیشتر در حالت پیشرفته در دسترس است.
      </span>
      <button
        type="button"
        onClick={onShow}
        className="inline-flex min-h-11 items-center rounded-lg px-2 text-xs font-medium text-kntu-navy ui-hover-row dark:text-primaryStrong"
      >
        نمایش پیشرفته
      </button>
    </div>
  );
}

export default function SettingsPage() {
  const toast = useToast();
  const [params, setParams] = useSearchParams();

  const rawSection = params.get("section");
  const section = SECTION_IDS.includes(rawSection) ? rawSection : "core";
  const mode = params.get("mode") === "advanced" ? "advanced" : "simple";
  const showAdvanced = mode === "advanced";
  const activeSection = SECTIONS.find((item) => item.id === section) || SECTIONS[0];

  const setUrlValue = (key, value) => {
    const next = new URLSearchParams(params);
    if (value == null || value === "") next.delete(key);
    else next.set(key, value);
    // Push (not replace) so Back/Forward move between sections and modes.
    setParams(next);
  };

  const [settingsState, setSettingsState] = useState({
    data: null,
    loading: true,
    error: false,
  });
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [clearOpen, setClearOpen] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [clearResult, setClearResult] = useState("");
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState(null);
  const [severity, setSeverity] = useState("all");
  const [eventSearch, setEventSearch] = useState("");

  const loadSettings = useCallback(async () => {
    setSettingsState((previous) => ({
      data: previous.data,
      loading: true,
      error: false,
    }));
    try {
      const data = await adminService.getSettings();
      setSettingsState({ data, loading: false, error: false });
      setDraft(data);
    } catch {
      setSettingsState((previous) => ({
        data: previous.data,
        loading: false,
        error: true,
      }));
    }
  }, []);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const models = useResource(() => adminService.getModels(), []);
  const health = useResource(() => adminService.getEngineHealth(), []);
  const events = useResource(() => adminService.getSystemEvents(), []);
  const reindex = useResource(() => documentService.getReindexStatus(), []);

  const registry =
    models.data && (models.data.embedding || models.data.reranker)
      ? models.data
      : null;
  const registryOptions = registry || FALLBACK_MODELS;
  const registryEmpty =
    !models.loading &&
    !models.error &&
    registry &&
    !Object.keys(registry.embedding || {}).length &&
    !Object.keys(registry.reranker || {}).length;

  const baseline = settingsState.data;
  const modelCap = draft
    ? registryOptions.embedding?.[draft.embedding_model]?.max_tokens || 1024
    : 1024;

  const update = (patch) => {
    setDraft((previous) => (previous ? { ...previous, ...patch } : previous));
  };

  const dirtyKeys = useMemo(() => {
    if (!draft || !baseline) return [];
    return Object.keys(draft).filter(
      (key) => !Object.is(draft[key], baseline[key]),
    );
  }, [draft, baseline]);
  const dirtyCount = dirtyKeys.length;

  const errors = useMemo(() => {
    if (!draft) return {};
    const next = {};

    if (draft.max_chunk_tokens > modelCap) {
      next.max_chunk_tokens = `حداکثر توکن هر قطعه از ظرفیت مدل (${toPersianDigits(modelCap)} توکن) بیشتر است.`;
    } else if (draft.max_chunk_tokens < 128) {
      next.max_chunk_tokens = "حداکثر توکن هر قطعه باید حداقل ۱۲۸ باشد.";
    }
    if (draft.min_chunk_tokens >= draft.max_chunk_tokens) {
      next.min_chunk_tokens = "حداقل توکن باید کمتر از حداکثر توکن هر قطعه باشد.";
    } else if (draft.min_chunk_tokens < 32) {
      next.min_chunk_tokens = "حداقل توکن هر قطعه باید حداقل ۳۲ باشد.";
    }
    if (draft.overlap_tokens >= draft.min_chunk_tokens) {
      next.overlap_tokens = "همپوشانی باید کمتر از حداقل توکن هر قطعه باشد.";
    } else if (draft.overlap_tokens < 0) {
      next.overlap_tokens = "همپوشانی نمی‌تواند منفی باشد.";
    }

    if (
      draft.retrieval_top_k < LIMITS.retrieval_top_k[0] ||
      draft.retrieval_top_k > LIMITS.retrieval_top_k[1]
    ) {
      next.retrieval_top_k = `تعداد نتایج بازیابی باید بین ${toPersianDigits(LIMITS.retrieval_top_k[0])} و ${toPersianDigits(LIMITS.retrieval_top_k[1])} باشد.`;
    }
    if (
      draft.rerank_top_k < LIMITS.rerank_top_k[0] ||
      draft.rerank_top_k > LIMITS.rerank_top_k[1]
    ) {
      next.rerank_top_k = `تعداد نتایج بازرتبه‌بندی باید بین ${toPersianDigits(LIMITS.rerank_top_k[0])} و ${toPersianDigits(LIMITS.rerank_top_k[1])} باشد.`;
    }
    if (
      draft.temperature < LIMITS.temperature[0] ||
      draft.temperature > LIMITS.temperature[1]
    ) {
      next.temperature = "دما باید بین ۰ و ۲ باشد.";
    }
    if (
      draft.max_tokens < LIMITS.max_tokens[0] ||
      draft.max_tokens > LIMITS.max_tokens[1]
    ) {
      next.max_tokens = `حداکثر طول پاسخ باید بین ${toPersianDigits(LIMITS.max_tokens[0])} و ${toPersianDigits(LIMITS.max_tokens[1])} توکن باشد.`;
    }
    return next;
  }, [draft, modelCap]);

  const errorCount = Object.keys(errors).length;
  const firstError = Object.values(errors)[0];

  const embeddingChanged = Boolean(
    draft && baseline && draft.embedding_model !== baseline.embedding_model,
  );
  const chunkingChanged = Boolean(
    draft &&
      baseline &&
      CHUNK_KEYS.some((key) => draft[key] !== baseline[key]),
  );
  const reindexPending = Boolean(
    reindex.data?.pending_reindex && (reindex.data?.document_count ?? 0) > 0,
  );

  const embedderOptions = withCurrent(
    toOptions(registryOptions.embedding),
    draft?.embedding_model,
  );
  const rerankerOptions = withCurrent(
    toOptions(registryOptions.reranker),
    draft?.reranker_model,
  );
  const maxStep = modelCap > 1024 ? 128 : 32;
  const dense =
    draft != null && draft.dense_weight != null
      ? Math.round(draft.dense_weight * 100)
      : 50;

  const autoMin = draft
    ? Math.min(Math.round(draft.max_chunk_tokens * 0.75), 400)
    : 0;
  const autoOverlap = draft
    ? Math.min(Math.round(draft.max_chunk_tokens * 0.12), 64)
    : 0;

  const changeEmbedding = (value) => {
    const cap = registryOptions.embedding?.[value]?.max_tokens || modelCap;
    const nextMax = Math.min(draft.max_chunk_tokens, cap);
    update({
      embedding_model: value,
      max_chunk_tokens: nextMax,
      min_chunk_tokens: Math.min(draft.min_chunk_tokens, Math.max(32, nextMax - 16)),
      overlap_tokens: Math.min(
        draft.overlap_tokens,
        Math.max(0, Math.min(draft.min_chunk_tokens, Math.max(32, nextMax - 16)) - 1),
      ),
    });
  };

  const handleSave = async () => {
    if (!draft || errorCount > 0) return;
    const needsReindex = embeddingChanged || chunkingChanged;
    setSaving(true);
    try {
      // Always send the complete RagSettings object — even keys hidden by the
      // simple mode stay in the payload.
      const saved = await adminService.updateSettings(draft);
      setSettingsState({ data: saved, loading: false, error: false });
      setDraft(saved);
      toast.success(
        needsReindex
          ? "تنظیمات ذخیره شد؛ برای اعمال روی اسناد، ایندکس را بازسازی کنید."
          : "تنظیمات با موفقیت ذخیره شد",
      );
      reindex.reload();
      health.reload();
    } catch {
      toast.error("ذخیرهٔ تنظیمات ناموفق بود");
    } finally {
      setSaving(false);
    }
  };

  const handleDiscard = () => {
    if (!baseline) return;
    setDraft(baseline);
    toast.info("تغییرات ذخیر‌نشده دور ریخته شد");
  };

  const handleReset = async () => {
    setSaving(true);
    try {
      const defaults = await adminService.resetSettings();
      setSettingsState({ data: defaults, loading: false, error: false });
      setDraft(defaults);
      setResetOpen(false);
      toast.success("تنظیمات به پیش‌فرض بازگشت");
      reindex.reload();
      health.reload();
    } catch {
      toast.error("بازنشانی تنظیمات ناموفق بود");
    } finally {
      setSaving(false);
    }
  };

  const handleTestEngine = async () => {
    if (testing) return;
    setTesting(true);
    setTestResult(null);
    try {
      const snapshot = await adminService.getEngineHealth();
      if (snapshot?.reachable) {
        setTestResult({
          ok: true,
          message: `اتصال برقرار است — حالت ${snapshot.mode === "live" ? "زنده" : "نمایشی"}${
            snapshot.collection ? `، کالکشن ${snapshot.collection}` : ""
          }.`,
        });
        toast.success("اتصال موتور برقرار است");
      } else {
        setTestResult({
          ok: false,
          message:
            "موتور در دسترس نیست. تنظیمات ذخیره شد اما پاسخ‌دهی تا برقراری اتصال با دادهٔ نمایشی ادامه می‌یابد.",
        });
        toast.error("اتصال به موتور برقرار نشد");
      }
    } catch {
      setTestResult({
        ok: false,
        message: "تست اتصال ناموفق بود. دوباره تلاش کنید.",
      });
      toast.error("تست اتصال موتور ناموفق بود");
    } finally {
      setTesting(false);
    }
  };

  const handleClearEvents = async () => {
    setClearing(true);
    try {
      const result = await adminService.clearSystemEvents();
      setClearOpen(false);
      setClearResult(
        `${toPersianDigits(result?.cleared ?? 0)} رویداد پاک شد.`,
      );
      events.reload();
      toast.success("رویدادهای سلامت پاک شد");
    } catch {
      toast.error("پاک‌سازی رویدادها ناموفق بود");
    } finally {
      setClearing(false);
    }
  };

  const filteredEvents = useMemo(() => {
    const list = events.data || [];
    const query = eventSearch.trim().toLowerCase();
    return list.filter((event) => {
      if (severity !== "all" && event.level !== severity) return false;
      if (!query) return true;
      return `${event.code || ""} ${event.message || ""}`
        .toLowerCase()
        .includes(query);
    });
  }, [events.data, eventSearch, severity]);

  const pageHeader = (
    <PageHeader
      title="تنظیمات سامانه"
      breadcrumb="پیکربندی موتور پاسخ‌دهی (RAG)"
      description="پارامترهای بازیابی و تولید پاسخ؛ تغییر مدل بُرداری‌سازی یا تکه‌بندی نیاز به بازسازی ایندکس دارد."
      actions={[
        {
          label: 'آزمایش در چت',
          icon: ChatBubbleLeftRightIcon,
          to: '/admin/chat',
        },
      ]}
    />
  );

  if (settingsState.loading && !draft) {
    return (
      <ContentContainer size="wide" className="space-y-6">
        {pageHeader}
        <div data-testid="settings-skeleton" className="grid grid-cols-1 gap-6 lg:grid-cols-[240px_minmax(0,1fr)]">
          <div className="space-y-2">
            <Skeleton className="h-11 w-full rounded-lg" />
            <Skeleton className="h-11 w-full rounded-lg" />
            <Skeleton className="h-11 w-full rounded-lg" />
          </div>
          <Card className="p-5">
            <SkeletonText lines={8} />
          </Card>
        </div>
      </ContentContainer>
    );
  }

  if (settingsState.error && !draft) {
    return (
      <ContentContainer size="wide" className="space-y-6">
        {pageHeader}
        <ResourceError
          title="بارگذاری تنظیمات ناموفق بود"
          description="اتصال به سرور برقرار نشد یا دسترسی کافی نیست. تنظیمات فعلی تغییری نکرده است."
          onRetry={loadSettings}
          testId="settings-error"
        />
      </ContentContainer>
    );
  }

  if (!draft) return null;

  const sliderChangeMax = (value) => {
    const nextMax = Math.max(128, value);
    const nextMin = Math.min(
      draft.min_chunk_tokens,
      Math.max(32, nextMax - 16),
    );
    update({
      max_chunk_tokens: nextMax,
      min_chunk_tokens: nextMin,
      overlap_tokens: Math.min(draft.overlap_tokens, Math.max(0, nextMin - 1)),
    });
  };

  return (
    <ContentContainer size="wide" className="space-y-6">
      {pageHeader}

      {reindexPending && (
        <div data-testid="reindex-banner">
          <ReindexBanner show>
            اسناد شما در کالکشن فعالِ موتور ایندکس نشده‌اند (مثلاً پس از تغییر مدل
            بُرداری‌سازی یا تکه‌بندی). برای اعمال، در صفحهٔ <b>مدیریت اسناد</b> دکمهٔ{" "}
            <b>«بازسازی کل ایندکس»</b> را بزنید.
          </ReindexBanner>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[240px_minmax(0,1fr)]">
        <aside className="min-w-0 lg:sticky lg:top-6 lg:self-start">
          <div className="space-y-3">
            <div
              data-testid="settings-mode"
              className="flex items-center justify-between gap-2"
            >
              <span className="text-xs font-medium text-kntu-gray-600 dark:text-night-muted">
                حالت نمایش
              </span>
              <div className="inline-flex items-center gap-1 rounded-lg border border-borderSubtle bg-surfaceSubtle p-1">
                {[
                  { value: "simple", label: "ساده" },
                  { value: "advanced", label: "پیشرفته" },
                ].map((option) => (
                  <button
                    key={option.value}
                    type="button"
                    aria-pressed={mode === option.value}
                    onClick={() => setUrlValue("mode", option.value)}
                    className={`inline-flex min-h-11 items-center justify-center rounded-md px-3 text-xs font-medium ui-press ${
                      mode === option.value
                        ? "bg-surface text-kntu-navy shadow-card dark:text-kntu-navyLight"
                        : "text-muted ui-hover-surface"
                    }`}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
            </div>

            <nav
              aria-label="بخش‌های تنظیمات"
              className="-mx-1 flex flex-wrap gap-1.5 px-1 pb-1 lg:mx-0 lg:flex-col lg:flex-nowrap lg:px-0"
            >
              {SECTIONS.map((item) => {
                const Icon = item.icon;
                const active = item.id === section;
                return (
                  <button
                    key={item.id}
                    type="button"
                    data-testid={`settings-nav-${item.id}`}
                    aria-current={active ? "page" : undefined}
                    onClick={() => setUrlValue("section", item.id)}
                    className={`inline-flex min-h-11 shrink-0 items-center gap-2 rounded-lg px-3 text-sm font-medium ui-press lg:w-full ${
                      active
                        ? "bg-kntu-navy text-white shadow-sm dark:bg-kntu-navyLight dark:text-night-950"
                        : "text-kntu-gray-700 ui-hover-row dark:text-night-text"
                    }`}
                  >
                    <Icon className="h-[18px] w-[18px] flex-shrink-0" aria-hidden="true" />
                    <span className="whitespace-nowrap">{item.label}</span>
                  </button>
                );
              })}
            </nav>
          </div>
        </aside>

        <div className="min-w-0 space-y-5">
          <SectionCard section={activeSection}>
            {activeSection.id === "core" && (
              <>
                <Toggle
                  checked={!!draft.agentic_v2_enabled}
                  onChange={(enabled) => update({ agentic_v2_enabled: enabled })}
                  label="خط لولهٔ عامل‌محور (Evidence-First)"
                  description="روشن: بازیابی دوگانه + بازرتبه‌بندی متقاطع + پرامپت سیاست‌گذار · خاموش: خط لولهٔ خطی کلاسیک"
                />
                <p className="text-xs leading-relaxed text-kntu-gray-600 dark:text-night-muted">
                  اثر: خط لولهٔ عامل‌محور منابع را قبل از تولید پاسخ راستی‌آزمایی
                  می‌کند و پاسخ کندتر اما مستندتر است. این تغییر پس از ذخیره در
                  نوبت بعدی گفتگو اعمال می‌شود.
                </p>
                {showAdvanced ? (
                  <Field
                    label="حالت پیش‌فرض عامل"
                    hint="مقدار اولیهٔ حالت گفتگو برای نشست‌های جدید. تغییر آن نیازی به بازسازی ایندکس ندارد."
                  >
                    <Select
                      value={draft.agent_mode_default}
                      onChange={(event) =>
                        update({ agent_mode_default: event.target.value })
                      }
                    >
                      <option value="rag">بازیابی ساده (RAG)</option>
                      <option value="multi">چندمرحله‌ای (Multi)</option>
                    </Select>
                  </Field>
                ) : (
                  <AdvancedNote onShow={() => setUrlValue("mode", "advanced")} />
                )}
              </>
            )}

            {activeSection.id === "chunking" && (
              <>
                {models.loading && (
                  <div data-testid="models-skeleton">
                    <SkeletonText lines={3} />
                  </div>
                )}
                {models.error && (
                  <ResourceError
                    title="بارگذاری فهرست مدل‌ها ناموفق بود"
                    description="گزینه‌های مدل از موتور خوانده می‌شوند. سایر تنظیمات قابل ویرایش است."
                    onRetry={models.reload}
                    testId="models-error"
                  />
                )}
                {registryEmpty && (
                  <div data-testid="models-empty">
                    <EmptyState
                      compact
                      icon={Squares2X2Icon}
                      title="مدلی از موتور دریافت نشد"
                      description="فهرست مدل‌ها خالی است؛ مقدار فعلی حفظ می‌شود."
                    />
                  </div>
                )}

                <Field
                  label="استراتژی تکه‌بندی"
                  hint="روش تقسیم ساختار سند به قطعات؛ تغییر آن ایندکس فعلی را نامعتبر می‌کند."
                >
                  <Select
                    value={draft.chunking_strategy}
                    onChange={(event) =>
                      update({ chunking_strategy: event.target.value })
                    }
                  >
                    {CHUNKING.map((item) => (
                      <option key={item.value} value={item.value}>
                        {item.label}
                      </option>
                    ))}
                  </Select>
                </Field>

                <Field
                  label="حالت تکه‌بندی"
                  hint="خودکار: حداقل و همپوشانی از روی «حداکثر» محاسبه می‌شوند. دستی: مقادیر را خودتان تعیین می‌کنید."
                >
                  <Select
                    value={draft.chunking_mode}
                    onChange={(event) =>
                      update({ chunking_mode: event.target.value })
                    }
                  >
                    <option value="auto">خودکار (Auto)</option>
                    <option value="manual">دستی (Manual)</option>
                  </Select>
                </Field>

                <Slider
                  label="حداکثر توکن هر قطعه"
                  value={draft.max_chunk_tokens}
                  min={128}
                  max={modelCap}
                  step={maxStep}
                  editable
                  suffix="توکن"
                  testId="max-chunk-tokens"
                  onChange={sliderChangeMax}
                  hint={`سقف اسلایدر = ظرفیت مدل فعلی (${toPersianDigits(modelCap)} توکن).`}
                  error={errors.max_chunk_tokens}
                />

                {draft.chunking_mode === "auto" ? (
                  <div className="rounded-lg border border-kntu-gray-200 bg-kntu-gray-50 p-3 text-xs leading-relaxed text-kntu-gray-700 dark:border-night-border dark:bg-night-800 dark:text-night-muted">
                    <p className="font-medium text-kntu-gray-900 dark:text-night-text">
                      مقادیر محاسبه‌شده در حالت خودکار:
                    </p>
                    <p className="mt-1">
                      حداقل توکن هر قطعه ≈{" "}
                      <b className="tabular-nums">{toPersianDigits(autoMin)}</b>{" "}
                      و همپوشانی ≈{" "}
                      <b className="tabular-nums">{toPersianDigits(autoOverlap)}</b>{" "}
                      توکن.
                    </p>
                  </div>
                ) : (
                  <>
                    {showAdvanced ? (
                      <>
                        <Slider
                          label="حداقل توکن هر قطعه"
                          value={draft.min_chunk_tokens}
                          min={32}
                          max={Math.max(32, draft.max_chunk_tokens - 16)}
                          step={16}
                          editable
                          suffix="توکن"
                          testId="min-chunk-tokens"
                          onChange={(value) => update({ min_chunk_tokens: value })}
                          hint="قطعات کوچک‌تر از این، با هم‌سطح‌ها ادغام یا توسط والد جذب می‌شوند."
                          error={errors.min_chunk_tokens}
                        />
                        <Slider
                          label="همپوشانی بین قطعات"
                          value={draft.overlap_tokens}
                          min={0}
                          max={Math.max(0, draft.min_chunk_tokens - 8)}
                          step={8}
                          editable
                          suffix="توکن"
                          testId="overlap-tokens"
                          onChange={(value) => update({ overlap_tokens: value })}
                          hint="چند توکن انتهای هر قطعه در ابتدای قطعهٔ بعد تکرار شود."
                          error={errors.overlap_tokens}
                        />
                      </>
                    ) : (
                      <AdvancedNote onShow={() => setUrlValue("mode", "advanced")} />
                    )}
                  </>
                )}

                {chunkingChanged && (
                  <div
                    data-testid="chunking-reindex-warning"
                    className="flex items-start gap-2 rounded-lg border border-kntu-orange/40 bg-kntu-orange/10 p-3 text-xs leading-relaxed text-kntu-orange"
                  >
                    <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" />
                    <span>
                      تغییر استراتژی یا اندازهٔ قطعات، ایندکس فعلی را نامعتبر
                      می‌کند. پس از ذخیره باید همهٔ اسناد دوباره پردازش شوند.
                    </span>
                  </div>
                )}
              </>
            )}

            {activeSection.id === "retrieval" && (
              <>
                {models.loading && (
                  <div data-testid="models-skeleton">
                    <SkeletonText lines={3} />
                  </div>
                )}
                {models.error && (
                  <ResourceError
                    title="بارگذاری فهرست مدل‌ها ناموفق بود"
                    description="گزینه‌های مدل از موتور خوانده می‌شوند. سایر تنظیمات قابل ویرایش است."
                    onRetry={models.reload}
                    testId="models-error"
                  />
                )}
                {registryEmpty && (
                  <div data-testid="models-empty">
                    <EmptyState
                      compact
                      icon={MagnifyingGlassCircleIcon}
                      title="مدلی از موتور دریافت نشد"
                      description="فهرست مدل‌ها خالی است؛ مقدار فعلی حفظ می‌شود."
                    />
                  </div>
                )}

                <Slider
                  label="تعداد نتایج بازیابی (Top-K)"
                  value={draft.retrieval_top_k}
                  min={LIMITS.retrieval_top_k[0]}
                  max={LIMITS.retrieval_top_k[1]}
                  step={1}
                  editable
                  suffix="نتیجه"
                  testId="retrieval-top-k"
                  onChange={(value) => update({ retrieval_top_k: value })}
                  hint="تعداد قطعاتی که پیش از بازرتبه‌بندی از ایندکس خوانده می‌شود؛ بیشتر = پوشش بالاتر و تأخیر بیشتر."
                  error={errors.retrieval_top_k}
                />

                <Field
                  label="مدل بُرداری‌سازی (Embedding)"
                  hint={`ظرفیت این مدل: ${toPersianDigits(modelCap)} توکن — سقف «حداکثر توکن هر قطعه» بر همین اساس تنظیم می‌شود.`}
                >
                  <Select
                    value={draft.embedding_model}
                    onChange={(event) => changeEmbedding(event.target.value)}
                  >
                    {embedderOptions.map((model) => (
                      <option key={model.value} value={model.value}>
                        {model.label}
                      </option>
                    ))}
                  </Select>
                </Field>

                {showAdvanced ? (
                  <Slider
                    label="وزن جست‌وجوی برداری (Dense)"
                    value={dense}
                    min={0}
                    max={100}
                    step={5}
                    editable
                    suffix="٪"
                    testId="dense-weight"
                    onChange={(value) =>
                      update({
                        dense_weight: value / 100,
                        sparse_weight: (100 - value) / 100,
                      })
                    }
                    hint={`وزن کلیدواژه‌ای (Sparse): ${toPersianDigits(100 - dense)}٪`}
                  />
                ) : (
                  <AdvancedNote onShow={() => setUrlValue("mode", "advanced")} />
                )}

                <p className="text-xs leading-relaxed text-kntu-gray-600 dark:text-night-muted">
                  اثر: افزایش Top-K شانس یافتن مدرک مرتبط را بالا می‌برد، اما
                  تأخیر و هزینهٔ بازرتبه‌بندی را بیشتر می‌کند.
                </p>

                {embeddingChanged && (
                  <div
                    data-testid="embedding-reindex-warning"
                    className="flex items-start gap-2 rounded-lg border border-kntu-orange/40 bg-kntu-orange/10 p-3 text-xs leading-relaxed text-kntu-orange"
                  >
                    <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" />
                    <span>
                      با تغییر مدل بُرداری‌سازی، موتور به کالکشن <b>جدید و خالی</b>{" "}
                      سوییچ می‌کند. پس از ذخیره باید همهٔ اسناد دوباره ایندکس
                      شوند تا در مدل جدید قابل بازیابی باشند.
                    </span>
                  </div>
                )}
              </>
            )}

            {activeSection.id === "reranking" && (
              <>
                <Toggle
                  checked={draft.rerank_enabled}
                  onChange={(enabled) => update({ rerank_enabled: enabled })}
                  label="فعال‌سازی بازرتبه‌بندی"
                  description="افزایش دقت نتایج نهایی با Cross-Encoder و هزینهٔ پردازشی بیشتر"
                />
                <p className="text-xs leading-relaxed text-kntu-gray-600 dark:text-night-muted">
                  اثر: بازرتبه‌بند نتایج بازیابی را بر اساس ارتباط با پرسش دوباره
                  مرتب می‌کند. تعویض یا خاموش‌کردن آن <b>نیازی به بازسازی ایندکس
                  ندارد</b> و بلافاصله اعمال می‌شود.
                </p>

                <Field
                  label="مدل بازرتبه‌بند"
                  hint="مدل‌های Cross-Encoder فارسی و چندزبانه."
                >
                  <Select
                    value={draft.reranker_model}
                    disabled={!draft.rerank_enabled}
                    onChange={(event) =>
                      update({ reranker_model: event.target.value })
                    }
                  >
                    {rerankerOptions.map((model) => (
                      <option key={model.value} value={model.value}>
                        {model.label}
                      </option>
                    ))}
                  </Select>
                </Field>

                {showAdvanced ? (
                  <Slider
                    label="تعداد نتایج نهایی پس از بازرتبه‌بندی"
                    value={draft.rerank_top_k}
                    min={LIMITS.rerank_top_k[0]}
                    max={LIMITS.rerank_top_k[1]}
                    step={1}
                    editable
                    suffix="نتیجه"
                    testId="rerank-top-k"
                    onChange={(value) => update({ rerank_top_k: value })}
                    hint="تعداد قطعاتی که پس از بازرتبه‌بندی به مرحلهٔ تولید پاسخ می‌رسد."
                    error={errors.rerank_top_k}
                  />
                ) : (
                  <AdvancedNote onShow={() => setUrlValue("mode", "advanced")} />
                )}
              </>
            )}

            {activeSection.id === "generation" && (
              <>
                <Slider
                  label="دما (Temperature)"
                  value={draft.temperature}
                  min={LIMITS.temperature[0]}
                  max={LIMITS.temperature[1]}
                  step={0.05}
                  editable
                  testId="temperature"
                  onChange={(value) => update({ temperature: Number(value.toFixed(2)) })}
                  hint="پیشنهاد: برای پایداری حالت عامل‌محور، دما را روی ۰ نگه دارید."
                  error={errors.temperature}
                />
                <Slider
                  label="حداکثر طول پاسخ (Max Tokens)"
                  value={draft.max_tokens}
                  min={LIMITS.max_tokens[0]}
                  max={LIMITS.max_tokens[1]}
                  step={64}
                  editable
                  suffix="توکن"
                  testId="max-tokens"
                  onChange={(value) => update({ max_tokens: value })}
                  hint="سقف تعداد توکن‌های پاسخ مدل محلی (LM Studio)."
                  error={errors.max_tokens}
                />
                <Toggle
                  checked={!!draft.evidence_sufficiency_enabled}
                  onChange={(enabled) =>
                    update({ evidence_sufficiency_enabled: enabled })
                  }
                  label="کنترل کفایت شواهد (C1)"
                  description="روشن: اگر شواهد کافی نباشد پاسخ به رد یا شفاف‌سازی تبدیل می‌شود · خاموش (پیش‌فرض): رفتار فعلی"
                />
                <p className="text-xs leading-relaxed text-kntu-gray-600 dark:text-night-muted">
                  این گزینه فقط توسط مدیر کل سامانه قابل تغییر است. پیش از
                  فعال‌سازی برای کاربران، آستانهٔ آن باید کالیبره و روی مجموعهٔ
                  آزمون سنجیده شود؛ روشن‌کردن زودهنگام ممکن است نرخ شفاف‌سازی را
                  بالا ببرد.
                </p>
                <p className="text-xs leading-relaxed text-kntu-gray-600 dark:text-night-muted">
                  اثر: دمای پایین‌تر پاسخ‌های قطعی‌تر و قابل‌تکرارتر می‌دهد؛
                  افزایش طول پاسخ هزینه و زمان تولید را بیشتر می‌کند.
                </p>
              </>
            )}

            {activeSection.id === "health" && (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-kntu-gray-200 bg-kntu-gray-50 p-3 dark:border-night-border dark:bg-night-800">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-kntu-gray-900 dark:text-night-text">
                      تست اتصال موتور
                    </p>
                    <p className="mt-0.5 text-xs text-kntu-gray-600 dark:text-night-muted">
                      فقط وضعیت اتصال را بررسی می‌کند؛ هیچ تنظیمی را تغییر نمی‌دهد.
                    </p>
                  </div>
                  <Button
                    variant="outline"
                          icon={ArrowPathIcon}
                    loading={testing}
                    loadingText="در حال تست..."
                    data-testid="engine-test"
                    onClick={handleTestEngine}
                  >
                    تست اتصال موتور
                  </Button>
                </div>
                {testResult && (
                  <div
                    data-testid="engine-test-result"
                    role="status"
                    className={`flex items-start gap-2 rounded-lg border p-3 text-xs leading-relaxed ${
                      testResult.ok
                        ? "border-green-200 bg-green-50 text-green-800 dark:border-green-500/30 dark:bg-green-500/10 dark:text-green-300"
                        : "border-red-200 bg-red-50 text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300"
                    }`}
                  >
                    {testResult.ok ? (
                      <CheckCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" />
                    ) : (
                      <XCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" />
                    )}
                    <span>{testResult.message}</span>
                  </div>
                )}

                {health.loading && (
                  <div data-testid="health-skeleton" className="grid gap-3 sm:grid-cols-2">
                    <Skeleton className="h-36 rounded-xl" />
                    <Skeleton className="h-36 rounded-xl" />
                  </div>
                )}
                {health.error && (
                  <ResourceError
                    title="دریافت وضعیت موتور ناموفق بود"
                    description="کارت‌های پیکربندی و آخرین تغییر در دسترس نیستند. رویدادها مستقل بارگذاری می‌شوند."
                    onRetry={health.reload}
                    testId="health-error"
                  />
                )}
                {!health.loading && !health.error && health.data && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div data-testid="current-config">
                      <Card className="h-full p-4">
                        <div className="mb-3 flex items-center gap-2">
                          <ShieldCheckIcon className="h-4 w-4 text-kntu-navy dark:text-kntu-navyLight" />
                          <p className="text-sm font-semibold text-kntu-gray-900 dark:text-night-text">
                            پیکربندی فعلی
                          </p>
                        </div>
                        <dl className="space-y-1.5 text-xs">
                          <div className="flex items-start justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">مدل بُرداری‌سازی</dt>
                            <dd className="text-end font-medium text-kntu-gray-900 dark:text-night-text break-all">
                              {baseline?.embedding_model || "—"}
                            </dd>
                          </div>
                          <div className="flex items-start justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">بازرتبه‌بند</dt>
                            <dd className="text-end font-medium text-kntu-gray-900 dark:text-night-text break-all">
                              {baseline?.reranker_model || "—"}
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">تکه‌بندی</dt>
                            <dd className="font-medium text-kntu-gray-900 dark:text-night-text">
                              {baseline?.chunking_mode === "auto" ? "خودکار" : "دستی"} ·{" "}
                              {toPersianDigits(baseline?.max_chunk_tokens ?? 0)} توکن
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">Top-K / بازرتبه‌بندی</dt>
                            <dd className="font-medium text-kntu-gray-900 dark:text-night-text">
                              {toPersianDigits(baseline?.retrieval_top_k ?? 0)} /{" "}
                              {toPersianDigits(baseline?.rerank_top_k ?? 0)}
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">کالکشن فعال</dt>
                            <dd className="text-end font-medium text-kntu-gray-900 dark:text-night-text break-all">
                              {health.data.collection || "—"}
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">قطعات ایندکس‌شده</dt>
                            <dd className="font-medium text-kntu-gray-900 dark:text-night-text tabular-nums">
                              {health.data.indexed_chunks == null
                                ? "—"
                                : toPersianDigits(health.data.indexed_chunks)}
                            </dd>
                          </div>
                        </dl>
                      </Card>
                    </div>

                    <div data-testid="last-change">
                      <Card className="h-full p-4">
                        <div className="mb-3 flex items-center gap-2">
                          <ArrowPathIcon className="h-4 w-4 text-kntu-navy dark:text-kntu-navyLight" />
                          <p className="text-sm font-semibold text-kntu-gray-900 dark:text-night-text">
                            آخرین تغییر
                          </p>
                        </div>
                        <dl className="space-y-1.5 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">ذخیرهٔ تنظیمات</dt>
                            <dd className="text-end font-medium text-kntu-gray-900 dark:text-night-text">
                              {formatDateTime(health.data.settings_updated_at)}
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">آخرین ایندکس</dt>
                            <dd className="text-end font-medium text-kntu-gray-900 dark:text-night-text">
                              {formatDateTime(health.data.last_indexed_at)}
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">وضعیت موتور</dt>
                            <dd>
                              <Badge
                                variant={health.data.reachable ? "success" : "warning"}
                                label={health.data.reachable ? "متصل" : "نمایشی"}
                                dot
                              />
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">بازسازی ایندکس</dt>
                            <dd>
                              <Badge
                                variant={reindexPending ? "warning" : "success"}
                                label={reindexPending ? "در انتظار" : "به‌روز"}
                                dot
                              />
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-kntu-gray-600 dark:text-night-muted">حالت عامل‌محور</dt>
                            <dd className="font-medium text-kntu-gray-900 dark:text-night-text">
                              {baseline?.agentic_v2_enabled ? "فعال" : "غیرفعال"}
                            </dd>
                          </div>
                        </dl>
                      </Card>
                    </div>
                  </div>
                )}

                <div
                  data-testid="system-events"
                  className="rounded-lg border border-kntu-gray-200 bg-white p-3 dark:border-night-border dark:bg-night-850"
                >
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-2">
                      <BellAlertIcon className="h-4 w-4 text-kntu-orange" />
                      <p className="text-sm font-medium text-kntu-gray-900 dark:text-night-text">
                        رویدادهای سلامت سامانه
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        variant="ghost"
                                  icon={ArrowPathIcon}
                        onClick={events.reload}
                        disabled={events.loading}
                      >
                        به‌روزرسانی
                      </Button>
                      <Button
                        variant="ghost"
                                  icon={TrashIcon}
                        className="text-danger"
                        data-testid="events-clear"
                        disabled={!events.data?.length || clearing}
                        onClick={() => setClearOpen(true)}
                      >
                        پاک‌سازی رویدادها
                      </Button>
                    </div>
                  </div>

                  <div className="mb-3 grid gap-2 sm:grid-cols-[190px_minmax(0,1fr)]">
                    <Field label="سطح رویداد">
                      <Select
                        value={severity}
                        onChange={(event) => setSeverity(event.target.value)}
                        data-testid="events-severity"
                      >
                        {SEVERITY_OPTIONS.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    <Field label="جستجو در رویدادها">
                      <Input
                        value={eventSearch}
                        onChange={(event) => setEventSearch(event.target.value)}
                        placeholder="کد یا متن پیام…"
                        data-testid="events-search"
                      />
                    </Field>
                  </div>

                  {clearResult && (
                    <p
                      data-testid="events-clear-result"
                      className="mb-2 text-xs text-kntu-green dark:text-green-300"
                    >
                      {clearResult}
                    </p>
                  )}

                  {events.loading && (
                    <div data-testid="events-skeleton">
                      <SkeletonTable rows={3} columns={4} />
                    </div>
                  )}
                  {events.error && (
                    <ResourceError
                      title="دریافت رویدادهای سلامت ناموفق بود"
                      description="فهرست رویدادها مستقل از تنظیمات و وضعیت موتور بارگذاری می‌شود."
                      onRetry={events.reload}
                      testId="events-error"
                    />
                  )}
                  {!events.loading && !events.error && (events.data?.length ?? 0) === 0 && (
                    <div data-testid="events-empty">
                      <EmptyState
                        compact
                        icon={CheckCircleIcon}
                        title="همهٔ بازوهای سامانه سالم‌اند"
                        description="هیچ fallback یا خطایی در حافظهٔ موقت ثبت نشده است."
                      />
                    </div>
                  )}
                  {!events.loading &&
                    !events.error &&
                    (events.data?.length ?? 0) > 0 &&
                    filteredEvents.length === 0 && (
                      <div data-testid="events-filter-empty">
                        <EmptyState
                          compact
                          icon={MagnifyingGlassCircleIcon}
                          title="رویدادی با این فیلتر یافت نشد"
                          description="سطح یا عبارت جستجو را تغییر دهید."
                          action={
                            <Button
                              variant="outline"
                                              onClick={() => {
                                setSeverity("all");
                                setEventSearch("");
                              }}
                            >
                              پاک‌کردن فیلترها
                            </Button>
                          }
                        />
                      </div>
                    )}
                  {!events.loading &&
                    !events.error &&
                    filteredEvents.length > 0 && (
                      <Table mobileCards ariaLabel="رویدادهای سلامت سامانه">
                        <THead>
                          <TR>
                            <TH>زمان</TH>
                            <TH>سطح</TH>
                            <TH>کد</TH>
                            <TH>پیام</TH>
                          </TR>
                        </THead>
                        <TBody>
                          {filteredEvents.map((event, index) => (
                            <TR
                              key={`${event.ts}-${event.code}-${index}`}
                              data-testid="event-row"
                            >
                              <TD
                                label="زمان"
                                className="whitespace-nowrap text-xs text-kntu-gray-600 dark:text-night-muted"
                              >
                                {formatDateTime(event.ts)}
                              </TD>
                              <TD label="سطح">
                                <Badge
                                  variant={event.level === "error" ? "danger" : "warning"}
                                  label={LEVEL_LABELS[event.level] || event.level}
                                  dot
                                />
                              </TD>
                              <TD label="کد">
                                <code className="break-all text-xs text-kntu-gray-900 dark:text-night-text">
                                  {event.code}
                                </code>
                              </TD>
                              <TD
                                label="پیام"
                                className="min-w-[220px] text-xs leading-relaxed text-kntu-gray-700 dark:text-night-muted"
                              >
                                {event.message}
                              </TD>
                            </TR>
                          ))}
                        </TBody>
                      </Table>
                    )}
                </div>
              </>
            )}
          </SectionCard>

          <div
            data-testid="settings-save-bar"
            className="sticky bottom-4 z-20 flex flex-col gap-3 rounded-xl border border-kntu-gray-200 bg-white/90 p-3 shadow-cardHover backdrop-blur dark:border-night-border dark:bg-night-850/90 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="ghost"
                  icon={ArrowPathIcon}
                data-testid="settings-reset"
                onClick={() => setResetOpen(true)}
                disabled={saving}
              >
                بازنشانی پیش‌فرض
              </Button>
              <Button
                variant="ghost"
                  data-testid="settings-discard"
                onClick={handleDiscard}
                disabled={saving || dirtyCount === 0}
              >
                دور ریختن تغییرات
              </Button>
            </div>

            <div className="flex flex-col items-stretch gap-2 sm:flex-row sm:items-center">
              <div className="min-w-0" aria-live="polite">
                <p
                  data-testid="settings-dirty-count"
                  className={`text-xs ${dirtyCount ? "text-kntu-orange" : "text-kntu-gray-600 dark:text-night-muted"}`}
                >
                  {dirtyCount
                    ? `${toPersianDigits(dirtyCount)} تغییر ذخیره‌نشده`
                    : "همهٔ تغییرات ذخیره شده است"}
                </p>
                {errorCount > 0 && (
                  <p
                    data-testid="settings-validation"
                    className="mt-0.5 text-xs leading-relaxed text-danger"
                  >
                    {toPersianDigits(errorCount)} خطای اعتبارسنجی: {firstError}
                  </p>
                )}
              </div>
              <Button
                data-testid="settings-save"
                onClick={handleSave}
                disabled={saving || dirtyCount === 0 || errorCount > 0}
                loading={saving}
                loadingText="در حال ذخیره..."
              >
                ذخیرهٔ این بخش
              </Button>
            </div>
          </div>
        </div>
      </div>

      <ConfirmDialog
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        onConfirm={handleReset}
        title="بازنشانی تنظیمات به پیش‌فرض"
        message="همهٔ پارامترهای موتور به مقادیر کارخانه برمی‌گردند. اگر مدل بُرداری‌سازی یا تکه‌بندی فعلی با پیش‌فرض متفاوت باشد، ایندکس باید بازسازی شود. این عملیات قابل بازگشت نیست."
        confirmLabel="بازنشانی به پیش‌فرض"
        cancelLabel="انصراف"
        danger
        loading={saving}
      />

      <ConfirmDialog
        open={clearOpen}
        onClose={() => setClearOpen(false)}
        onConfirm={handleClearEvents}
        title="پاک‌سازی رویدادهای سلامت"
        message="همهٔ رویدادهای fallback/خطا از حافظهٔ موقت پاک می‌شوند. این رویدادها فقط برای عیب‌یابی هستند و در پایگاه داده ذخیره نمی‌شوند؛ پس از پاک‌سازی قابل بازیابی نیستند."
        confirmLabel="پاک‌کردن رویدادها"
        cancelLabel="انصراف"
        danger
        loading={clearing}
      />
    </ContentContainer>
  );
}
