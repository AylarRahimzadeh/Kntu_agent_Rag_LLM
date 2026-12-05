import {
  ArrowPathIcon,
  CalendarDaysIcon,
  CheckCircleIcon,
  ClockIcon,
  CloudArrowUpIcon,
  ExclamationCircleIcon,
  PlusIcon,
  SunIcon,
} from '@heroicons/react/24/outline'
import Button from '../../ui/Button'
import Card from '../../ui/Card'
import EmptyState from '../../ui/EmptyState'
import { SkeletonText } from '../../ui/Skeleton'
import { formatJalali } from '../../../utils/jalali'
import { formatEventRange, typeIcon, typeLabel, typeStyle } from './calendarUtils'

const NOTE_STATES = {
  idle: { icon: CloudArrowUpIcon, text: 'ذخیره خودکار', tone: 'text-muted' },
  pending: { icon: ClockIcon, text: 'در انتظار ذخیره…', tone: 'text-warning' },
  saving: { icon: ArrowPathIcon, text: 'در حال ذخیره…', tone: 'text-info' },
  saved: { icon: CheckCircleIcon, text: 'ذخیره شد', tone: 'text-success' },
  error: { icon: ExclamationCircleIcon, text: 'خطا در ذخیره', tone: 'text-danger' },
}

function NoteStatus({ state, savedAt }) {
  const meta = NOTE_STATES[state] || NOTE_STATES.idle
  const Icon = meta.icon
  return (
    <span
      role="status"
      aria-live="polite"
      data-testid="calendar-note-status"
      data-state={state}
      className={`inline-flex items-center gap-1 text-meta ${meta.tone}`}
    >
      <Icon className={`h-3.5 w-3.5 ${state === 'saving' ? 'animate-spin' : ''}`} aria-hidden="true" />
      {meta.text}
      {state === 'saved' && savedAt && (
        <span className="text-muted">
          {new Date(savedAt).toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' })}
        </span>
      )}
    </span>
  )
}

export default function DayPanel({
  selectedIso,
  events,
  holiday,
  note,
  noteState,
  noteSavedAt,
  noteError,
  onNoteChange,
  loading,
  error,
  onRetry,
  onAdd,
  onOpenEvent,
}) {
  return (
    <div data-testid="calendar-day-panel" className="self-start lg:sticky lg:top-20 no-print">
    <Card
      className="calendar-day-panel p-4 space-y-4"
    >
      <div>
        <div className="flex items-start justify-between gap-2">
          <h2 className="text-sm font-bold text-ink">{formatJalali(selectedIso, { withWeekday: true })}</h2>
          {holiday && (
            <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2 py-0.5 text-meta font-medium text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">
              <SunIcon className="h-3.5 w-3.5" aria-hidden="true" />
              تعطیل
            </span>
          )}
        </div>
        <p className="mt-0.5 text-meta text-muted" dir="ltr">{selectedIso}</p>
      </div>

      <section aria-labelledby="calendar-note-heading" className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id="calendar-note-heading" className="text-xs font-bold text-subtle dark:text-night-muted">
            یادداشت روزانه (خصوصی)
          </h3>
          <NoteStatus state={noteState} savedAt={noteSavedAt} />
        </div>
        <textarea
          data-testid="calendar-note-input"
          aria-label="یادداشت روزانه"
          className="min-h-[132px] w-full resize-y rounded-lg border border-border bg-surface px-3 py-2 text-sm leading-relaxed text-ink placeholder:text-muted focus:outline-none focus-visible:outline-none focus:border-primary focus:ring-2 focus:ring-kntu-navy/20 dark:focus:ring-kntu-navyLight/30"
          value={note}
          onChange={(event) => onNoteChange(event.target.value)}
          placeholder="یادداشت شخصی خودتان برای این روز… (خودکار ذخیره می‌شود)"
          aria-describedby="calendar-note-hint"
          disabled={loading}
        />
        <p id="calendar-note-hint" className="text-meta text-muted">
          فقط برای شما قابل مشاهده است؛ با توقف تایپ خودکار ذخیره می‌شود.
        </p>
        {noteError && (
          <p role="alert" className="text-meta text-danger">{noteError}</p>
        )}
      </section>

      <section aria-labelledby="calendar-day-events-heading" className="space-y-2 border-t border-borderSubtle pt-3">
        <div className="flex items-center justify-between gap-2">
          <h3 id="calendar-day-events-heading" className="text-xs font-bold text-subtle dark:text-night-muted">
            رویدادهای این روز
          </h3>
          <Button size="sm" variant="secondary" icon={PlusIcon} onClick={onAdd} className="min-h-11">
            افزودن
          </Button>
        </div>

        {loading ? (
          <SkeletonText lines={4} />
        ) : error ? (
          <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-800/50 dark:bg-red-950/20 dark:text-red-200">
            <p>{error}</p>
            <button
              type="button"
              onClick={onRetry}
              className="mt-2 min-h-11 rounded-lg px-2 font-bold underline ui-hover-row"
            >
              تلاش دوباره
            </button>
          </div>
        ) : events.length === 0 ? (
          <EmptyState
            compact
            icon={CalendarDaysIcon}
            title="رویدادی ثبت نشده"
            description="برای این روز رویدادی نیست. می‌توانید از دکمهٔ افزودن استفاده کنید."
          />
        ) : (
          <ul className="space-y-2">
            {events.map((event) => {
              const Icon = typeIcon(event.event_type)
              const style = typeStyle(event.event_type)
              return (
                <li key={event.id}>
                  <button
                    type="button"
                    data-testid={`calendar-panel-event-${event.id}`}
                    onClick={() => onOpenEvent(event)}
                    className={`flex min-h-11 w-full items-start gap-2 rounded-lg border p-2.5 text-start ui-press ${style.chip}`}
                  >
                    <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-bold">{event.title}</span>
                      <span className="block text-meta opacity-85">
                        {typeLabel(event.event_type)} · {formatEventRange(event)}
                      </span>
                      {event.description && (
                        <span className="mt-0.5 line-clamp-2 block text-meta opacity-85">{event.description}</span>
                      )}
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </section>
    </Card>
    </div>
  )
}
