import { PencilSquareIcon, TrashIcon } from '@heroicons/react/24/outline'
import Button from '../../ui/Button'
import Modal from '../../ui/Modal'
import useMediaQuery from '../../../hooks/useMediaQuery'
import { formatJalali } from '../../../utils/jalali'
import {
  AUDIENCES,
  audienceLabel,
  dayCount,
  formatEventRange,
  typeIcon,
  typeLabel,
  typeStyle,
} from './calendarUtils'

function DetailRow({ label, children }) {
  return (
    <div className="grid grid-cols-[88px_1fr] items-start gap-2 border-b border-borderSubtle py-2.5 last:border-0">
      <dt className="text-meta text-muted">{label}</dt>
      <dd className="min-w-0 text-sm text-ink">{children}</dd>
    </div>
  )
}

export default function EventDetailsDrawer({ open, event, onClose, onEdit, onDelete }) {
  const narrow = useMediaQuery('(max-width: 639px)')
  if (!event) return null

  const Icon = typeIcon(event.event_type)
  const style = typeStyle(event.event_type)
  const audience = AUDIENCES.find((item) => item.key === event.audience)

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={event.title}
      description="جزئیات رویداد تقویم آموزشی"
      placement={narrow ? 'bottom' : 'end'}
      size="md"
      footer={
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          <Button variant="ghost" icon={TrashIcon} onClick={onDelete} className="!text-danger">
            حذف رویداد
          </Button>
          <div className="flex items-center gap-2">
            <Button variant="secondary" onClick={onClose}>بستن</Button>
            <Button icon={PencilSquareIcon} onClick={onEdit}>ویرایش</Button>
          </div>
        </div>
      }
    >
      <div data-testid="calendar-event-drawer" className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-meta font-medium ${style.chip}`}>
            <Icon className="h-3.5 w-3.5" aria-hidden="true" />
            {typeLabel(event.event_type)}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-borderSubtle bg-surfaceMuted px-2.5 py-1 text-meta text-ink">
            {audience && <span className={`h-2 w-2 rounded-full ${audience.dot}`} aria-hidden="true" />}
            {audienceLabel(event.audience)}
          </span>
          <span className="rounded-full bg-surfaceMuted px-2.5 py-1 text-meta text-muted">
            {dayCount(event).toLocaleString('fa-IR')} روز
          </span>
        </div>

        <dl className="rounded-lg border border-borderSubtle bg-surfaceSubtle px-3">
          <DetailRow label="بازهٔ رویداد">
            <span data-testid="calendar-event-range">{formatEventRange(event)}</span>
          </DetailRow>
          <DetailRow label="شروع">
            <span className="block">{formatJalali(event.start_date, { withWeekday: true })}</span>
            <span className="block text-meta text-muted" dir="ltr">{event.start_date}</span>
          </DetailRow>
          {event.end_date && event.end_date !== event.start_date && (
            <DetailRow label="پایان">
              <span className="block">{formatJalali(event.end_date, { withWeekday: true })}</span>
              <span className="block text-meta text-muted" dir="ltr">{event.end_date}</span>
            </DetailRow>
          )}
          <DetailRow label="ثبت‌کننده">
            <span dir="ltr">{event.created_by}</span>
          </DetailRow>
          {event.updated_at && (
            <DetailRow label="آخرین ویرایش">
              {new Date(event.updated_at).toLocaleString('fa-IR', {
                dateStyle: 'medium',
                timeStyle: 'short',
              })}
            </DetailRow>
          )}
        </dl>

        <div>
          <h3 className="mb-1.5 text-xs font-semibold text-subtle dark:text-night-muted">توضیحات</h3>
          {event.description ? (
            <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">{event.description}</p>
          ) : (
            <p className="text-sm text-muted">توضیحی برای این رویداد ثبت نشده است.</p>
          )}
        </div>
      </div>
    </Modal>
  )
}
