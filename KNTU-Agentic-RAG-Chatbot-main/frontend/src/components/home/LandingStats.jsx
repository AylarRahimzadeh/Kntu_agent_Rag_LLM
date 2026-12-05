import {
  BookOpenIcon,
  ChatBubbleLeftRightIcon,
  DocumentTextIcon,
  QueueListIcon,
} from '@heroicons/react/24/outline'
import useResource from '../../hooks/useResource'
import { getLandingStats } from '../../services/landingService'
import Num from '../ui/Num'

/**
 * Public corpus counts (roadmap 1.4).
 *
 * Every number either comes from `/api/public/landing-stats` or describes a
 * fixed property of the pipeline (four stages). When the endpoint is down we
 * show a dash and say so — the page must never invent numbers to look fuller.
 */
const ITEMS = [
  {
    key: 'regulations',
    label: 'مجموعهٔ مصوب',
    hint: 'آیین‌نامه و شیوه‌نامهٔ جاری',
    icon: BookOpenIcon,
  },
  {
    key: 'documents',
    label: 'سند جاری',
    hint: 'ثبت‌شده در سامانه',
    icon: DocumentTextIcon,
  },
  {
    key: 'faqs',
    label: 'پرسش متداول',
    hint: 'پاسخ‌های آماده',
    icon: ChatBubbleLeftRightIcon,
  },
  {
    key: 'steps',
    label: 'مرحله تا پاسخ',
    hint: 'بازیابی، اعتبارسنجی، استناد',
    icon: QueueListIcon,
    fixedValue: 4,
  },
]

export default function LandingStats() {
  const stats = useResource(() => getLandingStats(), [])

  const data = stats.data
  const unavailable = stats.error
  const loading = stats.loading && !data

  return (
    <div aria-label="آمار سامانه">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {ITEMS.map((item) => {
          const Icon = item.icon
          const value = item.fixedValue ?? data?.[item.key]
          const showValue = item.fixedValue != null || (!unavailable && value != null)

          return (
            <div
              key={item.key}
              className="rounded-xl border border-borderSubtle bg-surface p-4 text-start shadow-card"
            >
              <div className="mb-2 flex items-center gap-2 text-muted">
                <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />
                <dt className="text-meta font-medium">{item.label}</dt>
              </div>
              <dd className="m-0">
                {loading ? (
                  <span
                    className="inline-block h-7 w-12 animate-pulse rounded-md bg-surfaceMuted"
                    aria-hidden="true"
                  />
                ) : showValue ? (
                  <span className="text-xl font-bold text-ink">
                    <Num value={value} />
                  </span>
                ) : (
                  <span className="text-xl font-bold text-muted" aria-label="در دسترس نیست">
                    —
                  </span>
                )}
                <span className="mt-0.5 block text-meta text-muted">{item.hint}</span>
              </dd>
            </div>
          )
        })}
      </dl>

      <p className="mt-3 text-meta text-muted">
        {unavailable
          ? 'آمار زندهٔ پایگاه دانش در دسترس نیست؛ در این صفحه عدد نمایشی نشان داده نمی‌شود.'
          : 'اعداد از پایگاه دادهٔ داخلی سامانه خوانده می‌شوند و به‌صورت دستی وارد نشده‌اند.'}
      </p>
    </div>
  )
}
