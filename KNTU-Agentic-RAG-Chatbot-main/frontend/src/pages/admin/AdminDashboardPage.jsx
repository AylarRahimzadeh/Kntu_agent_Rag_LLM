import { useAuth } from '../../context/AuthContext'
import { Link } from 'react-router-dom'
import {
  ArrowLeftIcon,
  ArrowPathIcon,
  ArrowTrendingDownIcon,
  ArrowTrendingUpIcon,
  BoltIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  ChevronLeftIcon,
  CircleStackIcon,
  ClockIcon,
  CpuChipIcon,
  DocumentArrowUpIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  HandThumbDownIcon,
  HandThumbUpIcon,
  InboxIcon,
  MinusIcon,
  PrinterIcon,
  QueueListIcon,
  ServerStackIcon,
  ShieldCheckIcon,
  SignalIcon,
  UsersIcon,
  WrenchScrewdriverIcon,
} from '@heroicons/react/24/outline'
import useResource from '../../hooks/useResource'
import useUrlTab from '../../hooks/useUrlTab'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Card from '../../components/ui/Card'
import MotionCard from '../../components/ui/MotionCard'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import EmptyState from '../../components/ui/EmptyState'
import Num from '../../components/ui/Num'
import Skeleton, { SkeletonText } from '../../components/ui/Skeleton'
import Sparkline from '../../components/ui/Sparkline'
import LineChart from '../../components/ui/LineChart'
import DonutChart from '../../components/ui/DonutChart'
import { SegmentedControl } from '../../components/ui/Tabs'
import Table, { THead, TBody, TR, TH, TD, TableEmpty } from '../../components/ui/Table'
import {
  JALALI_MONTHS,
  formatJalali,
  jalaliFromIso,
  toPersianDigits,
  todayIso,
} from '../../utils/jalali'
import * as adminService from '../../services/adminService'

// ---------------------------------------------------------------------------
// Data (roadmap 1.3)
//
// Everything on this page comes from a real endpoint. Analytics and operations
// are independent resources with their own four states, so a slow/failed engine
// health probe never blanks the KPI row. Demo fallbacks from analytics are
// explicitly labelled «نمونه» — never presented as real activity.
// ---------------------------------------------------------------------------

const RANGE_OPTIONS = [
  { value: '7', label: '۷ روز' },
  { value: '30', label: '۳۰ روز' },
  { value: '90', label: '۹۰ روز' },
]

const RANGE_LABELS = {
  7: '۷ روز اخیر',
  30: '۳۰ روز اخیر',
  90: '۹۰ روز اخیر',
}

const DOC_STATUS = {
  indexed: { label: 'ایندکس‌شده', variant: 'success' },
  pending: { label: 'در انتظار', variant: 'warning' },
  error: { label: 'خطا', variant: 'danger' },
}

const JOB_STATUS = {
  CREATED: { label: 'ایجادشده', variant: 'neutral' },
  CONVERTED: { label: 'تبدیل‌شده', variant: 'info' },
  REVIEWING: { label: 'در بازبینی', variant: 'warning' },
  APPROVED: { label: 'تأییدشده', variant: 'primary' },
  INDEXING: { label: 'در حال نمایه‌سازی', variant: 'warning' },
  INDEXED: { label: 'منتشرشده', variant: 'success' },
  FAILED: { label: 'خطا', variant: 'danger' },
  REJECTED: { label: 'ردشده', variant: 'danger' },
  CANCELLED: { label: 'لغوشده', variant: 'neutral' },
}

const ACTIVITY_KINDS = {
  document: { label: 'سند', icon: DocumentTextIcon, to: '/admin/documents' },
  job: { label: 'آیین‌نامه', icon: WrenchScrewdriverIcon, to: '/officer/ingest' },
  session: { label: 'گفتگو', icon: ChatBubbleLeftRightIcon, to: '/admin/users' },
  event: { label: 'رخداد سامانه', icon: ExclamationTriangleIcon, to: '/admin' },
}

// ---------------------------------------------------------------------------
// Formatting helpers
// ---------------------------------------------------------------------------

function relativeTime(value) {
  if (!value) return '—'
  const then = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(then.getTime())) return '—'
  const minutes = Math.floor((Date.now() - then.getTime()) / 60000)
  if (minutes < 1) return 'همین حالا'
  if (minutes < 60) return `${toPersianDigits(minutes)} دقیقه پیش`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${toPersianDigits(hours)} ساعت پیش`
  const days = Math.floor(hours / 24)
  if (days === 1) return 'دیروز'
  if (days < 30) return `${toPersianDigits(days)} روز پیش`
  return formatJalali(String(value).slice(0, 10))
}

function formatJalaliShort(iso) {
  if (!iso) return ''
  const { jd, jm } = jalaliFromIso(String(iso).slice(0, 10))
  return `${toPersianDigits(jd)} ${JALALI_MONTHS[jm - 1]}`
}

function percentOf(part, total) {
  if (!total) return 0
  return Math.round((part / total) * 100)
}

function trendOf(trend) {
  if (!trend) return null
  const { current = 0, previous = 0, change_pct: change } = trend
  if (!previous) {
    return {
      direction: 'unknown',
      label: current > 0 ? 'بدون داده در بازهٔ قبل' : 'بدون تغییر',
      previous,
    }
  }
  if (change === 0) return { direction: 'flat', label: '۰٪', previous }
  return {
    direction: change > 0 ? 'up' : 'down',
    label: `${toPersianDigits(Math.abs(change))}٪`,
    previous,
  }
}

function deltaOf(current, previous) {
  if (previous == null) return null
  if (previous === 0) return { direction: 'unknown', label: '—' }
  const change = Math.round(((current - previous) / previous) * 100)
  if (change === 0) return { direction: 'flat', label: '۰٪' }
  return { direction: change > 0 ? 'up' : 'down', label: `${toPersianDigits(Math.abs(change))}٪` }
}

// ---------------------------------------------------------------------------
// Building blocks
// ---------------------------------------------------------------------------

function SectionHeader({ id, icon: Icon, title, action }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-3">
      <h2 id={id} className="flex min-w-0 items-center gap-2 text-section text-ink">
        {Icon && <Icon className="h-5 w-5 flex-shrink-0 text-muted" aria-hidden="true" />}
        <span className="break-words leading-snug">{title}</span>
      </h2>
      {action}
    </div>
  )
}

function SectionError({ message, onRetry }) {
  return (
    <div className="flex flex-col items-center gap-3 py-8 text-center">
      <ExclamationTriangleIcon className="h-6 w-6 text-warning" aria-hidden="true" />
      <p className="text-sm text-muted">{message}</p>
      <Button variant="outline" size="sm" icon={ArrowPathIcon} onClick={onRetry}>
        تلاش دوباره
      </Button>
    </div>
  )
}

function TextLink({ to, children }) {
  return (
    <Link
      to={to}
      className="inline-flex min-h-[44px] items-center gap-1 rounded-lg px-2 text-meta font-medium text-primary ui-hover-row ui-press"
    >
      {children}
      <ArrowLeftIcon className="h-4 w-4" aria-hidden="true" />
    </Link>
  )
}

function SampleBadge({ show }) {
  if (!show) return null
  return (
    <Badge variant="warning" dot={false}>
      نمونه
    </Badge>
  )
}

function LegendItem({ swatch, label, value }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-meta text-muted">
      <span className={`h-2.5 w-2.5 rounded-sm ${swatch}`} aria-hidden="true" />
      {label}
      {value != null && (
        <span className="font-medium text-ink">
          <Num value={value} />
        </span>
      )}
    </span>
  )
}

// --- KPI cards --------------------------------------------------------------

function TrendChip({ trend }) {
  const info = trendOf(trend)
  if (!info) return null

  if (info.direction === 'unknown') {
    return <span className="text-meta text-muted">{info.label}</span>
  }

  const tone =
    info.direction === 'up'
      ? 'bg-success/10 text-success'
      : info.direction === 'down'
        ? 'bg-danger/10 text-danger'
        : 'border border-borderSubtle bg-surfaceMuted text-subtle'
  const Icon =
    info.direction === 'up'
      ? ArrowTrendingUpIcon
      : info.direction === 'down'
        ? ArrowTrendingDownIcon
        : MinusIcon

  return (
    <span
      className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-meta font-medium ${tone}`}
      title={`بازهٔ قبل: ${toPersianDigits(info.previous)}`}
    >
      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
      {info.label}
    </span>
  )
}

function KpiCard({ index, icon: Icon, label, hint, value, total, totalLabel, trend, series, to }) {
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="rounded-lg bg-surfaceMuted p-2.5 text-subtle">
          <Icon className="h-5 w-5" aria-hidden="true" />
        </div>
        <TrendChip trend={trend} />
      </div>
      <p className="mt-3 text-2xl font-bold leading-none text-ink">
        <Num value={value} />
      </p>
      <p className="mt-1 text-meta font-medium text-subtle">{label}</p>
      <div className="mt-2 text-muted">
        <Sparkline values={series} />
      </div>
      <p className="mt-1 flex flex-wrap items-center gap-x-2 text-meta text-muted">
        {total != null && (
          <span>
            {totalLabel}: <Num value={total} />
          </span>
        )}
        {hint && <span>· {hint}</span>}
      </p>
    </>
  )

  return (
    <MotionCard index={index} className="p-5">
      {to.startsWith('#') ? (
        <a href={to} className="block rounded-lg ui-press">
          {body}
        </a>
      ) : (
        <Link to={to} className="block rounded-lg ui-press">
          {body}
        </Link>
      )}
    </MotionCard>
  )
}

// --- Main column cards ------------------------------------------------------

function QuestionsTrendCard({ resource, days }) {
  const data = resource.data
  const sample = data?.sample_fields?.includes('questions_over_time')
  const points = Array.isArray(data?.questions_over_time) ? data.questions_over_time : []
  const chartData = points.map((point) => ({
    ...point,
    label: days === 7 ? point.label || formatJalaliShort(point.date) : formatJalaliShort(point.date),
  }))
  const total = data?.range_counts?.questions ?? 0
  const chartSum = points.reduce((sum, point) => sum + point.value, 0)
  const peak = points.reduce((best, point) => (point.value > (best?.value ?? -1) ? point : best), null)

  return (
    <Card className="p-5">
      <SectionHeader
        id="questions-heading"
        icon={ArrowTrendingUpIcon}
        title="روند پرسش‌ها"
        action={<SampleBadge show={sample} />}
      />

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        {data ? (
          sample ? (
            <p className="text-sm leading-relaxed text-muted">
              دادهٔ نمایشی — هنوز پرسشی در پایگاه داده ثبت نشده است؛ پس از اولین گفتگو، روند واقعی
              جایگزین می‌شود.
            </p>
          ) : (
            <p className="text-sm leading-relaxed text-muted">
              {RANGE_LABELS[days]} — مجموع <Num value={total} /> پرسش،
              {peak ? (
                <>
                  {' '}بیشترین در یک بازه: <Num value={peak.value} />
                </>
              ) : null}
            </p>
          )
        ) : (
          <span />
        )}
        <LegendItem swatch="bg-primary" label="پرسش‌های دانشجویان" />
      </div>

      {resource.loading && !data ? (
        <SkeletonText lines={6} />
      ) : resource.error && !data ? (
        <SectionError message="دریافت روند پرسش‌ها ناموفق بود." onRetry={resource.reload} />
      ) : (
        <>
          {chartSum === 0 && (
            <p className="mb-2 rounded-lg bg-surfaceSubtle px-3 py-2 text-meta text-muted">
              در این بازه پرسشی ثبت نشده است؛ نمودار برای مقایسهٔ بازه‌های بعدی خالی است.
            </p>
          )}
          <LineChart
            data={chartData}
            height={260}
            formatValue={toPersianDigits}
            ariaLabel={`روند پرسش‌ها در ${RANGE_LABELS[days]}`}
          />
          <details className="mt-4 text-sm text-muted">
            <summary className="inline-flex min-h-[44px] cursor-pointer items-center rounded-md px-1 ui-hover-surface">
              نمایش جدول جایگزین
            </summary>
            <Table className="mt-2" ariaLabel="جدول روند پرسش‌ها">
              <THead>
                <TR>
                  <TH>بازه</TH>
                  <TH numeric>تعداد پرسش</TH>
                </TR>
              </THead>
              <TBody>
                {chartData.map((point) => (
                  <TR key={point.date}>
                    <TD label="بازه">{point.label}</TD>
                    <TD label="تعداد پرسش" numeric>
                      <Num value={point.value} />
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </details>
        </>
      )}
    </Card>
  )
}

function DocumentsStatusCard({ resource }) {
  const data = resource.data
  const statuses = Array.isArray(data?.documents_by_status) ? data.documents_by_status : []
  const total = statuses.reduce((sum, row) => sum + row.value, 0)
  const colors = ['var(--color-success)', 'var(--color-warning)', 'var(--color-danger)']
  const donutData = statuses.map((row, index) => ({
    ...row,
    color: colors[index] || 'var(--color-border)',
  }))
  const needsReview = (statuses[1]?.value || 0) + (statuses[2]?.value || 0)

  return (
    <Card className="p-5">
      <SectionHeader
        id="documents-heading"
        icon={DocumentTextIcon}
        title="وضعیت اسناد"
        action={<TextLink to="/admin/documents">مدیریت</TextLink>}
      />

      {resource.loading && !data ? (
        <SkeletonText lines={4} />
      ) : resource.error && !data ? (
        <SectionError message="دریافت وضعیت اسناد ناموفق بود." onRetry={resource.reload} />
      ) : total === 0 ? (
        <EmptyState
          compact
          icon={DocumentTextIcon}
          title="سندی در پایگاه دانش نیست"
          description="برای شروع، آیین‌نامه یا فایل متنی را بارگذاری کنید."
          action={
            <Link
              to="/admin/documents"
              className="inline-flex min-h-[44px] items-center gap-2 rounded-lg bg-primarySolid px-4 text-sm font-medium text-white ui-hover-primary ui-press"
            >
              <DocumentArrowUpIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              بارگذاری سند
            </Link>
          }
        />
      ) : (
        <>
          <DonutChart
            size={150}
            centerValue={<Num value={total} />}
            centerLabel="سند"
            data={donutData}
            formatValue={toPersianDigits}
            ariaLabel="وضعیت ایندکس اسناد پایگاه دانش"
          />
          {needsReview > 0 && (
            <p className="mt-3 flex items-start gap-2 rounded-lg bg-warning/10 px-3 py-2 text-meta text-warning">
              <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
              <Num value={needsReview} /> سند در انتظار یا دارای خطا است؛ از صفحهٔ مدیریت اسناد بررسی کنید.
            </p>
          )}
        </>
      )}
    </Card>
  )
}

function AgentModeCard({ resource }) {
  const data = resource.data
  const sample = data?.sample_fields?.includes('agent_mode_usage')
  const rows = Array.isArray(data?.agent_mode_usage) ? data.agent_mode_usage : []
  const total = rows.reduce((sum, row) => sum + row.value, 0)

  return (
    <Card className="p-5">
      <SectionHeader
        id="agent-mode-heading"
        icon={BoltIcon}
        title="حالت پاسخ‌دهی"
        action={<SampleBadge show={sample} />}
      />

      {resource.loading && !data ? (
        <SkeletonText lines={4} />
      ) : resource.error && !data ? (
        <SectionError message="دریافت حالت پاسخ‌دهی ناموفق بود." onRetry={resource.reload} />
      ) : total === 0 ? (
        <EmptyState
          compact
          icon={BoltIcon}
          title="پاسخی ثبت نشده"
          description="پس از اولین گفتگو، سهم RAG ساده و چند-عاملی اینجا نمایش داده می‌شود."
        />
      ) : (
        <>
          <ul className="space-y-3">
            {rows.map((row, index) => {
              const pct = percentOf(row.value, total)
              return (
                <li key={row.label}>
                  <div className="mb-1 flex items-center justify-between gap-2 text-sm">
                    <span className="text-ink">{row.label}</span>
                    <span className="text-muted">
                      <Num value={row.value} /> · <Num value={pct} />٪
                    </span>
                  </div>
                  <div className="h-2.5 overflow-hidden rounded-full bg-surfaceMuted">
                    <div
                      className={`h-full rounded-full transition-all ${index === 0 ? 'bg-primary' : 'bg-primary/45'}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </li>
              )
            })}
          </ul>
          <p className="mt-3 text-meta text-muted">
            {sample
              ? 'دادهٔ نمایشی تا زمان ثبت اولین پاسخ واقعی؛ سهم‌ها پس از آن با دادهٔ واقعی محاسبه می‌شوند.'
              : 'سهم هر حالت از پاسخ‌های ثبت‌شده در کل سامانه (نه فقط بازهٔ انتخابی).'}
          </p>
        </>
      )}
    </Card>
  )
}

function TopQuestionsCard({ resource, days }) {
  const data = resource.data
  const sample = data?.sample_fields?.includes('top_questions')
  const rows = Array.isArray(data?.top_questions) ? data.top_questions : []

  return (
    <Card className="p-5">
      <SectionHeader
        id="top-questions-heading"
        icon={QueueListIcon}
        title="پرتکرارترین پرسش‌ها"
        action={<SampleBadge show={sample} />}
      />
      <p className="-mt-1 mb-3 text-sm leading-relaxed text-muted">
        {sample
          ? 'نمونهٔ نمایشی برای زمانی که هنوز پرسشی ثبت نشده است؛ با فعالیت واقعی دانشجویان جایگزین می‌شود.'
          : `پرسش‌های واقعی دانشجویان در ${RANGE_LABELS[days]}، همراه با مقایسهٔ تعداد در بازهٔ قبل.`}
      </p>

      {resource.loading && !data ? (
        <SkeletonText lines={5} />
      ) : resource.error && !data ? (
        <SectionError message="دریافت پرسش‌های پرتکرار ناموفق بود." onRetry={resource.reload} />
      ) : (
        <Table mobileCards ariaLabel="پرتکرارترین پرسش‌ها در بازهٔ انتخابی">
          <THead>
            <TR>
              <TH>پرسش</TH>
              <TH numeric>تعداد</TH>
              <TH numeric>روند</TH>
            </TR>
          </THead>
          <TBody>
            {rows.length === 0 ? (
              <TableEmpty
                colSpan={3}
                icon={QueueListIcon}
                title="در این بازه پرسشی ثبت نشده"
                description="با افزایش گفتگوها، پرتکرارترین پرسش‌ها اینجا فهرست می‌شوند."
              />
            ) : (
              rows.map((row) => {
                const delta = deltaOf(row.count, row.previous_count)
                const tone =
                  delta?.direction === 'up'
                    ? 'text-success'
                    : delta?.direction === 'down'
                      ? 'text-danger'
                      : 'text-muted'
                const DeltaIcon =
                  delta?.direction === 'up'
                    ? ArrowTrendingUpIcon
                    : delta?.direction === 'down'
                      ? ArrowTrendingDownIcon
                      : MinusIcon
                return (
                  <TR key={row.question}>
                    <TD label="پرسش">
                      <span className="line-clamp-2 text-body leading-relaxed text-ink">{row.question}</span>
                    </TD>
                    <TD label="تعداد" numeric>
                      <span className="font-semibold text-ink">
                        <Num value={row.count} />
                      </span>
                    </TD>
                    <TD label="روند" numeric>
                      {delta && delta.direction !== 'unknown' ? (
                        <span className={`inline-flex items-center gap-0.5 whitespace-nowrap text-meta font-medium ${tone}`}>
                          {row.previous_count != null && <DeltaIcon className="h-3.5 w-3.5" aria-hidden="true" />}
                          {row.previous_count != null ? delta.label : '—'}
                        </span>
                      ) : (
                        <span className="text-meta text-muted">—</span>
                      )}
                    </TD>
                  </TR>
                )
              })
            )}
          </TBody>
        </Table>
      )}
    </Card>
  )
}

function FeedbackCard({ resource, days }) {
  const data = resource.data
  const positive = data?.positive_feedback ?? 0
  const negative = data?.negative_feedback ?? 0
  const total = positive + negative
  const satisfaction = percentOf(positive, total)
  const positivePct = percentOf(positive, total)
  const negativePct = percentOf(negative, total)

  return (
    <Card className="p-5">
      <SectionHeader
        id="feedback-heading"
        icon={HandThumbUpIcon}
        title="رضایت کاربران"
        action={<TextLink to="/admin/users">کاربران</TextLink>}
      />

      {resource.loading && !data ? (
        <SkeletonText lines={4} />
      ) : resource.error && !data ? (
        <SectionError message="دریافت بازخورد کاربران ناموفق بود." onRetry={resource.reload} />
      ) : total === 0 ? (
        <EmptyState
          compact
          icon={HandThumbUpIcon}
          title="هنوز بازخوردی ثبت نشده"
          description="دانشجویان می‌توانند در چت پاسخ‌ها را ارزش‌گذاری کنند؛ نتیجه اینجا جمع می‌شود."
        />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-lg bg-success/10 p-3">
              <span className="inline-flex items-center gap-1.5 text-meta text-success">
                <HandThumbUpIcon className="h-4 w-4" aria-hidden="true" />
                مثبت
              </span>
              <p className="mt-1 text-2xl font-bold leading-none text-ink">
                <Num value={positive} />
              </p>
            </div>
            <div className="rounded-lg bg-danger/10 p-3">
              <span className="inline-flex items-center gap-1.5 text-meta text-danger">
                <HandThumbDownIcon className="h-4 w-4" aria-hidden="true" />
                منفی
              </span>
              <p className="mt-1 text-2xl font-bold leading-none text-ink">
                <Num value={negative} />
              </p>
            </div>
          </div>

          <div className="mt-4">
            <div className="mb-1 flex items-center justify-between text-sm">
              <span className="text-ink">نرخ رضایت</span>
              <span className="font-semibold text-ink">
                <Num value={satisfaction} />٪
              </span>
            </div>
            <div
              className="flex h-2.5 overflow-hidden rounded-full bg-surfaceMuted"
              role="img"
              aria-label={`نرخ رضایت ${toPersianDigits(satisfaction)} درصد`}
            >
              <div className="bg-success" style={{ width: `${positivePct}%` }} />
              <div className="bg-danger" style={{ width: `${negativePct}%` }} />
            </div>
            <p className="mt-2 text-meta text-muted">
              مجموع <Num value={total} /> بازخورد ثبت‌شده از ابتدا؛ بازخورد منفی در {RANGE_LABELS[days]} در
              «کارهای امروز» شمرده می‌شود.
            </p>
          </div>
        </>
      )}
    </Card>
  )
}

// --- Aside cards ------------------------------------------------------------

function TodayTasksCard({ resource, days }) {
  const data = resource.data
  const tasks = data?.tasks
  const items = [
    {
      key: 'pending_documents',
      label: 'اسناد در انتظار ایندکس',
      icon: ClockIcon,
      to: '/admin/documents?status=pending',
      tone: 'text-warning',
    },
    {
      key: 'error_documents',
      label: 'خطاهای ایندکس',
      icon: ExclamationTriangleIcon,
      to: '/admin/documents?status=error',
      tone: 'text-danger',
    },
    {
      key: 'unconfirmed_documents',
      label: 'شناسنامهٔ تأییدنشده',
      icon: DocumentTextIcon,
      to: '/admin/documents',
      tone: 'text-subtle',
    },
    {
      key: 'unfinished_jobs',
      label: 'jobهای ناتمام',
      icon: WrenchScrewdriverIcon,
      to: '/officer/ingest',
      tone: 'text-subtle',
    },
    {
      key: 'negative_feedback',
      label: `بازخورد منفی (${RANGE_LABELS[days]})`,
      icon: HandThumbDownIcon,
      to: '#feedback-heading',
      tone: 'text-subtle',
    },
  ]
  const total = tasks ? Object.values(tasks).reduce((sum, value) => sum + value, 0) : 0

  return (
    <Card className="p-5">
      <SectionHeader
        id="tasks-heading"
        icon={InboxIcon}
        title="کارهای امروز"
        action={
          tasks ? (
            <Badge variant={total ? 'warning' : 'success'} dot>
              {total ? `${toPersianDigits(total)} مورد` : 'همه‌چیز مرتب'}
            </Badge>
          ) : null
        }
      />

      {resource.loading && !data ? (
        <div className="space-y-2" aria-hidden="true">
          {[0, 1, 2, 3, 4].map((row) => (
            <Skeleton key={row} className="h-11 w-full rounded-lg" />
          ))}
        </div>
      ) : resource.error && !data ? (
        <SectionError message="دریافت کارهای امروز ناموفق بود." onRetry={resource.reload} />
      ) : (
        <ul className="-mx-2 divide-y divide-borderSubtle">
          {items.map((item) => {
            const count = tasks?.[item.key] ?? 0
            const Icon = item.icon
            const content = (
              <>
                <span className="flex min-w-0 items-center gap-2 text-sm text-ink">
                  <Icon
                    className={`h-4 w-4 flex-shrink-0 ${count ? item.tone : 'text-muted'}`}
                    aria-hidden="true"
                  />
                  {item.label}
                </span>
                <span className="flex flex-shrink-0 items-center gap-1">
                  <span className={`text-sm font-semibold ${count ? 'text-ink' : 'text-muted'}`}>
                    <Num value={count} />
                  </span>
                  <ChevronLeftIcon className="h-4 w-4 text-muted" aria-hidden="true" />
                </span>
              </>
            )
            const className =
              'flex min-h-[44px] items-center justify-between gap-3 rounded-lg px-2 py-2 ui-hover-row ui-press'
            return (
              <li key={item.key}>
                {item.to.startsWith('#') ? (
                  <a href={item.to} className={className}>
                    {content}
                  </a>
                ) : (
                  <Link to={item.to} className={className}>
                    {content}
                  </Link>
                )}
              </li>
            )
          })}
        </ul>
      )}
      <p className="mt-3 text-meta text-muted">
        بازخورد منفی در {RANGE_LABELS[days]} شمرده می‌شود؛ بقیهٔ موارد وضعیت زندهٔ سامانه‌اند.
      </p>
    </Card>
  )
}

function HealthCard({ resource, canSeeSettings }) {
  const data = resource.data
  const events = data?.fallback_events
  const lastEvent = events?.last

  const modeBadge = !data ? null : !data.configured ? (
    <Badge variant="neutral" dot>
      موتور غیرفعال
    </Badge>
  ) : data.reachable ? (
    <Badge variant="success" dot>
      متصل
    </Badge>
  ) : (
    <Badge variant="warning" dot>
      Mock — موتور در دسترس نیست
    </Badge>
  )

  return (
    <Card className="p-5">
      <SectionHeader
        id="health-heading"
        icon={ShieldCheckIcon}
        title="سلامت سامانه"
        action={modeBadge}
      />

      {resource.loading && !data ? (
        <div className="space-y-2" aria-hidden="true">
          {[0, 1, 2, 3, 4].map((row) => (
            <Skeleton key={row} className="h-8 w-full" />
          ))}
        </div>
      ) : resource.error && !data ? (
        <SectionError message="بررسی سلامت سامانه ناموفق بود." onRetry={resource.reload} />
      ) : (
        <>
          <dl className="divide-y divide-borderSubtle text-sm">
            <div className="flex items-center justify-between gap-3 py-2">
              <dt className="flex items-center gap-1.5 text-meta text-muted">
                <SignalIcon className="h-4 w-4" aria-hidden="true" />
                موتور پاسخ‌دهی
              </dt>
              <dd className="text-meta font-medium text-ink">
                {data.mode === 'live' ? 'حی و متصل' : data.configured ? 'Mock (آفلاین)' : 'غیرفعال'}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3 py-2">
              <dt className="flex items-center gap-1.5 text-meta text-muted">
                <CircleStackIcon className="h-4 w-4" aria-hidden="true" />
                مجموعهٔ فعال
              </dt>
              <dd className="min-w-0 truncate text-meta text-ink" title={data.collection || ''}>
                {data.collection || '—'}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3 py-2">
              <dt className="flex items-center gap-1.5 text-meta text-muted">
                <ServerStackIcon className="h-4 w-4" aria-hidden="true" />
                قطعه‌های ایندکس‌شده
              </dt>
              <dd className="text-meta text-ink">
                {data.indexed_chunks != null ? <Num value={data.indexed_chunks} /> : '—'}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3 py-2">
              <dt className="flex items-center gap-1.5 text-meta text-muted">
                <CpuChipIcon className="h-4 w-4" aria-hidden="true" />
                مدل embedding
              </dt>
              <dd className="min-w-0 truncate text-meta text-ink" title={data.embedding_model || ''}>
                {data.embedding_model || '—'}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3 py-2">
              <dt className="flex items-center gap-1.5 text-meta text-muted">
                <CpuChipIcon className="h-4 w-4" aria-hidden="true" />
                مدل reranker
              </dt>
              <dd className="min-w-0 truncate text-meta text-ink" title={data.reranker_model || ''}>
                {data.reranker_model || '—'}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3 py-2">
              <dt className="flex items-center gap-1.5 text-meta text-muted">
                <BoltIcon className="h-4 w-4" aria-hidden="true" />
                حالت Agentic V2
              </dt>
              <dd>
                <Badge variant={data.agentic_v2_enabled ? 'info' : 'neutral'}>
                  {data.agentic_v2_enabled ? 'فعال' : 'خاموش'}
                </Badge>
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3 py-2">
              <dt className="flex items-center gap-1.5 text-meta text-muted">
                <ArrowPathIcon className="h-4 w-4" aria-hidden="true" />
                بازایندکس
              </dt>
              <dd>
                <Badge variant={data.reindex_pending ? 'warning' : 'success'}>
                  {data.reindex_pending ? 'در انتظار' : 'همگام'}
                </Badge>
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3 py-2">
              <dt className="flex items-center gap-1.5 text-meta text-muted">
                <ClockIcon className="h-4 w-4" aria-hidden="true" />
                آخرین ایندکس سند
              </dt>
              <dd className="text-meta text-ink" title={data.last_indexed_at || ''}>
                {relativeTime(data.last_indexed_at)}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3 py-2">
              <dt className="flex items-center gap-1.5 text-meta text-muted">
                <ArrowPathIcon className="h-4 w-4" aria-hidden="true" />
                آخرین تغییر تنظیمات
              </dt>
              <dd className="text-meta text-ink" title={data.settings_updated_at || ''}>
                {relativeTime(data.settings_updated_at)}
              </dd>
            </div>
          </dl>

          <div
            className={`mt-3 rounded-lg px-3 py-2 text-meta ${
              events?.count_24h ? 'bg-warning/10 text-warning' : 'bg-success/10 text-success'
            }`}
          >
            <p className="flex items-center gap-1.5 font-medium">
              {events?.count_24h ? (
                <ExclamationTriangleIcon className="h-4 w-4 flex-shrink-0" aria-hidden="true" />
              ) : (
                <CheckCircleIcon className="h-4 w-4 flex-shrink-0" aria-hidden="true" />
              )}
              رخدادهای fallback در ۲۴ ساعت گذشته: <Num value={events?.count_24h ?? 0} />
            </p>
            {lastEvent ? (
              <p className="mt-1 line-clamp-2 text-ink" title={lastEvent.message}>
                آخرین: {lastEvent.message}
              </p>
            ) : (
              <p className="mt-1 text-ink">هیچ افت کیفیتی ثبت نشده است.</p>
            )}
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-1">
            <TextLink to="/admin/chat">آزمایش در چت</TextLink>
            <TextLink to="/admin/documents">اسناد</TextLink>
            <TextLink to="/officer/ingest">بارگذاری</TextLink>
            {canSeeSettings && <TextLink to="/admin/settings">تنظیمات</TextLink>}
          </div>
        </>
      )}
    </Card>
  )
}

function ActivityCard({ resource }) {
  const items = Array.isArray(resource.data?.activity) ? resource.data.activity : []

  return (
    <Card className="p-5">
      <SectionHeader
        id="activity-heading"
        icon={ClockIcon}
        title="آخرین فعالیت‌ها"
        action={<Badge variant="neutral">زنده</Badge>}
      />

      {resource.loading && !resource.data ? (
        <div className="space-y-2" aria-hidden="true">
          {[0, 1, 2, 3].map((row) => (
            <Skeleton key={row} className="h-14 w-full rounded-lg" />
          ))}
        </div>
      ) : resource.error && !resource.data ? (
        <SectionError message="دریافت فعالیت‌های اخیر ناموفق بود." onRetry={resource.reload} />
      ) : items.length === 0 ? (
        <EmptyState
          compact
          icon={ClockIcon}
          title="فعالیتی ثبت نشده"
          description="با بارگذاری سند یا شروع اولین گفتگو، تایم‌لاین اینجا پر می‌شود."
        />
      ) : (
        <ol className="-mx-2">
          {items.map((item) => {
            const kind = ACTIVITY_KINDS[item.kind] || ACTIVITY_KINDS.event
            const Icon = kind.icon
            const status =
              item.kind === 'document'
                ? DOC_STATUS[item.status]
                : item.kind === 'job'
                  ? JOB_STATUS[item.status]
                  : item.kind === 'event'
                    ? { label: item.status === 'error' ? 'خطا' : 'هشدار', variant: item.status === 'error' ? 'danger' : 'warning' }
                    : null
            return (
              <li key={item.id}>
                <Link
                  to={kind.to}
                  className="flex min-h-[52px] items-start gap-3 rounded-lg px-2 py-2 ui-hover-row ui-press"
                >
                  <span className="mt-0.5 flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg bg-surfaceMuted text-subtle">
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm text-ink" title={item.title}>
                      {item.title}
                    </span>
                    <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-meta text-muted">
                      <span>{kind.label}</span>
                      {item.actor && <span>· {item.actor}</span>}
                      <time dateTime={item.ts || undefined}>{relativeTime(item.ts)}</time>
                    </span>
                  </span>
                  {status && (
                    <Badge variant={status.variant} size="sm" className="mt-1 flex-shrink-0">
                      {status.label}
                    </Badge>
                  )}
                </Link>
              </li>
            )
          })}
        </ol>
      )}
    </Card>
  )
}

// --- Print report -----------------------------------------------------------

function PrintReport({ analytics, operations, health, days, user }) {
  const a = analytics.data
  if (!a) return null
  const o = operations.data
  const h = health.data
  const top = Array.isArray(a.top_questions) ? a.top_questions : []
  const chart = Array.isArray(a.questions_over_time) ? a.questions_over_time : []

  return (
    <section className="print-report hidden print:block">
      <header className="mb-6 border-b border-kntu-gray-300 pb-4">
        <p className="text-sm">دانشگاه صنعتی خواجه نصیرالدین طوسی — دستیار آموزش</p>
        <h2 className="mt-1 text-2xl font-bold">گزارش داشبورد مدیریت</h2>
        <p className="mt-1 text-sm">
          بازه: {RANGE_LABELS[days]} — تاریخ گزارش: {formatJalali(todayIso(), { withWeekday: true })}
        </p>
        <p className="text-sm">تهیه‌کننده: {user?.name || user?.username || '—'}</p>
      </header>

      <h3 className="mb-2 text-lg font-bold">شاخص‌های کلیدی</h3>
      <table className="mb-6 w-full text-right text-sm">
        <thead>
          <tr className="border-b border-kntu-gray-300">
            <th className="px-2 py-1.5 text-start font-medium">شاخص</th>
            <th className="px-2 py-1.5 text-start font-medium">در بازه</th>
            <th className="px-2 py-1.5 text-start font-medium">بازهٔ قبل</th>
            <th className="px-2 py-1.5 text-start font-medium">مجموع</th>
          </tr>
        </thead>
        <tbody>
          {[
            ['پرسش‌ها', a.range_counts.questions, a.previous_counts.questions, a.total_questions],
            ['گفتگوها', a.range_counts.sessions, a.previous_counts.sessions, a.total_sessions],
            ['کاربران فعال', a.range_counts.active_users, a.previous_counts.active_users, a.active_users],
            ['اسناد جدید', a.range_counts.documents, a.previous_counts.documents, a.total_documents],
          ].map(([label, current, previous, total]) => (
            <tr key={label} className="border-b border-kntu-gray-200">
              <td className="px-2 py-1.5">{label}</td>
              <td className="px-2 py-1.5">{toPersianDigits(current)}</td>
              <td className="px-2 py-1.5">{toPersianDigits(previous)}</td>
              <td className="px-2 py-1.5">{toPersianDigits(total)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3 className="mb-2 text-lg font-bold">روند پرسش‌ها</h3>
      <table className="mb-6 w-full text-right text-sm">
        <thead>
          <tr className="border-b border-kntu-gray-300">
            <th className="px-2 py-1.5 text-start font-medium">بازه</th>
            <th className="px-2 py-1.5 text-start font-medium">تعداد پرسش</th>
          </tr>
        </thead>
        <tbody>
          {chart.map((point) => (
            <tr key={point.date} className="border-b border-kntu-gray-200">
              <td className="px-2 py-1.5">
                {days === 7 ? point.label || formatJalaliShort(point.date) : formatJalaliShort(point.date)}
              </td>
              <td className="px-2 py-1.5">{toPersianDigits(point.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3 className="mb-2 text-lg font-bold">وضعیت اسناد</h3>
      <table className="mb-6 w-full text-right text-sm">
        <tbody>
          {(a.documents_by_status || []).map((row) => (
            <tr key={row.label} className="border-b border-kntu-gray-200">
              <td className="px-2 py-1.5">{row.label}</td>
              <td className="px-2 py-1.5">{toPersianDigits(row.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3 className="mb-2 text-lg font-bold">پرتکرارترین پرسش‌ها</h3>
      <table className="mb-6 w-full text-right text-sm">
        <thead>
          <tr className="border-b border-kntu-gray-300">
            <th className="px-2 py-1.5 text-start font-medium">پرسش</th>
            <th className="px-2 py-1.5 text-start font-medium">تعداد</th>
          </tr>
        </thead>
        <tbody>
          {top.map((row, index) => (
            <tr key={`${row.question}-${index}`} className="border-b border-kntu-gray-200">
              <td className="px-2 py-1.5">{row.question}</td>
              <td className="px-2 py-1.5">{toPersianDigits(row.count)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {o && (
        <>
          <h3 className="mb-2 text-lg font-bold">کارهای امروز</h3>
          <table className="mb-6 w-full text-right text-sm">
            <tbody>
              {[
                ['اسناد در انتظار ایندکس', o.tasks.pending_documents],
                ['خطاهای ایندکس', o.tasks.error_documents],
                ['شناسنامهٔ تأییدنشده', o.tasks.unconfirmed_documents],
                ['jobهای ناتمام', o.tasks.unfinished_jobs],
                [`بازخورد منفی (${RANGE_LABELS[days]})`, o.tasks.negative_feedback],
              ].map(([label, value]) => (
                <tr key={label} className="border-b border-kntu-gray-200">
                  <td className="px-2 py-1.5">{label}</td>
                  <td className="px-2 py-1.5">{toPersianDigits(value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {h && (
        <>
          <h3 className="mb-2 text-lg font-bold">سلامت سامانه</h3>
          <table className="mb-6 w-full text-right text-sm">
            <tbody>
              {[
                ['وضعیت موتور', h.reachable ? 'متصل' : h.configured ? 'Mock (آفلاین)' : 'غیرفعال'],
                ['مجموعهٔ فعال', h.collection || '—'],
                ['قطعه‌های ایندکس‌شده', h.indexed_chunks != null ? toPersianDigits(h.indexed_chunks) : '—'],
                ['حالت Agentic V2', h.agentic_v2_enabled ? 'فعال' : 'خاموش'],
                ['بازایندکس', h.reindex_pending ? 'در انتظار' : 'همگام'],
                ['رخدادهای fallback (۲۴ ساعت)', toPersianDigits(h.fallback_events?.count_24h ?? 0)],
              ].map(([label, value]) => (
                <tr key={label} className="border-b border-kntu-gray-200">
                  <td className="px-2 py-1.5">{label}</td>
                  <td className="px-2 py-1.5">{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      <footer className="mt-6 text-xs">
        این گزارش به‌صورت خودکار از دادهٔ واقعی سامانه تولید شده است. آمار «نمونه» در این نسخهٔ چاپی
        با علامت مشخص نشده‌اند؛ برای مشاهدهٔ برچسب‌ها از نسخهٔ صفحه استفاده کنید.
      </footer>
    </section>
  )
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function AdminDashboardPage() {
  const { currentUser } = useAuth()
  const [rangeParam, setRangeParam] = useUrlTab('range', '7')
  const days = ['7', '30', '90'].includes(rangeParam) ? Number(rangeParam) : 7

  const analytics = useResource(() => adminService.getAnalytics(days), [days])
  const operations = useResource(() => adminService.getOperations(days), [days])
  const health = useResource(adminService.getEngineHealth)

  const data = analytics.data
  const trends = data?.trends || {}
  const sparklines = data?.sparklines || {}
  const counts = data?.range_counts || {}

  const refreshAll = () => {
    analytics.reload()
    operations.reload()
    health.reload()
  }

  const hasAnalytics = Boolean(data)

  const kpis = [
    {
      id: 'questions',
      icon: ChatBubbleLeftRightIcon,
      label: 'پرسش‌ها',
      hint: 'در بازهٔ انتخابی',
      value: counts.questions ?? 0,
      total: data?.total_questions,
      totalLabel: 'مجموع پرسش‌ها',
      trend: trends.questions,
      series: sparklines.questions,
      to: '#questions-heading',
    },
    {
      id: 'sessions',
      icon: QueueListIcon,
      label: 'گفتگوها',
      hint: 'شروع‌شده در بازه',
      value: counts.sessions ?? 0,
      total: data?.total_sessions,
      totalLabel: 'مجموع گفتگوها',
      trend: trends.sessions,
      series: sparklines.sessions,
      to: '/admin/users',
    },
    {
      id: 'users',
      icon: UsersIcon,
      label: 'کاربران فعال',
      hint: 'با گفتگو در بازه',
      value: counts.active_users ?? 0,
      total: data?.active_users,
      totalLabel: 'مجموع کاربران فعال',
      trend: trends.active_users,
      series: sparklines.active_users,
      to: '/admin/users',
    },
    {
      id: 'documents',
      icon: DocumentTextIcon,
      label: 'اسناد جدید',
      hint: 'بارگذاری‌شده در بازه',
      value: counts.documents ?? 0,
      total: data?.total_documents,
      totalLabel: 'مجموع اسناد',
      trend: trends.documents,
      series: sparklines.documents,
      to: '/admin/documents',
    },
  ]

  return (
    <ContentContainer size="wide" className="space-y-6">
      <div className="space-y-6 print:hidden">
        <PageHeader
          title="داشبورد مدیریت"
          breadcrumb="پنل مدیریت سامانه"
          description="کارهای امروز، سلامت سامانه و روند استفاده در یک نگاه."
          actions={[
            {
              label: 'گفتگوی آزمایشی',
              icon: ChatBubbleLeftRightIcon,
              to: '/admin/chat',
            },
            {
              label: 'گزارش',
              icon: PrinterIcon,
              onClick: () => window.print(),
              disabled: !hasAnalytics,
            },
            {
              label: 'بارگذاری سند',
              icon: DocumentArrowUpIcon,
              to: '/admin/documents',
              variant: 'primary',
            },
          ]}
        />

        {/* Range + freshness strip (roadmap 1.3 top bar). The two main actions
            live in PageHeader so they keep the same place as every other page. */}
        <section
          aria-label="بازهٔ گزارش و به‌روزرسانی"
          className="flex flex-col gap-3 rounded-xl border border-borderSubtle bg-surface p-3 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex flex-wrap items-center gap-3">
            <SegmentedControl
              options={RANGE_OPTIONS}
              value={String(days)}
              onChange={setRangeParam}
              ariaLabel="بازهٔ زمانی داشبورد"
            />
            <span className="text-meta text-muted">داده‌های {RANGE_LABELS[days]}</span>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 sm:justify-end">
            {analytics.error && hasAnalytics && (
              <span className="text-meta text-danger">به‌روزرسانی ناموفق بود؛ دادهٔ قبلی نمایش داده می‌شود.</span>
            )}
            {analytics.updatedAt && (
              <span className="text-meta text-muted">آخرین به‌روزرسانی: {relativeTime(analytics.updatedAt)}</span>
            )}
            <Button
              variant="ghost"
              size="sm"
              icon={ArrowPathIcon}
              loading={analytics.loading || operations.loading || health.loading}
              onClick={refreshAll}
            >
              به‌روزرسانی
            </Button>
          </div>
        </section>

        {/* KPI row */}
        <section aria-labelledby="kpi-heading" aria-busy={analytics.loading || undefined}>
          <h2 id="kpi-heading" className="sr-only">
            شاخص‌های کلیدی
          </h2>
          {analytics.error && !hasAnalytics ? (
            <Card className="p-5">
              <SectionError message="دریافت آمار داشبورد ناموفق بود." onRetry={analytics.reload} />
            </Card>
          ) : !hasAnalytics ? (
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {[0, 1, 2, 3].map((index) => (
                <Card key={index} className="p-5">
                  <div className="space-y-3" aria-hidden="true">
                    <Skeleton className="h-9 w-9 rounded-lg" />
                    <Skeleton className="h-6 w-20" />
                    <Skeleton className="h-3 w-24" />
                    <Skeleton className="h-8 w-full" />
                  </div>
                </Card>
              ))}
            </div>
          ) : (
            <div className={`grid grid-cols-2 gap-4 lg:grid-cols-4 ${analytics.loading ? 'opacity-70' : ''}`}>
              {kpis.map((kpi, index) => (
                <KpiCard key={kpi.id} index={index} {...kpi} />
              ))}
            </div>
          )}
        </section>

        {/* Main grid: analytics column + today/health/activity rail */}
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
          <div className="min-w-0 space-y-6">
            <QuestionsTrendCard resource={analytics} days={days} />

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <DocumentsStatusCard resource={analytics} />
              <AgentModeCard resource={analytics} />
            </div>

            <TopQuestionsCard resource={analytics} days={days} />
            <FeedbackCard resource={analytics} days={days} />
          </div>

          <aside aria-label="کارها، سلامت و فعالیت" className="min-w-0 space-y-6">
            <TodayTasksCard resource={operations} days={days} />
            <HealthCard resource={health} canSeeSettings={currentUser?.admin_level === 'super'} />
            <ActivityCard resource={operations} />
          </aside>
        </div>

        <p className="text-meta text-muted">
          داشبورد هر ۳۰ ثانیه خودکار بازخوانی نمی‌شود؛ برای دیدن آخرین وضعیت از «به‌روزرسانی» استفاده کنید.
          دادهٔ «نمونه» فقط وقتی نمایش داده می‌شود که پایگاه داده هیچ فعالیت واقعی نداشته باشد و همیشه برچسب
          دارد.
        </p>
      </div>

      <PrintReport
        analytics={analytics}
        operations={operations}
        health={health}
        days={days}
        user={currentUser}
      />
    </ContentContainer>
  )
}
