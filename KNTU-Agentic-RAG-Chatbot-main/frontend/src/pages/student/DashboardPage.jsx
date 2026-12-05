import { Link } from 'react-router-dom'
import {
  ArrowLeftIcon,
  ArrowPathIcon,
  BookmarkIcon,
  CalendarDaysIcon,
  ChatBubbleLeftRightIcon,
  ClockIcon,
  ExclamationTriangleIcon,
  PlusIcon,
  QuestionMarkCircleIcon,
  SparklesIcon,
  UserCircleIcon,
} from '@heroicons/react/24/outline'
import { useAuth } from '../../context/AuthContext'
import useResource from '../../hooks/useResource'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import EmptyState from '../../components/ui/EmptyState'
import Num from '../../components/ui/Num'
import Skeleton from '../../components/ui/Skeleton'
import {
  JALALI_MONTHS,
  formatJalali,
  jalaliFromIso,
  toPersianDigits,
  todayIso,
} from '../../utils/jalali'
import * as chatService from '../../services/chatService'
import * as authService from '../../services/authService'
import * as calendarService from '../../services/calendarService'

// ---------------------------------------------------------------------------
// Data (roadmap 1.2)
//
// Every number and list on this page comes from a real endpoint — there is no
// placeholder content. The only new dependency is `/calendar/upcoming`, a
// read-only look-ahead that exposes shared academic events to signed-in users;
// officer notes stay admin-only.
// ---------------------------------------------------------------------------

const loadChatStats = () => chatService.getChatStats()
const loadSessions = () => chatService.getSessions()
const loadSuggested = () => chatService.getSuggested()
const loadSavedAnswers = () => authService.getSavedAnswers()
const loadStudentFacts = () => authService.getStudentFacts()
const loadDeadlines = () => calendarService.getUpcomingEvents(30)

// ---------------------------------------------------------------------------
// Formatting helpers
// ---------------------------------------------------------------------------

function greetingForHour(hour) {
  if (hour < 12) return 'صبح بخیر'
  if (hour < 17) return 'بعدازظهر بخیر'
  return 'شب بخیر'
}

function relativeTime(iso) {
  if (!iso) return ''
  const then = new Date(iso)
  if (Number.isNaN(then.getTime())) return ''
  const minutes = Math.floor((Date.now() - then.getTime()) / 60000)
  if (minutes < 1) return 'همین حالا'
  if (minutes < 60) return `${toPersianDigits(minutes)} دقیقه پیش`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${toPersianDigits(hours)} ساعت پیش`
  const days = Math.floor(hours / 24)
  if (days === 1) return 'دیروز'
  if (days < 30) return `${toPersianDigits(days)} روز پیش`
  return formatJalali(String(iso).slice(0, 10))
}

function jalaliRange(start, end) {
  if (!start) return ''
  if (!end || end === start) return formatJalali(start)
  const a = jalaliFromIso(start)
  const b = jalaliFromIso(end)
  if (a.jy === b.jy && a.jm === b.jm) {
    return `${toPersianDigits(a.jd)} تا ${toPersianDigits(b.jd)} ${JALALI_MONTHS[a.jm - 1]} ${toPersianDigits(a.jy)}`
  }
  return `${formatJalali(start)} تا ${formatJalali(end)}`
}

function daysUntil(iso) {
  const start = new Date(`${todayIso()}T00:00:00`)
  const target = new Date(`${iso}T00:00:00`)
  return Math.round((target - start) / 86400000)
}

function deadlineHint(event) {
  const today = todayIso()
  if (event.start_date <= today && (!event.end_date || event.end_date >= today)) {
    return 'در جریان'
  }
  const days = daysUntil(event.start_date)
  if (days === 0) return 'امروز'
  if (days === 1) return 'فردا'
  if (days > 1) return `${toPersianDigits(days)} روز مانده`
  return ''
}

const EVENT_TYPES = {
  add_drop: { label: 'ثبت‌نام', variant: 'warning' },
  exam: { label: 'آزمون', variant: 'info' },
  other: { label: 'آموزشی', variant: 'neutral' },
}

const FACT_LABELS = {
  term: 'ترم جاری',
  entry_year: 'سال ورود',
  major: 'رشته',
  units_passed: 'واحدهای گذرانده',
  status: 'وضعیت تحصیلی',
}

function normalizeSuggestions(payload) {
  const prompts = Array.isArray(payload?.prompts) ? payload.prompts : []
  if (prompts.length) {
    return prompts.map((prompt) => ({
      id: prompt.id,
      text: prompt.prompt_text,
      category: prompt.category,
    }))
  }
  const questions = Array.isArray(payload?.questions) ? payload.questions : []
  return questions.map((text, index) => ({ id: `q-${index}`, text, category: null }))
}

// ---------------------------------------------------------------------------
// Building blocks
// ---------------------------------------------------------------------------

function SectionHeader({ icon: Icon, title, action, id }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-3">
      <h2 id={id} className="flex min-w-0 items-center gap-2 text-section text-ink">
        {Icon && <Icon className="h-5 w-5 flex-shrink-0 text-primary" aria-hidden="true" />}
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

// --- Hero: continue the latest conversation ---------------------------------

function ContinueCard({ session, totalSessions, loading, error, onRetry }) {
  if (loading) {
    return (
      <div className="rounded-xl border border-borderSubtle bg-surface p-6" aria-hidden="true">
        <Skeleton className="h-3 w-24" />
        <Skeleton className="mt-3 h-6 w-2/3" />
        <Skeleton className="mt-2 h-3 w-1/3" />
        <div className="mt-5 flex flex-wrap gap-2">
          <Skeleton className="h-11 w-36 rounded-lg" />
          <Skeleton className="h-11 w-32 rounded-lg" />
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <Card className="p-6">
        <SectionError message="دریافت گفتگوهای شما ناموفق بود." onRetry={onRetry} />
      </Card>
    )
  }

  return (
    <section
      aria-labelledby="continue-heading"
      className="relative overflow-hidden rounded-xl bg-kntu-navy p-6 text-white shadow-card ring-1 ring-inset ring-white/10"
    >
      <p className="text-meta text-white/75">
        {session ? 'ادامهٔ آخرین گفتگو' : 'اولین قدم'}
      </p>
      <h2 id="continue-heading" className="mt-1 break-words text-section">
        {session ? session.title || 'گفتگوی بدون عنوان' : 'هنوز گفتگویی شروع نکرده‌اید'}
      </h2>
      <p className="mt-2 max-w-xl text-sm leading-relaxed text-white/80">
        {session
          ? `${relativeTime(session.created_at)} — از ${toPersianDigits(totalSessions)} گفتگوی شما، همین‌جا می‌توانید ادامه دهید.`
          : 'پرسش خود را دربارهٔ آیین‌نامه‌ها و مقررات آموزشی بپرسید؛ پاسخ همراه با منبع رسمی ارائه می‌شود.'}
      </p>

      <div className="mt-5 flex flex-col gap-2 sm:flex-row">
        {session ? (
          <Link
            to={`/chat/${session.id}`}
            className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-lg bg-white px-4 text-sm font-semibold text-kntu-navy ui-hover-surface ui-press"
          >
            <ChatBubbleLeftRightIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            ادامهٔ گفتگو
          </Link>
        ) : null}
        <Link
          to="/chat"
          className={`inline-flex min-h-[44px] items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold ui-press ${
            session
              ? 'border border-white/35 text-white ui-hover-on-dark'
              : 'bg-white text-kntu-navy ui-hover-surface'
          }`}
        >
          <PlusIcon className="h-[18px] w-[18px]" aria-hidden="true" />
          {session ? 'گفتگوی جدید' : 'شروع اولین گفتگو'}
        </Link>
      </div>
    </section>
  )
}

// --- Suggested questions (FAQs) --------------------------------------------

function SuggestedCard({ resource }) {
  const items = normalizeSuggestions(resource.data).slice(0, 4)

  return (
    <Card className="p-5">
      <SectionHeader
        id="suggested-heading"
        icon={SparklesIcon}
        title="پرسش‌های پیشنهادی"
        action={<TextLink to="/chat">در چت</TextLink>}
      />
      <p className="-mt-1 mb-3 text-sm leading-relaxed text-muted">
        پرسش‌های پرتکرار دانشجویان؛ با انتخاب هر مورد، پرسش در گفتگو آماده می‌شود.
      </p>

      {resource.loading ? (
        <div className="space-y-2" aria-hidden="true">
          {[0, 1, 2, 3].map((row) => (
            <Skeleton key={row} className="h-[52px] w-full rounded-lg" />
          ))}
        </div>
      ) : resource.error ? (
        <SectionError message="دریافت پرسش‌های پیشنهادی ناموفق بود." onRetry={resource.reload} />
      ) : items.length === 0 ? (
        <EmptyState
          compact
          icon={QuestionMarkCircleIcon}
          title="پرسشی برای پیشنهاد ثبت نشده"
          description="می‌توانید همین حالا پرسش خودتان را در چت بپرسید."
          action={
            <Link
              to="/chat"
              className="inline-flex min-h-[44px] items-center gap-2 rounded-lg bg-primarySolid px-4 text-sm font-medium text-white ui-hover-primary ui-press"
            >
              <ChatBubbleLeftRightIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              رفتن به چت
            </Link>
          }
        />
      ) : (
        <ul className="space-y-2">
          {items.map((item) => (
            <li key={item.id}>
              <Link
                to="/chat"
                state={{ prefill: item.text }}
                className="flex min-h-[52px] items-center gap-3 rounded-lg border border-borderSubtle bg-surface px-3 py-2.5 ui-hover-border ui-press"
              >
                <QuestionMarkCircleIcon
                  className="h-[18px] w-[18px] flex-shrink-0 text-muted"
                  aria-hidden="true"
                />
                <span className="min-w-0 flex-1 text-body leading-relaxed text-ink">
                  <span className="line-clamp-2">{item.text}</span>
                  {item.category && (
                    <span className="mt-1 block text-meta text-muted">{item.category}</span>
                  )}
                </span>
                <ArrowLeftIcon className="h-4 w-4 flex-shrink-0 text-muted" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

// --- Saved answers ----------------------------------------------------------

function sourceCount(answer) {
  return Array.isArray(answer.sources) ? answer.sources.length : 0
}

function SavedAnswersCard({ resource }) {
  const answers = (Array.isArray(resource.data) ? resource.data : []).slice(0, 3)

  return (
    <Card className="p-5">
      <SectionHeader
        id="saved-heading"
        icon={BookmarkIcon}
        title="آخرین پاسخ‌های ذخیره‌شده"
        action={<TextLink to="/profile">همه</TextLink>}
      />

      {resource.loading ? (
        <div className="space-y-2" aria-hidden="true">
          {[0, 1, 2].map((row) => (
            <Skeleton key={row} className="h-16 w-full rounded-lg" />
          ))}
        </div>
      ) : resource.error ? (
        <SectionError message="دریافت پاسخ‌های ذخیره‌شده ناموفق بود." onRetry={resource.reload} />
      ) : answers.length === 0 ? (
        <EmptyState
          compact
          icon={BookmarkIcon}
          title="هنوز پاسخی ذخیره نکرده‌اید"
          description="در چت، پاسخ‌های مفید را با دکمهٔ ذخیره نگه دارید تا اینجا نمایش داده شوند."
        />
      ) : (
        <ul className="space-y-2">
          {answers.map((answer) => {
            const count = sourceCount(answer)
            return (
              <li key={answer.id} className="rounded-lg border border-borderSubtle p-3">
                <p className="line-clamp-2 text-body leading-relaxed text-ink">{answer.question}</p>
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                  <span className="text-meta text-muted">
                    {formatJalali(String(answer.created_at).slice(0, 10))}
                  </span>
                  <Badge variant={count ? 'info' : 'neutral'} size="sm" dot={false}>
                    {count ? `${toPersianDigits(count)} منبع` : 'بدون منبع'}
                  </Badge>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}

// --- Recent sessions --------------------------------------------------------

function RecentSessionsCard({ resource }) {
  const sessions = (Array.isArray(resource.data) ? resource.data : []).slice(0, 4)

  return (
    <Card className="p-5">
      <SectionHeader
        id="recent-heading"
        icon={ClockIcon}
        title="گفتگوهای اخیر"
        action={<TextLink to="/chat">همه</TextLink>}
      />

      {resource.loading ? (
        <div className="space-y-1" aria-hidden="true">
          {[0, 1, 2, 3].map((row) => (
            <Skeleton key={row} className="h-11 w-full rounded-lg" />
          ))}
        </div>
      ) : resource.error ? (
        <SectionError message="دریافت گفتگوها ناموفق بود." onRetry={resource.reload} />
      ) : sessions.length === 0 ? (
        <EmptyState
          compact
          icon={ChatBubbleLeftRightIcon}
          title="گفتگویی ثبت نشده"
          description="اولین پرسش خود را بپرسید تا گفتگوهایتان اینجا فهرست شود."
        />
      ) : (
        <ul className="-mx-1">
          {sessions.map((session) => (
            <li key={session.id}>
              <Link
                to={`/chat/${session.id}`}
                className="flex min-h-[44px] items-center justify-between gap-3 rounded-lg px-2 py-2 ui-hover-row ui-press"
              >
                <span className="flex min-w-0 items-center gap-2">
                  <ChatBubbleLeftRightIcon
                    className="h-4 w-4 flex-shrink-0 text-muted"
                    aria-hidden="true"
                  />
                  <span className="truncate text-body text-ink">
                    {session.title || 'گفتگوی بدون عنوان'}
                  </span>
                </span>
                <span className="flex-shrink-0 text-meta text-muted">
                  {relativeTime(session.created_at)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

// --- Rail: upcoming deadlines ----------------------------------------------

function DeadlinesCard({ resource }) {
  const events = (Array.isArray(resource.data?.events) ? resource.data.events : []).slice(0, 4)

  return (
    <Card className="p-5">
      <SectionHeader id="deadlines-heading" icon={CalendarDaysIcon} title="مهلت‌های پیش‌رو" />

      {resource.loading ? (
        <div className="space-y-2" aria-hidden="true">
          {[0, 1, 2].map((row) => (
            <Skeleton key={row} className="h-16 w-full rounded-lg" />
          ))}
        </div>
      ) : resource.error ? (
        <SectionError message="دریافت مهلت‌های تقویم آموزشی ناموفق بود." onRetry={resource.reload} />
      ) : events.length === 0 ? (
        <EmptyState
          compact
          icon={CalendarDaysIcon}
          title="مهلتی در ۳۰ روز آینده ثبت نشده"
          description="رویدادهای تقویم آموزشی دانشگاه به‌صورت خودکار اینجا نمایش داده می‌شوند."
        />
      ) : (
        <ul className="space-y-2">
          {events.map((event) => {
            const type = EVENT_TYPES[event.event_type] || EVENT_TYPES.other
            const hint = deadlineHint(event)
            return (
              <li key={event.id} className="rounded-lg border border-borderSubtle p-3">
                <p className="text-body font-medium leading-relaxed text-ink">{event.title}</p>
                <div className="mt-1 flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
                  <p className="text-meta text-muted">
                    {jalaliRange(event.start_date, event.end_date)}
                    {hint ? ` — ${hint}` : ''}
                  </p>
                  <Badge variant={type.variant} size="sm">
                    {type.label}
                  </Badge>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}

// --- Rail: student memory (term, major, status) -----------------------------

function TermCard({ resource }) {
  const facts = Array.isArray(resource.data) ? resource.data : []
  const structured = facts
    .filter((fact) => FACT_LABELS[fact.key])
    .sort(
      (a, b) =>
        Object.keys(FACT_LABELS).indexOf(a.key) - Object.keys(FACT_LABELS).indexOf(b.key)
    )

  return (
    <Card className="p-5">
      <SectionHeader
        id="term-heading"
        icon={UserCircleIcon}
        title="وضعیت تحصیلی"
        action={structured.length ? <TextLink to="/profile">مدیریت</TextLink> : null}
      />

      {resource.loading ? (
        <div className="space-y-2" aria-hidden="true">
          {[0, 1, 2].map((row) => (
            <Skeleton key={row} className="h-8 w-full" />
          ))}
        </div>
      ) : resource.error ? (
        <SectionError message="دریافت حافظهٔ دانشجو ناموفق بود." onRetry={resource.reload} />
      ) : structured.length === 0 ? (
        <EmptyState
          compact
          icon={UserCircleIcon}
          title="اطلاعات تحصیلی ثبت نشده"
          description="با ثبت ترم، رشته و سال ورود، پاسخ‌ها دقیق‌تر با وضعیت شما تطبیق داده می‌شوند."
          action={
            <Link
              to="/profile"
              className="inline-flex min-h-[44px] items-center gap-2 rounded-lg bg-primarySolid px-4 text-sm font-medium text-white ui-hover-primary ui-press"
            >
              تکمیل در پروفایل
            </Link>
          }
        />
      ) : (
        <dl className="divide-y divide-borderSubtle">
          {structured.map((fact) => (
            <div key={fact.id} className="flex items-center justify-between gap-3 py-2">
              <dt className="text-meta text-muted">{FACT_LABELS[fact.key]}</dt>
              <dd className="flex min-w-0 items-center gap-1.5">
                <span className="truncate text-sm font-medium text-ink">
                  <Num value={fact.value} />
                </span>
                <Badge variant={fact.source === 'admin' ? 'success' : 'neutral'} size="sm">
                  {fact.source === 'admin' ? 'رسمی' : 'اظهارشده'}
                </Badge>
              </dd>
            </div>
          ))}
        </dl>
      )}
    </Card>
  )
}

// --- Rail: compact stats ----------------------------------------------------

function StatTile({ icon: Icon, label, value }) {
  return (
    <div className="rounded-lg bg-surfaceSubtle p-3">
      <Icon className="h-4 w-4 text-muted" aria-hidden="true" />
      <p className="mt-1.5 text-xl font-bold leading-none text-ink">
        <Num value={value} />
      </p>
      <p className="mt-1 text-meta text-muted">{label}</p>
    </div>
  )
}

function StatsCard({ stats, saved, facts }) {
  const tiles = [
    {
      key: 'questions',
      icon: ChatBubbleLeftRightIcon,
      label: 'سؤال پرسیده‌شده',
      value: stats.data?.total_questions ?? 0,
    },
    {
      key: 'sessions',
      icon: ClockIcon,
      label: 'گفتگو',
      value: stats.data?.total_sessions ?? 0,
    },
    {
      key: 'saved',
      icon: BookmarkIcon,
      label: 'پاسخ ذخیره‌شده',
      value: Array.isArray(saved.data) ? saved.data.length : 0,
    },
    {
      key: 'facts',
      icon: SparklesIcon,
      label: 'دادهٔ حافظه',
      value: Array.isArray(facts.data) ? facts.data.length : 0,
    },
  ]
  const loading = stats.loading || saved.loading || facts.loading
  // A missing metric is not the same as zero — if any source failed, offer a
  // retry instead of quietly rendering a false 0.
  const failed = stats.error || saved.error || facts.error

  return (
    <Card className="p-5">
      <SectionHeader id="stats-heading" icon={ChatBubbleLeftRightIcon} title="آمار شما" />
      {loading ? (
        <div className="grid grid-cols-2 gap-2" aria-hidden="true">
          {[0, 1, 2, 3].map((tile) => (
            <Skeleton key={tile} className="h-[86px] rounded-lg" />
          ))}
        </div>
      ) : failed ? (
        <SectionError
          message="دریافت آمار ناموفق بود."
          onRetry={() => {
            stats.reload()
            saved.reload()
            facts.reload()
          }}
        />
      ) : (
        <div className="grid grid-cols-2 gap-2">
          {tiles.map((tile) => (
            <StatTile key={tile.key} icon={tile.icon} label={tile.label} value={tile.value} />
          ))}
        </div>
      )}
      {stats.data?.last_session && (
        <p className="mt-3 text-meta text-muted">
          آخرین فعالیت: {relativeTime(stats.data.last_session)}
        </p>
      )}
    </Card>
  )
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function DashboardPage() {
  const { currentUser } = useAuth()

  const stats = useResource(loadChatStats)
  const sessions = useResource(loadSessions)
  const suggested = useResource(loadSuggested)
  const saved = useResource(loadSavedAnswers)
  const facts = useResource(loadStudentFacts)
  const deadlines = useResource(loadDeadlines)

  const name = (currentUser?.name || '').trim()
  const firstName = name.split(/\s+/)[0] || 'دانشجو'
  const sessionList = Array.isArray(sessions.data) ? sessions.data : []
  const latestSession = sessionList[0] || null
  const factList = Array.isArray(facts.data) ? facts.data : []
  const term = factList.find((fact) => fact.key === 'term')?.value
  const termLabel = term
    ? /^[0-9۰-۹]/.test(term)
      ? `ترم ${term}`
      : term
    : ''
  const faculty = currentUser?.faculty
  const studyStatus = factList.find((fact) => fact.key === 'status')?.value

  return (
    <ContentContainer className="space-y-6">
      <PageHeader
        title={`${greetingForHour(new Date().getHours())}، ${firstName}`}
        breadcrumb="داشبورد دانشجو"
        description="خلاصهٔ فعالیت شما و اقدام بعدی در یک نگاه."
        actions={[
          { label: 'گفتگوی جدید', to: '/chat', icon: PlusIcon, variant: 'primary' },
          { label: 'پروفایل و حافظه', to: '/profile', icon: UserCircleIcon },
        ]}
      />

      {/* Greeting strip: today's Jalali date + what the assistant knows about
          the student. Missing fields are honest about being missing. */}
      <section
        aria-label="تاریخ امروز و وضعیت تحصیلی"
        className="flex flex-col gap-2 rounded-xl border border-borderSubtle bg-surface px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <span className="inline-flex items-center gap-1.5 text-sm text-subtle">
            <CalendarDaysIcon className="h-[18px] w-[18px] text-primary" aria-hidden="true" />
            {formatJalali(todayIso(), { withWeekday: true })}
          </span>
          {term ? (
            <Badge variant="info">{termLabel}</Badge>
          ) : (
            <Badge variant="neutral">ترم ثبت نشده</Badge>
          )}
          {studyStatus && <Badge variant="success">{studyStatus}</Badge>}
          {faculty && <Badge variant="neutral">{faculty}</Badge>}
        </div>
        <TextLink to="/profile">وضعیت من</TextLink>
      </section>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-6">
          <ContinueCard
            session={latestSession}
            totalSessions={stats.data?.total_sessions ?? sessionList.length}
            loading={sessions.loading}
            error={sessions.error}
            onRetry={sessions.reload}
          />

          <SuggestedCard resource={suggested} />

          <div className="space-y-6">
            <SavedAnswersCard resource={saved} />
            <RecentSessionsCard resource={sessions} />
          </div>
        </div>

        <aside
          aria-label="مهلت‌ها و آمار"
          className="min-w-0 space-y-6 xl:sticky xl:top-20 xl:self-start"
        >
          <DeadlinesCard resource={deadlines} />
          <StatsCard stats={stats} saved={saved} facts={facts} />
          <TermCard resource={facts} />
        </aside>
      </div>
    </ContentContainer>
  )
}
