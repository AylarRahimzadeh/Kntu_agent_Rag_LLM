import { useState } from 'react'
import { ChevronDownIcon } from '@heroicons/react/24/outline'
import { staggerStyle } from '../../design/motion'

// MotionCard (Phase 12.4): staggered fade-and-rise on mount, hover lift with
// shadow, press feedback, optional expand/collapse via layout-friendly grid
// animation. Honors prefers-reduced-motion through CSS (movement disabled,
// simple fades kept). Do NOT use for streaming chat tokens or long lists
// beyond the first screenful: after `staggerLimit` cards the delay is dropped
// so a long list never feels slow to settle (roadmap 0.5).

export default function MotionCard({
  children,
  className = '',
  index = 0,
  hover = true,
  stagger = true,
  staggerLimit = 8,
  expandable = false,
  expandedLabel = 'نمایش بیشتر',
  collapsedLabel = 'نمایش بیشتر',
  defaultExpanded = false,
}) {
  const [expanded, setExpanded] = useState(defaultExpanded)

  if (!expandable) {
    return (
      <div
        className={`motion-card bg-white dark:bg-night-850 rounded-xl shadow-card border border-kntu-gray-200 dark:border-night-border ${hover ? 'ui-hover-lift' : ''} ${className}`}
        style={stagger ? staggerStyle(index, staggerLimit) : undefined}
      >
        {children}
      </div>
    )
  }

  return (
    <div
      className={`motion-card bg-white dark:bg-night-850 rounded-xl shadow-card border border-kntu-gray-200 dark:border-night-border ${hover ? 'ui-hover-lift' : ''} ${className}`}
      style={stagger ? staggerStyle(index, staggerLimit) : undefined}
    >
      {children}
      <div className="motion-expand px-5 pb-5" data-open={expanded}>
        <div>{/* reserved for future expandable content */}</div>
      </div>
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        className="flex items-center gap-1 px-5 pb-4 text-xs font-medium text-kntu-navy dark:text-kntu-navyLight hover:underline"
      >
        <ChevronDownIcon className={`h-3.5 w-3.5 transition-transform ${expanded ? 'rotate-180' : ''}`} />
        {expanded ? expandedLabel : collapsedLabel}
      </button>
    </div>
  )
}
