// Single source of truth for the faculty picker and filters (roadmap 2.3).
// User records store the faculty as free text, so `withFacultyOptions` also
// keeps any legacy/custom value that is already attached to a user.
export const FACULTIES = [
  'مهندسی کامپیوتر',
  'مهندسی برق',
  'مهندسی مکانیک',
  'مهندسی عمران',
  'مهندسی صنایع',
  'مهندسی مواد و متالورژی',
  'مهندسی شیمی',
  'مهندسی نفت',
  'مهندسی نقشه‌برداری',
  'مهندسی هوافضا',
  'علوم پایه',
  'مدیریت و اقتصاد',
  'علوم انسانی',
  'ستاد مرکزی',
]

/** Faculty options plus any value already used by the loaded users. */
export function withFacultyOptions(extra = []) {
  const seen = new Set(FACULTIES)
  const merged = [...FACULTIES]
  extra.forEach((value) => {
    const trimmed = (value || '').trim()
    if (trimmed && !seen.has(trimmed)) {
      seen.add(trimmed)
      merged.push(trimmed)
    }
  })
  return merged
}
