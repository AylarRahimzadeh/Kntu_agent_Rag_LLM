import { useCallback, useEffect, useState } from 'react'
import {
  ArrowPathIcon,
  ChatBubbleLeftRightIcon,
  ClockIcon,
  ExclamationTriangleIcon,
  KeyIcon,
  PencilSquareIcon,
  ShieldCheckIcon,
  TrashIcon,
  UserCircleIcon,
} from '@heroicons/react/24/outline'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import EmptyState from '../ui/EmptyState'
import Modal from '../ui/Modal'
import { SkeletonText } from '../ui/Skeleton'
import * as adminService from '../../services/adminService'

function faNumber(value) {
  return String(value ?? '').replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[Number(digit)])
}

export function formatDateTime(iso) {
  if (!iso) return '—'
  // `joined` is stored as a Jalali date (e.g. 1403-08-20); parsing it as a
  // Gregorian Date would shift the year. Date-only Jalali values are shown
  // verbatim, while login/activity timestamps remain real ISO instants.
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
    const year = Number(iso.slice(0, 4))
    if (year < 1700) return faNumber(iso.replaceAll('-', '/'))
  }
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('fa-IR', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function roleLabel(user) {
  if (user?.role !== 'admin') return 'دانشجو'
  return user.admin_level === 'super' ? 'مدیر کل سامانه' : 'مسئول آموزش دانشکده'
}

function FactRow({ label, children }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-borderSubtle py-2.5 last:border-0">
      <dt className="shrink-0 text-meta text-muted">{label}</dt>
      <dd className="min-w-0 break-words text-end text-sm text-ink">{children || '—'}</dd>
    </div>
  )
}

function ActivityItem({ event }) {
  const isQuestion = event.type === 'question'
  const Icon = isQuestion ? ChatBubbleLeftRightIcon : ClockIcon
  return (
    <li className="flex items-start gap-3 py-2.5" data-testid={`user-activity-${event.id}`}>
      <span className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-surfaceMuted text-muted">
        <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="break-words text-sm text-ink">{event.title || 'رویداد بدون عنوان'}</p>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-meta text-muted">
          <span>{event.detail || (isQuestion ? 'پرسش دانشجو' : 'فعالیت')}</span>
          <span aria-hidden="true">•</span>
          <time dateTime={event.ts || undefined}>{formatDateTime(event.ts)}</time>
        </p>
      </div>
    </li>
  )
}

/**
 * User details drawer (roadmap 2.3). Profile facts come from the row already
 * loaded by the list; the activity block is an independent request so its
 * loading/error state never hides the rest of the drawer.
 */
export default function UserDetailsDrawer({
  user,
  open,
  onClose,
  onEdit,
  onResetPassword,
  onDelete,
  onToggleActive,
  canEdit = true,
  canDelete = true,
}) {
  const [activity, setActivity] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)
  const [toggling, setToggling] = useState(false)

  const load = useCallback(() => {
    if (!user?.username) return
    setLoading(true)
    setError(false)
    adminService
      .getUserActivity(user.username)
      .then((data) => setActivity(data))
      .catch(() => setError(true))
      .finally(() => setLoading(false))
  }, [user?.username])

  useEffect(() => {
    if (!open || !user?.username) return
    setActivity(null)
    load()
  }, [open, user?.username, load])

  const events = activity?.events || []
  const questionCount = activity?.question_count ?? user?.question_count ?? 0

  const handleToggle = async () => {
    if (!user) return
    setToggling(true)
    try {
      await onToggleActive?.(user)
    } finally {
      setToggling(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      placement="end"
      size="lg"
      maxWidth="max-w-xl"
      title="جزئیات کاربر"
      description="هویت، سطح دسترسی و تاریخچهٔ فعالیت"
      bodyClassName="space-y-6"
    >
      <div data-testid="users-details-drawer" className="space-y-6">
        {user && (
          <div className="flex items-start gap-3">
            <span className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-kntu-navy text-lg font-bold text-white dark:bg-kntu-navyLight dark:text-night-950">
              {(user.name || user.username || '?').trim().charAt(0)}
            </span>
            <div className="min-w-0 flex-1">
              <p className="break-words font-semibold text-ink">{user.name || user.username}</p>
              <p className="mt-0.5 truncate text-meta text-muted" dir="ltr">
                {user.email || `@${user.username}`}
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <Badge value={user.role} />
                {user.role === 'admin' && (
                  <Badge
                    variant={user.admin_level === 'super' ? 'warning' : 'info'}
                    label={roleLabel(user)}
                  />
                )}
                <Badge
                  variant={user.active ? 'success' : 'neutral'}
                  label={user.active ? 'فعال' : 'غیرفعال'}
                  dot
                />
              </div>
            </div>
          </div>
        )}

        <section aria-label="اطلاعات حساب">
          <dl>
            <FactRow label="نام کاربری">
              <span dir="ltr">{user?.username}</span>
            </FactRow>
            <FactRow label="نقش و سطح">{roleLabel(user)}</FactRow>
            <FactRow label="دانشکده">{user?.faculty || 'ثبت نشده'}</FactRow>
            <FactRow label="شماره دانشجویی / پرسنلی">
              <span dir="ltr">{user?.id_code || '—'}</span>
            </FactRow>
            <FactRow label="عضویت از">{formatDateTime(activity?.joined || user?.joined)}</FactRow>
            <FactRow label="آخرین ورود">
              {formatDateTime(activity?.last_login_at || user?.last_login_at)}
            </FactRow>
            <FactRow label="تعداد پرسش">
              <span className="tabular-nums">{faNumber(questionCount)}</span>
            </FactRow>
          </dl>
        </section>

        <section aria-label="تاریخچهٔ فعالیت">
          <div className="mb-2 flex items-center justify-between gap-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <ClockIcon className="h-[18px] w-[18px] text-primary" aria-hidden="true" />
              تاریخچهٔ فعالیت
            </h3>
            <span className="text-meta text-muted">۲۰ رویداد آخر</span>
          </div>

          <div data-testid="users-activity">
            {loading && !activity ? (
              <SkeletonText lines={4} />
            ) : error ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/30 bg-warning/5 px-3 py-2.5">
                <p className="flex items-center gap-2 text-sm text-ink">
                  <ExclamationTriangleIcon className="h-[18px] w-[18px] text-warning" aria-hidden="true" />
                  تاریخچهٔ فعالیت دریافت نشد.
                </p>
                <Button variant="ghost" size="sm" onClick={load}>
                  <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                  تلاش دوباره
                </Button>
              </div>
            ) : events.length === 0 ? (
              <EmptyState
                compact
                icon={ChatBubbleLeftRightIcon}
                title="هنوز فعالیتی ثبت نشده"
                description="با نخستین پرسش کاربر، تاریخچهٔ فعالیت همین‌جا نمایش داده می‌شود."
              />
            ) : (
              <ul className="divide-y divide-borderSubtle rounded-xl border border-borderSubtle px-3">
                {events.map((event) => (
                  <ActivityItem key={event.id} event={event} />
                ))}
              </ul>
            )}
          </div>
        </section>

        <div className="flex flex-wrap gap-2 border-t border-borderSubtle pt-4">
          <Button variant="ghost" onClick={() => onEdit?.(user)} disabled={!canEdit}>
            <PencilSquareIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            ویرایش
          </Button>
          <Button variant="ghost" onClick={() => onResetPassword?.(user)} disabled={!canEdit}>
            <KeyIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            بازنشانی گذرواژه
          </Button>
          <Button variant="ghost" onClick={handleToggle} loading={toggling} disabled={!canEdit}>
            <ShieldCheckIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            {user?.active ? 'غیرفعال کردن' : 'فعال کردن'}
          </Button>
          <Button
            variant="danger"
            onClick={() => onDelete?.(user)}
            disabled={!canDelete}
            className="sm:ms-auto"
          >
            <TrashIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            حذف
          </Button>
        </div>

        <p className="flex items-start gap-2 text-meta text-muted">
          <UserCircleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          اطلاعات این پنجره از رکورد واقعی کاربر و پیام‌های ثبت‌شده در سامانه خوانده می‌شود.
        </p>
      </div>
    </Modal>
  )
}
