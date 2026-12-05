/**
 * Two-column profile navigation (roadmap 2.7).
 *
 * Desktop: a sticky vertical rail beside the section content.
 * Mobile: wrapped chips — no horizontal scroller, so the page never gains
 * sideways overflow at 360px.
 */
export default function SectionNav({
  sections,
  active,
  onSelect,
  ariaLabel = 'بخش‌های پروفایل',
  testIdPrefix = 'profile-nav',
}) {
  return (
    <aside className="min-w-0 lg:sticky lg:top-6 lg:self-start" data-testid="profile-nav">
      <nav aria-label={ariaLabel} className="flex flex-wrap gap-1.5 lg:flex-col lg:flex-nowrap">
        {sections.map((section) => {
          const Icon = section.icon
          const isActive = section.id === active
          return (
            <button
              key={section.id}
              type="button"
              data-testid={`${testIdPrefix}-${section.id}`}
              aria-current={isActive ? 'page' : undefined}
              onClick={() => onSelect(section.id)}
              className={`inline-flex min-h-11 shrink-0 items-center gap-2 rounded-lg px-3 text-sm font-medium ui-press lg:w-full ${
                isActive
                  ? 'bg-kntu-navy text-white shadow-sm dark:bg-kntu-navyLight dark:text-night-950'
                  : 'text-kntu-gray-700 ui-hover-row dark:text-night-text'
              }`}
            >
              {Icon && <Icon className="h-[18px] w-[18px] flex-shrink-0" aria-hidden="true" />}
              <span className="whitespace-nowrap">{section.label}</span>
            </button>
          )
        })}
      </nav>
    </aside>
  )
}
