import { useId, useRef } from 'react'

/**
 * Tabs and segmented controls (roadmap 0.4).
 *
 * - `Tabs` owns `role="tablist"` with roving tabindex and RTL-aware arrow
 *   keys (ArrowLeft = next, ArrowRight = previous).
 * - `SegmentedControl` is the compact variant for filters/role switches.
 * - Pair with `useUrlTab` (src/hooks/useUrlTab.js) to keep the selection in
 *   the URL so refresh/back preserve it.
 */

export function Tabs({ tabs, value, onChange, ariaLabel = 'زبانه‌ها', className = '', panelId }) {
  const baseId = useId()
  const refs = useRef([])

  const focusTab = (index) => {
    const tab = tabs[index]
    if (!tab || tab.disabled) return
    refs.current[index]?.focus?.()
  }

  const onKeyDown = (event, index) => {
    const count = tabs.length
    let next = null
    if (event.key === 'ArrowLeft') next = (index + 1) % count // RTL: left is next
    else if (event.key === 'ArrowRight') next = (index - 1 + count) % count
    else if (event.key === 'Home') next = 0
    else if (event.key === 'End') next = count - 1
    if (next === null) return
    event.preventDefault()
    let cursor = next
    for (let i = 0; i < count; i += 1) {
      if (!tabs[cursor]?.disabled) break
      cursor = (cursor + 1) % count
    }
    focusTab(cursor)
    onChange?.(tabs[cursor].value)
  }

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={`flex items-center gap-1 overflow-x-auto border-b border-borderSubtle ${className}`}
    >
      {tabs.map((tab, index) => {
        const selected = tab.value === value
        const Icon = tab.icon
        return (
          <button
            key={tab.value}
            ref={(node) => {
              refs.current[index] = node
            }}
            type="button"
            role="tab"
            id={`${baseId}-tab-${index}`}
            aria-selected={selected}
            aria-controls={panelId || undefined}
            tabIndex={selected ? 0 : -1}
            disabled={tab.disabled}
            onClick={() => onChange?.(tab.value)}
            onKeyDown={(event) => onKeyDown(event, index)}
            className={`relative inline-flex items-center gap-2 whitespace-nowrap px-3 py-2.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
              selected
                ? 'text-primary dark:text-kntu-navyLight'
                : 'text-muted ui-hover-surface'
            }`}
          >
            {Icon && <Icon className="h-[18px] w-[18px]" aria-hidden="true" />}
            {tab.label}
            {tab.count != null && (
              <span className="rounded-full bg-surfaceMuted px-1.5 text-meta text-muted">
                {tab.count}
              </span>
            )}
            {selected && (
              <span className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-primary dark:bg-kntu-navyLight" />
            )}
          </button>
        )
      })}
    </div>
  )
}

export function SegmentedControl({
  options,
  value,
  onChange,
  ariaLabel = 'انتخاب',
  size = 'md',
  fullWidth = false,
  className = '',
}) {
  const pad = size === 'sm' ? 'h-11 px-2.5 text-xs' : 'h-11 px-3.5 text-sm'
  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className={`inline-flex items-center gap-1 rounded-lg border border-borderSubtle bg-surfaceSubtle p-1 ${
        fullWidth ? 'flex w-full' : ''
      } ${className}`}
    >
      {options.map((option) => {
        const active = option.value === value
        const Icon = option.icon
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={active}
            disabled={option.disabled}
            onClick={() => onChange?.(option.value)}
            className={`inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md font-medium ui-press disabled:cursor-not-allowed disabled:opacity-50 ${
              fullWidth ? 'flex-1' : ''
            } ${pad} ${
              active
                ? 'bg-surface text-primary shadow-card dark:text-kntu-navyLight'
                : 'text-muted ui-hover-surface'
            }`}
          >
            {Icon && <Icon className="h-[18px] w-[18px]" aria-hidden="true" />}
            {option.label}
          </button>
        )
      })}
    </div>
  )
}
