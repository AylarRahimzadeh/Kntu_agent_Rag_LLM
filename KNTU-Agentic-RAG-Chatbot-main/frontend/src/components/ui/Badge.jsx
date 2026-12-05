/**
 * Status/role badge (roadmap 0.4).
 *
 * `variant` is the supported prop; `value` is kept for older call sites.
 * Status colours keep their meaning: green success, orange warning, red
 * danger, navy/teal info. `dot` adds a small status dot for dense tables.
 */
const VARIANTS = {
  neutral: 'bg-kntu-gray-100 text-kntu-gray-800 dark:bg-night-700 dark:text-night-text',
  info: 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight',
  primary: 'bg-kntu-navy text-white dark:bg-kntu-navyLight dark:text-night-950',
  success: 'bg-green-100 text-green-800 dark:bg-green-500/15 dark:text-green-300',
  warning: 'bg-orange-100 text-orange-800 dark:bg-orange-500/15 dark:text-orange-300',
  danger: 'bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300',

  // Domain aliases kept so existing call sites keep working.
  indexed: 'bg-green-100 text-green-800 dark:bg-green-500/15 dark:text-green-300',
  pending: 'bg-orange-100 text-orange-800 dark:bg-orange-500/15 dark:text-orange-300',
  error: 'bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300',
  processing: 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight',
  admin: 'bg-kntu-navy text-white dark:bg-kntu-navyLight dark:text-night-950',
  student: 'bg-kntu-gray-100 text-kntu-gray-800 dark:bg-night-700 dark:text-night-text',
  supervisor: 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight',
}

const LABELS = {
  indexed: 'ایندکس شده',
  pending: 'در انتظار',
  error: 'خطا',
  processing: 'در حال پردازش',
  admin: 'مسئول آموزش',
  student: 'دانشجو',
  supervisor: 'ناظر',
}

const SIZES = {
  sm: 'px-2 py-0.5 text-meta',
  md: 'px-2.5 py-1 text-meta',
}

export default function Badge({
  value,
  variant,
  label,
  children,
  dot = false,
  size = 'sm',
  className = '',
}) {
  const key = variant ?? value ?? 'neutral'
  const cls = VARIANTS[key] ?? VARIANTS.neutral
  const text = children ?? label ?? LABELS[key] ?? key

  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full font-medium ${SIZES[size] ?? SIZES.sm} ${cls} ${className}`}
    >
      {dot && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-current" aria-hidden="true" />}
      {text}
    </span>
  )
}

export { VARIANTS as BADGE_VARIANTS }
