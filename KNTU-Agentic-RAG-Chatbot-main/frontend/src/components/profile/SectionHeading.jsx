/** Card header shared by every profile section. */
export default function SectionHeading({ icon: Icon, title, description, action }) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div className="flex min-w-0 items-start gap-3">
        {Icon && (
          <div className="rounded-lg bg-kntu-navy/10 p-2 dark:bg-kntu-navyLight/10">
            <Icon className="h-5 w-5 text-kntu-navy dark:text-kntu-navyLight" aria-hidden="true" />
          </div>
        )}
        <div className="min-w-0">
          <h2 className="font-semibold text-kntu-gray-900 dark:text-night-text">{title}</h2>
          {description && (
            <p className="mt-0.5 text-xs leading-relaxed text-kntu-gray-600 dark:text-night-muted">
              {description}
            </p>
          )}
        </div>
      </div>
      {action && <div className="flex flex-shrink-0 flex-wrap items-center gap-2">{action}</div>}
    </div>
  )
}
