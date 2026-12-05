import { CalendarDaysIcon } from '@heroicons/react/24/outline'
import { JALALI_MONTHS, formatJalali, toPersianDigits } from '../../../utils/jalali'
import {
  AUDIENCES,
  EVENT_TYPES,
  buildWeekSegments,
  eventsOnDay,
  typeIcon,
  typeLabel,
  typeStyle,
} from './calendarUtils'

const eventTypeKeys = EVENT_TYPES.map((item) => item.key)

function audienceDot(event) {
  return AUDIENCES.find((item) => item.key === event.audience)?.dot || AUDIENCES[3].dot
}

function DayCell({ day, events, notesByDate, holiday, selectedIso, onSelectDay, onOpenEvent, tall }) {
  const isSelected = day.iso === selectedIso
  const hasNote = Boolean(notesByDate?.[day.iso]?.content)
  const isFriday = new Date(`${day.iso}T00:00:00`).getDay() === 5
  const count = events.length

  return (
    <button
      type="button"
      data-testid={`calendar-day-${day.iso}`}
      onClick={() => onSelectDay(day.iso)}
      aria-pressed={isSelected}
      aria-label={`${formatJalali(day.iso, { withWeekday: true })}${count ? `، ${toPersianDigits(count)} رویداد` : ''}`}
      className={`group relative flex min-w-0 flex-col rounded-lg border p-1.5 text-start transition-colors ui-press ${
        tall ? 'min-h-[220px]' : 'min-h-[104px]'
      } ${
        isSelected
          ? 'border-primary bg-primary/5 dark:border-kntu-navyLight dark:bg-kntu-navyLight/10'
          : 'border-borderSubtle bg-surface ui-hover-surface'
      } ${day.inMonth ? '' : 'opacity-45'}`}
    >
      <span className="flex min-w-0 items-center justify-between gap-1">
        <span
          className={`inline-flex h-7 min-w-7 items-center justify-center rounded-full px-1 text-xs font-bold ${
            day.isToday
              ? 'bg-primarySolid text-white'
              : holiday
                ? 'text-rose-700 dark:text-rose-300'
                : 'text-ink'
          }`}
        >
          {toPersianDigits(day.jd)}
        </span>
        <span className="flex shrink-0 items-center gap-1">
          {holiday && (
            <span
              className="h-2 w-2 rounded-full bg-rose-500"
              title="تعطیل"
            >
              <span className="sr-only">تعطیل</span>
            </span>
          )}
          {hasNote && (
            <span
              className="h-1.5 w-1.5 rounded-full bg-amber-500"
              title="یادداشت شخصی دارد"
              aria-hidden="true"
            />
          )}
        </span>
      </span>

      {day.jd === 1 && (
        <span className="mt-0.5 truncate text-meta font-medium text-muted">
          {JALALI_MONTHS[day.jm - 1]}
        </span>
      )}
      {isFriday && !holiday && <span className="sr-only">جمعه</span>}
      {count > 0 && (
        <span className="mt-auto pt-1 text-meta text-muted">
          {toPersianDigits(count)} رویداد
        </span>
      )}
      <span className="sr-only">
        برای دیدن رویدادهای این روز، این سلول را انتخاب کنید.
      </span>
      {count === 0 && <span aria-hidden="true" className="mt-auto" />}
    </button>
  )
}

function WeekRow({ days, events, notesByDate, holidays, selectedIso, onSelectDay, onOpenEvent, tall = false }) {
  const weekIsos = days.map((day) => day.iso)
  const { segments, laneCount } = buildWeekSegments(events, weekIsos)
  const rows = Math.max(0, laneCount)

  return (
    <div className="relative min-w-0">
      <div
        className="grid min-w-0 gap-1"
        style={{ gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }}
      >
        {days.map((day) => (
          <DayCell
            key={day.iso}
            day={day}
            events={eventsOnDay(events, day.iso)}
            notesByDate={notesByDate}
            holiday={holidays?.has?.(day.iso)}
            selectedIso={selectedIso}
            onSelectDay={onSelectDay}
            onOpenEvent={onOpenEvent}
            tall={tall}
          />
        ))}
      </div>

      <div
        className="pointer-events-none absolute inset-x-0 top-[36px] grid min-w-0 gap-1"
        style={{
          gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))`,
          gridTemplateRows: `repeat(${rows}, 22px)`,
        }}
      >
      {segments.map((segment) => {
        const { event } = segment
        const Icon = typeIcon(event.event_type)
        const style = typeStyle(event.event_type)
        return (
          <button
            key={`${event.id}-${segment.colStart}`}
            type="button"
            data-testid={`calendar-event-bar-${event.id}`}
            onClick={() => onOpenEvent(event)}
            title={`${event.title} — ${formatJalali(event.start_date)}${event.end_date ? ` تا ${formatJalali(event.end_date)}` : ''}`}
            aria-label={`${event.title}، ${formatJalali(event.start_date)}${event.end_date ? ` تا ${formatJalali(event.end_date)}` : ''}`}
            style={{
              gridColumn: `${segment.colStart + 1} / ${segment.colEnd + 2}`,
              gridRow: segment.lane + 2,
            }}
            className={`pointer-events-auto z-10 mx-0.5 my-px flex h-[20px] min-w-0 items-center gap-1 overflow-hidden rounded border px-1 text-start text-meta font-medium ui-press ${style.chip}`}
          >
            <Icon className="h-3 w-3 shrink-0" aria-hidden="true" />
            <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${audienceDot(event)}`} aria-hidden="true" />
            <span className="truncate">{event.title}</span>
            {segment.continuesBefore && <span aria-hidden="true">…</span>}
            {segment.continuesAfter && <span aria-hidden="true">…</span>}
          </button>
        )
      })}
      </div>
    </div>
  )
}

export function MonthGrid({ weeks, events, notesByDate, holidays, selectedIso, onSelectDay, onOpenEvent }) {
  return (
    <div data-testid="calendar-month-view" className="min-w-0 space-y-1">
      {weeks.map((week) => (
        <WeekRow
          key={week[0].iso}
          days={week}
          events={events}
          notesByDate={notesByDate}
          holidays={holidays}
          selectedIso={selectedIso}
          onSelectDay={onSelectDay}
          onOpenEvent={onOpenEvent}
        />
      ))}
    </div>
  )
}

export function WeekBoard({ days, events, notesByDate, holidays, selectedIso, onSelectDay, onOpenEvent }) {
  return (
    <div data-testid="calendar-week-view" className="min-w-0">
      <WeekRow
        days={days}
        events={events}
        notesByDate={notesByDate}
        holidays={holidays}
        selectedIso={selectedIso}
        onSelectDay={onSelectDay}
        onOpenEvent={onOpenEvent}
        tall
      />
    </div>
  )
}

export function DayBoard({ days, events, notesByDate, selectedIso, onSelectDay, onOpenEvent, emptyState }) {
  const day = days[0]
  const dayEvents = eventsOnDay(events, day.iso)
  const isHoliday = dayEvents.some((event) => event.event_type === 'holiday')
  const hasNote = Boolean(notesByDate?.[day.iso]?.content)
  return (
    <div data-testid="calendar-day-view" className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
        <div>
          <p className="text-sm font-bold text-ink">{formatJalali(day.iso, { withWeekday: true })}</p>
          <p className="mt-0.5 text-meta text-muted" dir="ltr">{day.iso}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {isHoliday && (
            <span className="rounded-full bg-rose-100 px-2 py-0.5 text-meta font-medium text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">
              تعطیل
            </span>
          )}
          <span className="rounded-full bg-surface px-2 py-0.5 text-meta text-muted">
            {toPersianDigits(dayEvents.length)} رویداد
          </span>
          {hasNote && (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-meta font-medium text-amber-800 dark:bg-amber-500/15 dark:text-amber-200">
              یادداشت دارد
            </span>
          )}
        </div>
      </div>

      {dayEvents.length === 0 ? (
        emptyState
      ) : (
        <ul className="space-y-2">
          {dayEvents.map((event) => {
            const Icon = typeIcon(event.event_type)
            const style = typeStyle(event.event_type)
            return (
              <li key={event.id}>
                <button
                  type="button"
                  data-testid={`calendar-day-event-${event.id}`}
                  onClick={() => onOpenEvent(event)}
                  className={`flex min-h-11 w-full items-center gap-2 rounded-lg border p-2.5 text-start ui-press ${style.chip}`}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-semibold">{event.title}</span>
                    <span className="block text-meta opacity-85">
                      {formatJalali(event.start_date)}
                      {event.end_date && event.end_date !== event.start_date
                        ? ` تا ${formatJalali(event.end_date)}`
                        : ''}
                    </span>
                  </span>
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

export function CalendarLegend({ events = [] }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-borderSubtle pt-3">
      <span className="inline-flex items-center gap-1 text-meta font-medium text-subtle">
        <CalendarDaysIcon className="h-4 w-4" aria-hidden="true" />
        راهنما
      </span>
      {AUDIENCES.map((audience) => (
        <span key={audience.key} className="inline-flex items-center gap-1.5 text-meta text-muted">
          <span className={`h-2 w-2 rounded-full ${audience.dot}`} aria-hidden="true" />
          {audience.label}
        </span>
      ))}
      <span className="mx-1 hidden h-4 w-px bg-borderSubtle sm:block" aria-hidden="true" />
      {eventTypeKeys.map((key) => {
        const Icon = typeIcon(key)
        const style = typeStyle(key)
        return (
          <span key={key} className="inline-flex items-center gap-1.5 text-meta text-muted">
            <span className={`inline-flex h-4 w-4 items-center justify-center rounded border ${style.chip}`}>
              <Icon className="h-3 w-3" aria-hidden="true" />
            </span>
            {typeLabel(key)}
          </span>
        )
      })}
      {events.length > 0 && (
        <span className="ms-auto text-meta text-muted">
          {toPersianDigits(events.length)} رویداد در این بازه
        </span>
      )}
    </div>
  )
}
