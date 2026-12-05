import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  ArrowLeftIcon,
  ArrowPathIcon,
  CheckBadgeIcon,
  CheckCircleIcon,
  CircleStackIcon,
  CloudArrowUpIcon,
  DocumentArrowDownIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  FolderOpenIcon,
  FunnelIcon,
  MagnifyingGlassIcon,
  RocketLaunchIcon,
} from '@heroicons/react/24/outline'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Badge from '../../components/ui/Badge'
import EmptyState from '../../components/ui/EmptyState'
import Skeleton, { SkeletonTable } from '../../components/ui/Skeleton'
import Table, { TBody, TD, TH, THead, TR } from '../../components/ui/Table'
import { Field, Input, Select } from '../../components/ui/Field'
import useResource from '../../hooks/useResource'
import { listJobs } from '../../services/ingestionService'
import { formatJalali, toPersianDigits } from '../../utils/jalali'
import { MAX_FILE_SIZE_MB, SAMPLE_PDF_HREF, SAMPLE_PDF_NAME } from '../../utils/ingestion'
import { staggerStyle } from '../../design/motion'

const STATUS_META = {
  CREATED: { label: 'ایجاد شده', variant: 'neutral' },
  CONVERTED: { label: 'تبدیل شده', variant: 'info' },
  REVIEWING: { label: 'در حال بازبینی', variant: 'warning' },
  APPROVED: { label: 'تأیید شده', variant: 'primary' },
  INDEXING: { label: 'در حال نمایه‌سازی', variant: 'warning' },
  INDEXED: { label: 'منتشر شده', variant: 'success' },
  FAILED: { label: 'خطا', variant: 'danger' },
  CANCELLED: { label: 'لغو شده', variant: 'neutral' },
}

const STATUS_OPTIONS = Object.keys(STATUS_META)
const PENDING_STATUSES = new Set(['CREATED', 'CONVERTED', 'REVIEWING', 'INDEXING'])
const ACTIVE_STATUSES = new Set(['CREATED', 'CONVERTED', 'REVIEWING', 'APPROVED', 'INDEXING'])

const STEP_FOR_STATUS = {
  CREATED: { done: [], current: 1 },
  CONVERTED: { done: [1], current: 2 },
  REVIEWING: { done: [1], current: 2 },
  APPROVED: { done: [1, 2], current: 3 },
  INDEXING: { done: [1, 2], current: 3 },
  INDEXED: { done: [1, 2, 3], current: null },
}

const TIMELINE_STEPS = [
  {
    id: 1,
    title: 'بارگذاری و تبدیل',
    description: 'انتخاب PDF، استخراج متن و تبدیل به مارک‌داون استاندارد.',
    icon: CloudArrowUpIcon,
  },
  {
    id: 2,
    title: 'بازبینی ساختار',
    description: 'بررسی فصل‌ها، مواد، تبصره‌ها و فرادادهٔ آیین‌نامه.',
    icon: FolderOpenIcon,
  },
  {
    id: 3,
    title: 'انتشار در پایگاه دانش',
    description: 'تأیید نهایی، نمایه‌سازی و آماده‌سازی برای پاسخ‌دهی.',
    icon: RocketLaunchIcon,
  },
]

const TIMELINE_STATE = {
  current: { label: 'فعلی', variant: 'primary' },
  done: { label: 'انجام‌شده', variant: 'success' },
  pending: { label: 'در انتظار', variant: 'neutral' },
}

function readFilters(searchParams) {
  const status = searchParams.get('status')
  return {
    q: searchParams.get('q') || '',
    status: STATUS_META[status] ? status : 'all',
  }
}

function hasActiveFilters(filters) {
  return Boolean(filters.q) || filters.status !== 'all'
}

function StatCard({ icon: Icon, label, hint, value, loading, error, testId }) {
  return (
    <div className="rounded-xl border border-borderSubtle bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-meta text-muted">{label}</p>
        <span className="tone-primary grid h-8 w-8 shrink-0 place-items-center rounded-lg text-primary">
          <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
        </span>
      </div>
      {loading ? (
        <Skeleton className="mt-2 h-7 w-20" />
      ) : (
        <p className="mt-1 text-2xl font-bold tabular-nums text-ink" data-testid={testId}>
          {error ? '—' : value}
        </p>
      )}
      <p className="mt-1 text-meta text-muted">{hint}</p>
    </div>
  )
}

const ctaClass =
  'inline-flex h-11 items-center justify-center gap-2 rounded-lg px-4 text-sm font-medium ui-press'
const primaryCtaClass = `${ctaClass} bg-primarySolid text-white shadow-sm ui-hover-primary`
const outlineCtaClass = `${ctaClass} border border-border bg-surface text-ink ui-hover-surface`

export default function IngestionIntroPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const filters = useMemo(() => readFilters(searchParams), [searchParams])
  const [searchInput, setSearchInput] = useState(filters.q)

  const jobsResource = useResource(() => listJobs(), [])
  const jobs = useMemo(() => {
    const rows = Array.isArray(jobsResource.data) ? jobsResource.data : []
    return [...rows].sort((a, b) =>
      String(b.created_at || '').localeCompare(String(a.created_at || ''))
    )
  }, [jobsResource.data])

  useEffect(() => {
    setSearchInput(filters.q)
  }, [filters.q])

  const setParam = useCallback(
    (key, value, { replace = false } = {}) => {
      setSearchParams(
        (previous) => {
          const next = new URLSearchParams(previous)
          if (value == null || value === '' || value === 'all') next.delete(key)
          else next.set(key, String(value))
          return next
        },
        { replace }
      )
    },
    [setSearchParams]
  )

  useEffect(() => {
    const current = filters.q
    const next = searchInput.trim()
    if (next === current) return undefined
    const timer = window.setTimeout(() => setParam('q', next || null, { replace: true }), 350)
    return () => window.clearTimeout(timer)
  }, [searchInput, filters.q, setParam])

  const clearFilters = useCallback(() => {
    setSearchInput('')
    setSearchParams(new URLSearchParams())
  }, [setSearchParams])

  const stats = useMemo(() => {
    if (!jobs.length) return { lastUpload: '—', successRate: '—', pending: '۰' }
    const timestamps = jobs.map((job) => job.created_at).filter(Boolean).sort()
    const last = timestamps[timestamps.length - 1]
    const indexed = jobs.filter((job) => job.status === 'INDEXED').length
    const failed = jobs.filter((job) => job.status === 'FAILED').length
    const finished = indexed + failed
    return {
      lastUpload: last ? formatJalali(String(last).slice(0, 10)) : '—',
      successRate: finished
        ? `${toPersianDigits(Math.round((indexed / finished) * 100))}٪`
        : '—',
      pending: toPersianDigits(jobs.filter((job) => PENDING_STATUSES.has(job.status)).length),
    }
  }, [jobs])

  const timeline = useMemo(() => {
    const ordered = [...jobs].sort((a, b) =>
      String(b.created_at || '').localeCompare(String(a.created_at || ''))
    )
    const active = ordered.find((job) => ACTIVE_STATUSES.has(job.status))
    const chosen = active || ordered.find((job) => job.status === 'INDEXED')
    if (!chosen) return { done: [], current: 1 }
    return STEP_FOR_STATUS[chosen.status] || { done: [], current: 1 }
  }, [jobs])

  const filtered = useMemo(() => {
    const query = filters.q.trim().toLowerCase()
    return jobs.filter((job) => {
      if (filters.status !== 'all' && job.status !== filters.status) return false
      if (!query) return true
      const title = job.metadata?.regulation_title || ''
      return `${job.original_filename || ''} ${title}`.toLowerCase().includes(query)
    })
  }, [jobs, filters])

  const loading = jobsResource.loading
  const error = jobsResource.error
  const activeFilters = hasActiveFilters(filters)

  return (
    <ContentContainer size="wide" className="space-y-5 animate-fadeInUp">
      <PageHeader
        title="بارگذاری آیین‌نامه"
        breadcrumb="پنل مسئول آموزش / مدیریت پایگاه دانش"
        description="ابزار داخلی برای بارگذاری PDF، بازبینی ساختار و انتشار کنترل‌شدهٔ آیین‌نامه در پایگاه دانش."
      />

      {/* Compact internal-tool hero (no marketing banner, no second H1). */}
      <section
        className="rounded-2xl border border-borderSubtle bg-surface p-4 sm:p-5"
        data-testid="ingestion-hero"
      >
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 space-y-1">
            <p className="text-meta font-medium text-primary">ابزار داخلی مسئولان آموزش</p>
            <p className="text-body font-semibold text-ink">
              PDF آیین‌نامه را بارگذاری کنید؛ ساختار را بازبینی و سپس منتشر کنید.
            </p>
            <p className="text-meta text-muted">
              این صفحه برای شروع بارگذاری و پیگیری jobهای تبدیل و نمایه‌سازی است.
            </p>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center lg:shrink-0">
            <Link to="/officer/ingest/wizard" className={primaryCtaClass} data-testid="ingest-start-cta">
              <CloudArrowUpIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              شروع فرایند بارگذاری
            </Link>
            <Link to="/admin/documents" className={outlineCtaClass} data-testid="ingest-documents-cta">
              <DocumentTextIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              مشاهدهٔ اسناد
            </Link>
          </div>
        </div>
      </section>

      {/* Client-side stats from GET /api/ingestion/jobs only. */}
      <section
        className="grid grid-cols-1 gap-3 sm:grid-cols-3"
        aria-label="آمار بارگذاری"
        data-testid="ingestion-stats"
      >
        <StatCard
          icon={DocumentArrowDownIcon}
          label="آخرین بارگذاری"
          hint="بیشترین تاریخ created_at"
          value={stats.lastUpload}
          loading={loading}
          error={error}
          testId="stat-last-upload"
        />
        <StatCard
          icon={CheckBadgeIcon}
          label="نرخ موفقیت"
          hint="INDEXED ÷ (INDEXED + FAILED)"
          value={stats.successRate}
          loading={loading}
          error={error}
          testId="stat-success-rate"
        />
        <StatCard
          icon={CircleStackIcon}
          label="jobهای در انتظار"
          hint="CREATED، CONVERTED، REVIEWING و INDEXING"
          value={stats.pending}
          loading={loading}
          error={error}
          testId="stat-pending"
        />
      </section>

      {/* Three-step timeline, horizontal from sm up and vertical on phones. */}
      <Card className="p-4 sm:p-5" data-testid="ingestion-timeline-card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink">مراحل بارگذاری</h2>
          <p className="text-meta text-muted">وضعیت از آخرین job فعال مشتق می‌شود.</p>
        </div>
        <ol className="flex flex-col gap-3 sm:grid sm:grid-cols-3 sm:gap-3" data-testid="ingestion-timeline">
          {TIMELINE_STEPS.map((step, index) => {
            const state = timeline.done.includes(step.id)
              ? 'done'
              : timeline.current === step.id
                ? 'current'
                : 'pending'
            const meta = TIMELINE_STATE[state]
            const Icon = step.icon
            const tone =
              state === 'done'
                ? 'border-success/30 bg-success/5'
                : state === 'current'
                  ? 'tone-primary'
                  : 'border-borderSubtle bg-surfaceSubtle'
            const iconTone =
              state === 'done'
                ? 'bg-success/10 text-success'
                : state === 'current'
                  ? 'tone-primary text-primary'
                  : 'bg-surfaceMuted text-muted'
            return (
              <li
                key={step.id}
                className="min-w-0"
                data-testid={`timeline-step-${step.id}`}
                data-state={state}
              >
                <div
                  className={`motion-card flex h-full items-start gap-3 rounded-xl border p-3 shadow-card ${tone}`}
                  style={staggerStyle(index)}
                >
                  <span
                    className={`grid h-9 w-9 shrink-0 place-items-center rounded-full ${iconTone}`}
                    aria-hidden="true"
                  >
                    {state === 'done' ? (
                      <CheckCircleIcon className="h-5 w-5" />
                    ) : (
                      <Icon className="h-5 w-5" />
                    )}
                  </span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold text-ink">
                        {toPersianDigits(index + 1)}. {step.title}
                      </p>
                      <Badge variant={meta.variant} dot>
                        {meta.label}
                      </Badge>
                    </div>
                    <p className="mt-1 text-meta leading-relaxed text-muted">{step.description}</p>
                  </div>
                </div>
              </li>
            )
          })}
        </ol>
      </Card>

      {/* Pre-flight checklist + real downloadable sample. */}
      <Card className="p-4 sm:p-5" data-testid="ingestion-checklist">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-ink">چک‌لیست قبل از بارگذاری</h2>
            <p className="mt-1 text-meta text-muted">
              فایل نامناسب باعث خطای تبدیل یا بازبینی ناقص می‌شود.
            </p>
          </div>
          <a
            href={SAMPLE_PDF_HREF}
            download={SAMPLE_PDF_NAME}
            className={`${outlineCtaClass} shrink-0`}
            data-testid="sample-download"
          >
            <DocumentArrowDownIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            دانلود نمونه فایل
          </a>
        </div>
        <ul className="mt-4 grid gap-3 sm:grid-cols-3">
          <li className="flex items-start gap-2 rounded-lg border border-borderSubtle bg-surfaceSubtle p-3">
            <CheckCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-success" aria-hidden="true" />
            <div className="min-w-0">
              <p className="text-sm font-medium text-ink">PDF متنی یا اسکن‌شده</p>
              <p className="mt-0.5 text-meta leading-relaxed text-muted">
                تصویر اسکن‌شده هم با خواندن تصویری Gemini تبدیل می‌شود؛ کیفیت
                خروجی به وضوح اسکن بستگی دارد.
              </p>
            </div>
          </li>
          <li className="flex items-start gap-2 rounded-lg border border-borderSubtle bg-surfaceSubtle p-3">
            <CheckCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-success" aria-hidden="true" />
            <div className="min-w-0">
              <p className="text-sm font-medium text-ink">
                حجم حداکثر {toPersianDigits(MAX_FILE_SIZE_MB)} مگابایت
              </p>
              <p className="mt-0.5 text-meta leading-relaxed text-muted">
                فایل‌های بزرگ‌تر به‌صورت خودکار تکه‌تکه تبدیل می‌شوند؛ سقف از
                تنظیم بک‌اند (CONVERT_MAX_FILE_SIZE_MB) خوانده شده است.
              </p>
            </div>
          </li>
          <li className="flex items-start gap-2 rounded-lg border border-borderSubtle bg-surfaceSubtle p-3">
            <CheckCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-success" aria-hidden="true" />
            <div className="min-w-0">
              <p className="text-sm font-medium text-ink">بدون رمز عبور</p>
              <p className="mt-0.5 text-meta leading-relaxed text-muted">
                PDF رمزدار را قبل از بارگذاری باز کنید و رمز را بردارید.
              </p>
            </div>
          </li>
        </ul>
      </Card>

      {/* Job list owns its own loading/error/empty states. */}
      <Card className="p-4 sm:p-5" data-testid="jobs-section">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink">
            jobهای بارگذاری{' '}
            <span className="font-normal text-muted">
              ({toPersianDigits(filtered.length)} از {toPersianDigits(jobs.length)})
            </span>
          </h2>
          <p className="text-meta text-muted">جستجو و وضعیت در آدرس صفحه ذخیره می‌شوند.</p>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-12">
          <Field label="جستجو" className="xl:col-span-5">
            <Input
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="نام فایل یا عنوان آیین‌نامه…"
              icon={MagnifyingGlassIcon}
              data-testid="jobs-search"
            />
          </Field>
          <Field label="وضعیت" className="xl:col-span-3">
            <Select
              value={filters.status}
              onChange={(event) => setParam('status', event.target.value)}
              data-testid="jobs-filter-status"
            >
              <option value="all">همهٔ وضعیت‌ها</option>
              {STATUS_OPTIONS.map((status) => (
                <option key={status} value={status}>
                  {STATUS_META[status].label}
                </option>
              ))}
            </Select>
          </Field>
          <div className="flex items-end xl:col-span-4">
            {activeFilters && (
              <Button
                variant="ghost"
                onClick={clearFilters}
                data-testid="jobs-clear-filters"
              >
                <FunnelIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                پاک کردن فیلترها
              </Button>
            )}
          </div>
        </div>

        <div className="mt-4" data-testid="jobs-list">
          {loading ? (
            <div data-testid="jobs-loading">
              <SkeletonTable rows={4} columns={6} />
            </div>
          ) : error ? (
            <div
              className="rounded-xl border border-danger/30 bg-danger/5 p-6 text-center"
              data-testid="jobs-error"
            >
              <ExclamationTriangleIcon
                className="mx-auto h-8 w-8 text-danger"
                aria-hidden="true"
              />
              <p className="mt-2 text-sm font-semibold text-ink">
                دریافت فهرست jobهای بارگذاری ناموفق بود.
              </p>
              <p className="mt-1 text-sm leading-relaxed text-muted">
                اتصال به سرویس بارگذاری برقرار نشد؛ آمار بالای صفحه نیز در دسترس نیست. دوباره
                تلاش کنید.
              </p>
              <Button
                variant="outline"
                onClick={jobsResource.reload}
                className="mt-4"
                data-testid="jobs-error-retry"
              >
                <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                تلاش دوباره
              </Button>
            </div>
          ) : jobs.length === 0 ? (
            <div data-testid="jobs-empty">
              <EmptyState
                icon={CloudArrowUpIcon}
                title="هنوز jobی ثبت نشده است"
                description="اولین PDF آیین‌نامه را بارگذاری کنید تا تبدیل، بازبینی ساختار و انتشار شروع شود."
                action={
                  <Link to="/officer/ingest/wizard" className={primaryCtaClass}>
                    <CloudArrowUpIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                    شروع فرایند بارگذاری
                  </Link>
                }
              />
            </div>
          ) : filtered.length === 0 ? (
            <div data-testid="jobs-filter-empty">
              <EmptyState
                icon={FunnelIcon}
                title="نتیجه‌ای برای این فیلتر نیست"
                description="عبارت جستجو یا وضعیت انتخاب‌شده را تغییر دهید تا jobهای بیشتری دیده شوند."
                action={
                  <Button
                    variant="outline"
                    onClick={clearFilters}
                    data-testid="jobs-clear-filters-empty"
                  >
                    <FunnelIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                    پاک کردن فیلترها
                  </Button>
                }
              />
            </div>
          ) : (
            <div data-testid="jobs-table">
              <Table mobileCards ariaLabel="jobهای بارگذاری آیین‌نامه">
                <THead>
                  <TR>
                    <TH>شناسه</TH>
                    <TH>فایل</TH>
                    <TH>آیین‌نامه</TH>
                    <TH>وضعیت</TH>
                    <TH>تاریخ بارگذاری</TH>
                    <TH>ادامه</TH>
                  </TR>
                </THead>
                <TBody>
                  {filtered.map((job) => {
                    const badge = STATUS_META[job.status] || {
                      label: job.status,
                      variant: 'neutral',
                    }
                    const title = job.metadata?.regulation_title
                    const year = job.metadata?.regulation_year
                    return (
                      <TR key={job.id} className="h-auto" data-testid="job-row">
                        <TD
                          label="شناسه"
                          className="whitespace-nowrap font-mono text-meta font-bold text-primary"
                        >
                          #{toPersianDigits(job.id)}
                        </TD>
                        <TD label="فایل">
                          <span
                            className="block max-w-[22rem] truncate text-sm font-medium text-ink"
                            title={job.original_filename || undefined}
                          >
                            {job.original_filename || '—'}
                          </span>
                        </TD>
                        <TD label="آیین‌نامه">
                          <span className="block max-w-[22rem] truncate text-sm text-ink">
                            {title || '—'}
                          </span>
                          {year ? (
                            <span className="tone-primary mt-1 inline-flex rounded-full border px-2 py-0.5 text-meta font-medium text-primary">
                              مصوب {toPersianDigits(year)}
                            </span>
                          ) : (
                            <span className="mt-1 block text-meta text-muted">سال نامشخص</span>
                          )}
                        </TD>
                        <TD label="وضعیت">
                          <Badge variant={badge.variant} dot size="md">
                            {badge.label}
                          </Badge>
                        </TD>
                        <TD label="تاریخ بارگذاری" className="whitespace-nowrap text-sm text-muted">
                          {job.created_at
                            ? formatJalali(String(job.created_at).slice(0, 10))
                            : '—'}
                        </TD>
                        <TD label="ادامه">
                          <Link
                            to={`/officer/ingest/wizard?job_id=${job.id}`}
                            className="inline-flex h-11 items-center gap-1 rounded-lg px-2 text-sm font-semibold text-primary ui-hover-row ui-press"
                            data-testid={`job-continue-${job.id}`}
                          >
                            ادامه
                            <ArrowLeftIcon className="h-4 w-4" aria-hidden="true" />
                          </Link>
                        </TD>
                      </TR>
                    )
                  })}
                </TBody>
              </Table>
            </div>
          )}
        </div>
      </Card>
    </ContentContainer>
  )
}
