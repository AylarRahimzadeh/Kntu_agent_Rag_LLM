// Shared helpers for the student/admin profile pages (roadmap 2.7).
// Pure display logic only — no new API and no copied backend data.
import { formatJalali, toPersianDigits } from './jalali'

export const FACT_SOURCE_META = {
  admin: { label: 'ثبت‌شده توسط مدیر', variant: 'success' },
  declared: { label: 'خودتان اعلام کرده‌اید', variant: 'info' },
  inferred: { label: 'از گفتگو استنباط شده', variant: 'warning' },
}

export function factSourceMeta(source) {
  return FACT_SOURCE_META[source] || { label: 'منبع نامشخص', variant: 'neutral' }
}

// `student.*` is the documented namespace; the legacy keys from the first
// memory implementation (term, entry_year, …) are academic too, so they join
// the same group instead of falling into «سایر».
const LEGACY_STUDENT_KEYS = new Set([
  'term',
  'entry_year',
  'major',
  'units_passed',
  'status',
])

export const FACT_GROUPS = [
  { id: 'student', label: 'اطلاعات تحصیلی', description: 'ترم، رشته، سال ورود و وضعیت تحصیلی' },
  { id: 'course', label: 'درس‌ها', description: 'درس‌های جاری و سوابق درسی' },
  { id: 'preference', label: 'ترجیحات', description: 'سلیقه‌ها و تنظیمات شخصی شما' },
  { id: 'other', label: 'سایر موارد', description: 'موارد ثبت‌شده خارج از دسته‌های اصلی' },
]

export function factGroupId(key) {
  const value = String(key || '')
  if (value.startsWith('student.') || LEGACY_STUDENT_KEYS.has(value)) return 'student'
  if (value.startsWith('course.')) return 'course'
  if (value.startsWith('preference.')) return 'preference'
  return 'other'
}

export function factGroupLabel(key) {
  const group = FACT_GROUPS.find((item) => item.id === factGroupId(key))
  return group?.label || FACT_GROUPS[FACT_GROUPS.length - 1].label
}

const KEY_LABELS = {
  term: 'ترم تحصیلی',
  entry_year: 'سال ورود',
  major: 'رشته تحصیلی',
  units_passed: 'واحدهای پاس‌شده',
  status: 'وضعیت تحصیلی',
  'student.term': 'ترم تحصیلی',
  'student.entry_year': 'سال ورود',
  'student.major': 'رشته تحصیلی',
  'student.units_passed': 'واحدهای پاس‌شده',
  'student.status': 'وضعیت تحصیلی',
}

export function factKeyLabel(key) {
  return KEY_LABELS[key] || String(key || '').replace(/^.*\./, '') || '—'
}

export function formatFaDate(value) {
  if (!value) return ''
  const text = String(value)
  const datePart = text.slice(0, 10)
  if (!/^\d{4}-\d{2}-\d{2}$/.test(datePart)) return text
  const year = Number(datePart.slice(0, 4))
  // Legacy Jalali date-only values are stored as 14xx-.. and must not be
  // reinterpreted as Gregorian.
  if (year < 1700) return toPersianDigits(datePart.replaceAll('-', '/'))
  try {
    return formatJalali(datePart)
  } catch {
    return toPersianDigits(datePart)
  }
}

export function formatFaDateTime(value) {
  if (!value) return ''
  const date = formatFaDate(value)
  const time = /T(\d{2}):(\d{2})/.exec(String(value))
  if (!time) return date
  return `${date}، ساعت ${toPersianDigits(time[1])}:${toPersianDigits(time[2])}`
}

export function factWhy(fact) {
  const when = formatFaDate(fact?.updated_at)
  const suffix = when ? ` (آخرین به‌روزرسانی: ${when})` : ''
  if (fact?.source === 'admin') {
    return `این مورد را مدیر آموزش ثبت کرده است و برای یکپارچگی پروندهٔ تحصیلی قابل حذف توسط شما نیست${suffix}.`
  }
  if (fact?.source === 'declared') {
    return `این مورد را خودتان اعلام کرده‌اید و دستیار از آن برای شخصی‌سازی پاسخ‌ها استفاده می‌کند${suffix}.`
  }
  if (fact?.source === 'inferred') {
    return `دستیار این مورد را از گفتگوهای شما استنباط کرده است؛ اگر درست نیست آن را حذف کنید${suffix}.`
  }
  return `منبع این مورد مشخص نیست؛ در صورت نیاز آن را حذف کنید${suffix}.`
}

export function sourceTitle(source) {
  return (
    source?.regulation_title ||
    source?.doc_name ||
    source?.document_title ||
    source?.title ||
    ''
  )
}

export function sourceCaption(source) {
  const title = sourceTitle(source)
  if (!title) return ''
  const year = source?.regulation_year
  const version = source?.doc_version || source?.version
  const parts = [title]
  if (year) parts.push(`مصوب ${toPersianDigits(year)}`)
  if (version) parts.push(`نسخهٔ ${toPersianDigits(version)}`)
  return parts.join(' — ')
}

/** 0..4 — length, mixed case, digit, symbol. No library, no network. */
export function passwordScore(password = '') {
  if (!password) return 0
  let score = 0
  if (password.length >= 8) score += 1
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score += 1
  if (/\d/.test(password)) score += 1
  if (/[^A-Za-z0-9]/.test(password)) score += 1
  return Math.min(4, score)
}

export const PASSWORD_LEVELS = [
  { label: 'بسیار ضعیف', tone: 'bg-red-500', text: 'text-red-600 dark:text-red-400' },
  { label: 'ضعیف', tone: 'bg-orange-500', text: 'text-orange-600 dark:text-orange-400' },
  { label: 'متوسط', tone: 'bg-amber-500', text: 'text-amber-600 dark:text-amber-400' },
  { label: 'قوی', tone: 'bg-emerald-500', text: 'text-emerald-600 dark:text-emerald-400' },
  { label: 'بسیار قوی', tone: 'bg-emerald-600', text: 'text-emerald-700 dark:text-emerald-300' },
]

export function passwordLevel(score) {
  return PASSWORD_LEVELS[Math.max(0, Math.min(4, score))] || PASSWORD_LEVELS[0]
}

export const AVATAR_TONES = [
  'bg-kntu-navy text-white',
  'bg-emerald-700 text-white',
  'bg-amber-700 text-white',
  'bg-rose-700 text-white',
  'bg-cyan-800 text-white',
]

export function avatarTone(seed) {
  const text = String(seed || '?')
  let sum = 0
  for (let i = 0; i < text.length; i += 1) sum += text.charCodeAt(i)
  return AVATAR_TONES[sum % AVATAR_TONES.length]
}

export function initialOf(name) {
  const trimmed = String(name || '').trim()
  return trimmed ? trimmed[0] : '؟'
}
