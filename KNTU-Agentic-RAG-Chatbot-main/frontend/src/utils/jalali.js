// Jalali (Shamsi) ⇄ Gregorian conversion, dependency-free.
// Algorithm: jalaali-js (MIT) — the reference implementation used across the
// Persian web ecosystem. Only the pieces we need are included.
//
// Storage convention: every date the API sees is a Gregorian ISO string
// ("YYYY-MM-DD"). Jalali is purely a display concern; this module converts.

const BREAKS = [
  -61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210, 1635, 2060, 2097,
  2192, 2262, 2324, 2394, 2456, 3178,
]

const div = (a, b) => ~~(a / b)
const mod = (a, b) => a - ~~(a / b) * b

export const JALALI_MONTHS = [
  'فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
  'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند',
]

// Saturday-first, matching the Iranian week.
export const WEEKDAYS = ['شنبه', 'یکشنبه', 'دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنجشنبه', 'جمعه']
export const WEEKDAYS_SHORT = ['ش', 'ی', 'د', 'س', 'چ', 'پ', 'ج']

const PERSIAN_DIGITS = ['۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹']

export function toPersianDigits(value) {
  return String(value ?? '').replace(/\d/g, (d) => PERSIAN_DIGITS[Number(d)])
}

function jalCal(jy) {
  const bl = BREAKS.length
  const gy = jy + 621
  let leapJ = -14
  let jp = BREAKS[0]
  let jump = 0
  let jm

  if (jy < jp || jy >= BREAKS[bl - 1]) {
    throw new Error(`Invalid Jalali year ${jy}`)
  }

  for (let i = 1; i < bl; i += 1) {
    jm = BREAKS[i]
    jump = jm - jp
    if (jy < jm) break
    leapJ = leapJ + div(jump, 33) * 8 + div(mod(jump, 33), 4)
    jp = jm
  }
  let n = jy - jp

  leapJ = leapJ + div(n, 33) * 8 + div(mod(n, 33) + 3, 4)
  if (mod(jump, 33) === 4 && jump - n === 4) leapJ += 1

  const leapG = div(gy, 4) - div((div(gy, 100) + 1) * 3, 4) - 150
  const march = 20 + leapJ - leapG

  if (jump - n < 6) n = n - jump + div(jump + 4, 33) * 33
  let leap = mod(mod(n + 1, 33) - 1, 4)
  if (leap === -1) leap = 4

  return { leap, gy, march }
}

function g2d(gy, gm, gd) {
  let d =
    div((gy + div(gm - 8, 6) + 100100) * 1461, 4) +
    div(153 * mod(gm + 9, 12) + 2, 5) +
    gd -
    34840408
  d = d - div(div(gy + 100100 + div(gm - 8, 6), 100) * 3, 4) + 752
  return d
}

function d2g(jdn) {
  let j = 4 * jdn + 139361631
  j = j + div(div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908
  const i = div(mod(j, 1461), 4) * 5 + 308
  const gd = div(mod(i, 153), 5) + 1
  const gm = mod(div(i, 153), 12) + 1
  const gy = div(j, 1461) - 100100 + div(8 - gm, 6)
  return { gy, gm, gd }
}

function j2d(jy, jm, jd) {
  const r = jalCal(jy)
  return g2d(r.gy, 3, r.march) + (jm - 1) * 31 - div(jm, 7) * (jm - 7) + jd - 1
}

function d2j(jdn) {
  const gy = d2g(jdn).gy
  let jy = gy - 621
  const r = jalCal(jy)
  const jdn1f = g2d(gy, 3, r.march)
  let k = jdn - jdn1f
  let jm
  let jd

  if (k >= 0) {
    if (k <= 185) {
      jm = 1 + div(k, 31)
      jd = mod(k, 31) + 1
      return { jy, jm, jd }
    }
    k -= 186
  } else {
    jy -= 1
    k += 179
    if (r.leap === 1) k += 1
  }
  jm = 7 + div(k, 30)
  jd = mod(k, 30) + 1
  return { jy, jm, jd }
}

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

export function toJalaali(gy, gm, gd) {
  return d2j(g2d(gy, gm, gd))
}

export function toGregorian(jy, jm, jd) {
  return d2g(j2d(jy, jm, jd))
}

export function isLeapJalaaliYear(jy) {
  return jalCal(jy).leap === 0
}

export function jalaaliMonthLength(jy, jm) {
  if (jm <= 6) return 31
  if (jm <= 11) return 30
  return isLeapJalaaliYear(jy) ? 30 : 29
}

const pad2 = (n) => String(n).padStart(2, '0')

export function isoFromJalali(jy, jm, jd) {
  const { gy, gm, gd } = toGregorian(jy, jm, jd)
  return `${gy}-${pad2(gm)}-${pad2(gd)}`
}

export function jalaliFromIso(iso) {
  const [gy, gm, gd] = String(iso).split('-').map(Number)
  return toJalaali(gy, gm, gd)
}

/** "1405-08-05" → "۵ آبان ۱۴۰۵" (optionally with weekday). */
export function formatJalali(iso, { withWeekday = false } = {}) {
  if (!iso) return ''
  const { jy, jm, jd } = jalaliFromIso(iso)
  const base = `${toPersianDigits(jd)} ${JALALI_MONTHS[jm - 1]} ${toPersianDigits(jy)}`
  if (!withWeekday) return base
  // JS getDay(): Sunday=0 … Saturday=6 → Saturday-first index.
  const weekdayIndex = (new Date(`${iso}T00:00:00`).getDay() + 1) % 7
  return `${WEEKDAYS[weekdayIndex]}، ${base}`
}

export function todayIso() {
  const now = new Date()
  return `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`
}

export function isoAddDays(iso, days) {
  const d = new Date(`${iso}T00:00:00`)
  d.setDate(d.getDate() + days)
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

/** Shift a Jalali year/month pair by ``delta`` months. */
export function addJalaliMonths(jy, jm, delta) {
  const total = jy * 12 + (jm - 1) + delta
  return { jy: Math.floor(total / 12), jm: (total % 12) + 1 }
}

/**
 * Build a Saturday-first month grid.
 * Every cell carries the Jalali date, its ISO equivalent, and whether it
 * belongs to the requested month (leading/trailing days are shown greyed).
 */
/** Saturday-first start of the week that contains ``iso``. */
export function startOfWeekIso(iso) {
  const jsDay = new Date(`${iso}T00:00:00`).getDay()
  const lead = (jsDay + 1) % 7
  return isoAddDays(iso, -lead)
}

/** Seven Saturday-first cells for the week that contains ``anchorIso``. */
export function buildWeekGrid(anchorIso, todayIsoValue = todayIso()) {
  const firstIso = startOfWeekIso(anchorIso)
  return Array.from({ length: 7 }, (_, index) => {
    const iso = isoAddDays(firstIso, index)
    const { jy, jm, jd } = jalaliFromIso(iso)
    return { jy, jm, jd, iso, inMonth: true, isToday: iso === todayIsoValue }
  })
}

/** "۱۴۰۵-۰۸-۰۵" style validity check for URL date params. */
export function isIsoDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(value || ''))) return false
  const parsed = new Date(`${value}T00:00:00`)
  return !Number.isNaN(parsed.getTime())
}

export function buildMonthGrid(jy, jm, todayIsoValue = todayIso()) {
  const length = jalaaliMonthLength(jy, jm)
  const firstIso = isoFromJalali(jy, jm, 1)
  // JS getDay(): Sunday=0 … Saturday=6 → Saturday-first offset.
  const jsDay = new Date(`${firstIso}T00:00:00`).getDay()
  const lead = (jsDay + 1) % 7

  const cells = []
  for (let i = lead; i > 0; i -= 1) {
    const iso = isoAddDays(firstIso, -i)
    const j = jalaliFromIso(iso)
    cells.push({ ...j, iso, inMonth: false, isToday: iso === todayIsoValue })
  }
  for (let day = 1; day <= length; day += 1) {
    const iso = isoFromJalali(jy, jm, day)
    cells.push({ jy, jm, jd: day, iso, inMonth: true, isToday: iso === todayIsoValue })
  }
  while (cells.length % 7 !== 0) {
    const iso = isoAddDays(cells[cells.length - 1].iso, 1)
    const j = jalaliFromIso(iso)
    cells.push({ ...j, iso, inMonth: false, isToday: iso === todayIsoValue })
  }

  const weeks = []
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7))
  return weeks
}
