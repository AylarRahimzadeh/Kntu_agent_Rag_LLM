/**
 * Empty list/form state (roadmap 0.4).
 *
 * Every list should use this instead of an ad-hoc «داده‌ای نیست» paragraph:
 * icon + title + explanation + one clear CTA.
 */
export default function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  compact = false,
  className = '',
  children,
}) {
  return (
    <div
      className={`flex flex-col items-center justify-center text-center animate-fadeIn ${
        compact ? 'py-10' : 'py-16'
      } ${className}`}
    >
      {Icon && (
        <div
          className={`mb-4 flex items-center justify-center rounded-2xl bg-surfaceMuted text-muted ${
            compact ? 'h-12 w-12' : 'h-16 w-16'
          }`}
        >
          <Icon className={compact ? 'h-6 w-6' : 'h-8 w-8'} aria-hidden="true" />
        </div>
      )}
      {title && <p className="mb-1 text-body font-semibold text-ink">{title}</p>}
      {description && (
        <p className="mb-4 max-w-sm text-sm leading-relaxed text-muted">{description}</p>
      )}
      {children}
      {action && <div className="mt-1 flex flex-wrap items-center justify-center gap-2">{action}</div>}
    </div>
  )
}
