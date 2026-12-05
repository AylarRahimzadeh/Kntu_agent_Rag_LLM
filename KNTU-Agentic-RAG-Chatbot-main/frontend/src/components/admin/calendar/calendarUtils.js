import {
  ArrowsRightLeftIcon,
  CalendarDaysIcon,
  ClipboardDocumentCheckIcon,
  SunIcon,
} from '@heroicons/react/24/outline'
import { JALALI_MONTHS, formatJalali, isoAddDays, toPersianDigits } from '../../../utils/jalali'

// Shared vocabulary for the management calendar (roadmap 2.2).
export const AUDIENCES = [
  { key: 'bachelor', label: 'کارشناسی', dot: 'bg-blue-500' },
  { key: 'master', label: 'ارشد', dot: 'bg-violet-500' },
  { key: 'phd', label: 'دکترا', dot: 'bg-emerald-500' },
  { key: 'all', label: 'همه مقاطع', dot: 'bg-kntu-gray-500' },
]

export const EVENT_TYPES = [
  { key: 'add_drop', label: 'حذف و اضافه', icon: ArrowsRightLeftIcon },
  { key: 'exam', label: 'امتحان', icon: ClipboardDocumentCheckIcon },
  { key: 'holiday', label: 'تعطیل', icon: SunIcon },
  { key: 'other', label: 'سایر', icon: CalendarDaysIcon },
]

// Type colours let a bar read at a glance; the audience stays visible as a
// small dot inside the bar and in the legend.
export const TYPE_STYLES = {
  add_drop: {
    chip: 'bg-blue-100 text-blue-800 border-blue-300 dark:bg-blue-950/40 dark:text-blue-200 dark:border-blue-800',
    dot: 'bg-blue-500',
  },
  exam: {
    chip: 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-950/40 dark:text-amber-200 dark:border-amber-800',
    dot: 'bg-amber-500',
  },
  holiday: {
    chip: 'bg-rose-100 text-rose-800 border-rose-300 dark:bg-rose-950/40 dark:text-rose-200 dark:border-rose-800',
    dot: 'bg-rose-500',
  },
  other: {
    chip: 'bg-kntu-gray-100 text-kntu-gray-800 border-kntu-gray-300 dark:bg-night-700 dark:text-night-text dark:border-night-border',
    dot: 'bg-kntu-gray-500',
  },
}

export const audienceLabel = (key) => AUDIENCES.find((item) => item.key === key)?.label || key
export const typeLabel = (key) => EVENT_TYPES.find((item) => item.key === key)?.label || key
export const typeIcon = (key) => EVENT_TYPES.find((item) => item.key === key)?.icon || CalendarDaysIcon
export const typeStyle = (key) => TYPE_STYLES[key] || TYPE_STYLES.other

export const eventEnd = (event) => event.end_date || event.start_date
export const rangeCovers = (event, iso) => event.start_date <= iso && eventEnd(event) >= iso

export function eventsOnDay(events, iso) {
  return events.filter((event) => rangeCovers(event, iso))
}

/** Every ISO day in an inclusive range (bounded to avoid runaway data). */
export function eachDayIso(start, end, limit = 400) {
  const days = []
  let cursor = start
  while (cursor <= end && days.length < limit) {
    days.push(cursor)
    cursor = isoAddDays(cursor, 1)
  }
  return days
}

export function dayCount(event) {
  const start = new Date(`${event.start_date}T00:00:00`).getTime()
  const end = new Date(`${eventEnd(event)}T00:00:00`).getTime()
  return Math.max(1, Math.round((end - start) / 86400000) + 1)
}

export function formatEventRange(event) {
  if (!event) return ''
  if (!event.end_date || event.end_date === event.start_date) {
    return formatJalali(event.start_date, { withWeekday: true })
  }
  return `${formatJalali(event.start_date)} تا ${formatJalali(event.end_date)}`
}

export function formatWeekHeading(days) {
  if (!days?.length) return ''
  const first = days[0]
  const last = days[days.length - 1]
  if (first.jy === last.jy && first.jm === last.jm) {
    return `${toPersianDigits(first.jd)} – ${toPersianDigits(last.jd)} ${JALALI_MONTHS[last.jm - 1]} ${toPersianDigits(last.jy)}`
  }
  return `${formatJalali(first.iso)} – ${formatJalali(last.iso)}`
}

/**
 * Clip every event to a Saturday-first week and pack the pieces into lanes so
 * a multi-day event becomes one continuous bar instead of a card per day.
 */
export function buildWeekSegments(events, weekIsos) {
  const weekStart = weekIsos[0]
  const weekEnd = weekIsos[weekIsos.length - 1]
  const ordered = events
    .filter((event) => event.start_date <= weekEnd && eventEnd(event) >= weekStart)
    .sort((a, b) => {
      const start = a.start_date.localeCompare(b.start_date)
      if (start !== 0) return start
      return dayCount(b) - dayCount(a)
    })

  const lanes = []
  const segments = []
  for (const event of ordered) {
    const startIso = event.start_date < weekStart ? weekStart : event.start_date
    const endIso = eventEnd(event) > weekEnd ? weekEnd : eventEnd(event)
    const colStart = weekIsos.indexOf(startIso)
    const colEnd = weekIsos.indexOf(endIso)
    if (colStart < 0 || colEnd < 0) continue

    let lane = lanes.findIndex(
      (occupied) => !occupied.some(([a, b]) => !(colEnd < a || colStart > b))
    )
    if (lane === -1) {
      lane = lanes.length
      lanes.push([])
    }
    lanes[lane].push([colStart, colEnd])
    segments.push({
      event,
      colStart,
      colEnd,
      lane,
      continuesBefore: event.start_date < weekStart,
      continuesAfter: eventEnd(event) > weekEnd,
    })
  }

  return { segments, laneCount: lanes.length }
}
