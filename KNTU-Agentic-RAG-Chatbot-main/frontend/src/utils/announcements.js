// Shared announcement helpers for phase 2.5 (scheduling, audience, status).
// Dates arrive from the API as ISO strings. SQLite may drop the timezone
// suffix for legacy rows, so zone-less values are treated as UTC.

export const AUDIENCE_OPTIONS = [
  { value: 'all', label: 'همه کاربران' },
  { value: 'students', label: 'دانشجویان' },
  { value: 'admins', label: 'مدیران و مسئولان' },
]

export const PRIORITY_OPTIONS = [
  { value: 'high', label: 'بالا (فوری)' },
  { value: 'medium', label: 'متوسط (معمولی)' },
  { value: 'low', label: 'پایین (کم‌اهمیت)' },
]

export const PRIORITY_META = {
  high: { label: 'بالا', variant: 'danger' },
  medium: { label: 'متوسط', variant: 'info' },
  low: { label: 'پایین', variant: 'neutral' },
}

export const AUDIENCE_LABELS = {
  all: 'همه کاربران',
  students: 'دانشجویان',
  admins: 'مدیران',
}

export const STATUS_META = {
  active: { label: 'فعال', variant: 'success' },
  scheduled: { label: 'زمان‌بندی‌شده', variant: 'warning' },
  expired: { label: 'منقضی', variant: 'neutral' },
  archived: { label: 'آرشیو', variant: 'neutral' },
  inactive: { label: 'غیرفعال', variant: 'neutral' },
}

export function parseDateTime(value) {
  if (!value) return null
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(String(value))
  const date = new Date(hasZone ? value : `${value}Z`)
  return Number.isNaN(date.getTime()) ? null : date
}

export function toLocalDateTimeInput(value) {
  const date = parseDateTime(value)
  if (!date) return ''
  const pad = (part) => String(part).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`
}

export function fromLocalDateTimeInput(value) {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}

/** active | scheduled | expired | archived | inactive */
export function getAnnouncementStatus(item, now = Date.now()) {
  if (!item) return 'inactive'
  if (item.is_archived) return 'archived'
  if (!item.is_active) return 'inactive'
  const startsAt = parseDateTime(item.starts_at)
  const endsAt = parseDateTime(item.ends_at)
  if (startsAt && startsAt.getTime() > now) return 'scheduled'
  if (endsAt && endsAt.getTime() < now) return 'expired'
  return 'active'
}

export function formatAnnouncementDate(value) {
  const date = parseDateTime(value)
  if (!date) return ''
  try {
    return new Intl.DateTimeFormat('fa-IR', {
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(date)
  } catch {
    return date.toISOString()
  }
}
