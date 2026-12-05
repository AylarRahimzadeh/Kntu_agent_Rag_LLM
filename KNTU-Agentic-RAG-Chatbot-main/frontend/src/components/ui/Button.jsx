import Spinner from './Spinner'

/**
 * The one button in the app (roadmap 0.4).
 *
 * - Fixed heights: sm 40px, md 44px (default), lg 48px.
 * - `type="button"` by default so a stray button never submits a form.
 * - `loading` shows a spinner, disables the button and sets `aria-busy`.
 * - Icons are always 18px with an 8px gap (`gap-2`).
 * - Hover only through the shared `ui-hover-*` language.
 */
const BASE =
  'inline-flex items-center justify-center gap-2 rounded-lg font-medium ui-press select-none ' +
  'disabled:opacity-50 disabled:cursor-not-allowed ' +
  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-kntu-navy/40 focus-visible:ring-offset-2 ' +
  'dark:focus-visible:ring-kntu-navyLight/40 dark:focus-visible:ring-offset-night-950'

const SIZES = {
  sm: 'h-11 px-3.5 text-xs',
  md: 'h-11 px-4 text-sm',
  lg: 'h-12 px-5 text-body',
}

const VARIANTS = {
  primary: 'bg-primarySolid text-white shadow-sm ui-hover-primary',
  secondary: 'bg-surfaceMuted text-ink ui-hover-surface',
  danger: 'bg-dangerSolid text-white shadow-sm ui-hover-danger-solid',
  ghost: 'text-subtle ui-hover-surface',
  outline: 'border border-border bg-surface text-ink ui-hover-surface',
}

const ICON_SIZE = 'h-[18px] w-[18px] shrink-0'

export default function Button({
  children,
  variant = 'primary',
  size = 'md',
  className = '',
  type = 'button',
  loading = false,
  loadingText,
  icon: Icon,
  iconRight: IconRight,
  fullWidth = false,
  disabled = false,
  ...props
}) {
  const variantClass = VARIANTS[variant] ?? VARIANTS.primary
  const sizeClass = SIZES[size] ?? SIZES.md

  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`${BASE} ${sizeClass} ${variantClass} ${fullWidth ? 'w-full' : ''} ${className}`}
      {...props}
    >
      {loading ? (
        <Spinner size="sm" />
      ) : (
        Icon && <Icon className={ICON_SIZE} aria-hidden="true" />
      )}
      {(children != null || (loading && loadingText)) && (
        <span className="inline-flex items-center">{loading && loadingText ? loadingText : children}</span>
      )}
      {!loading && IconRight && <IconRight className={ICON_SIZE} aria-hidden="true" />}
    </button>
  )
}
