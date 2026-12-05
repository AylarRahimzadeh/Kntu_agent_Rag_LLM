import {
  ArrowPathIcon,
  ChatBubbleLeftRightIcon,
  ClockIcon,
  ExclamationTriangleIcon,
} from '@heroicons/react/24/outline'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import Card from '../ui/Card'
import EmptyState from '../ui/EmptyState'
import Skeleton from '../ui/Skeleton'
import SectionHeading from './SectionHeading'
import useResource from '../../hooks/useResource'
import * as adminService from '../../services/adminService'
import { formatFaDateTime } from '../../utils/profile'

const LIMIT = 10

export default function AdminActivitySection({ username }) {
  const activity = useResource(() => adminService.getUserActivity(username, LIMIT), [username])
  const events = (activity.data?.events || []).slice(0, LIMIT)

  return (
    <Card className="p-4 sm:p-5" data-testid="activity-log">
      <SectionHeading
        icon={ClockIcon}
        title="فعالیت اخیر"
        description={`آخرین ${LIMIT} فعالیت ثبت‌شدهٔ حساب شما از روی گفتگوها و ورودها.`}
        action={
          activity.data?.question_count != null ? (
            <Badge variant="neutral" label={`${activity.data.question_count} پرسش`} />
          ) : null
        }
      />

      {activity.loading ? (
        <div className="space-y-2" data-testid="activity-loading">
          {[0, 1, 2, 3].map((index) => (
            <Skeleton key={index} className="h-14 w-full rounded-lg" />
          ))}
        </div>
      ) : activity.error ? (
        <div
          data-testid="activity-error"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"
        >
          <div className="flex items-start gap-2">
            <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 flex-shrink-0" aria-hidden="true" />
            <div className="min-w-0">
              <p className="font-medium">دریافت فعالیت‌های اخیر ناموفق بود.</p>
              <p className="mt-1 text-xs">این خطا روی هویت، دسترسی‌ها و امنیت اثری ندارد.</p>
              <Button
                variant="outline"
                size="md"
                icon={ArrowPathIcon}
                className="mt-3"
                onClick={activity.reload}
                data-testid="activity-retry"
              >
                تلاش دوباره
              </Button>
            </div>
          </div>
        </div>
      ) : events.length === 0 ? (
        <EmptyState
          compact
          icon={ClockIcon}
          title="فعالیتی ثبت نشده است"
          description="با اولین پرسش در گفتگو یا ورود بعدی، فعالیت این حساب اینجا نمایش داده می‌شود."
        />
      ) : (
        <ol className="divide-y divide-kntu-gray-100 dark:divide-night-border" data-testid="activity-list">
          {events.map((event) => {
            const isQuestion = event.type === 'question'
            return (
              <li
                key={event.id}
                data-testid={`activity-item-${event.id}`}
                className="flex items-start gap-3 py-3 first:pt-0 last:pb-0"
              >
                <span className="mt-0.5 grid h-9 w-9 flex-shrink-0 place-items-center rounded-lg bg-kntu-gray-100 text-kntu-gray-600 dark:bg-night-800 dark:text-night-muted">
                  {isQuestion ? (
                    <ChatBubbleLeftRightIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                  ) : (
                    <ClockIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="break-words text-sm text-kntu-gray-900 dark:text-night-text">
                    {event.title || 'فعالیت بدون عنوان'}
                  </p>
                  <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-meta text-kntu-gray-600 dark:text-night-muted">
                    <span>{event.detail || (isQuestion ? 'پرسش دانشجو' : 'فعالیت حساب')}</span>
                    <span aria-hidden="true">•</span>
                    <time dateTime={event.ts || undefined}>{formatFaDateTime(event.ts) || '—'}</time>
                  </p>
                </div>
              </li>
            )
          })}
        </ol>
      )}
    </Card>
  )
}
