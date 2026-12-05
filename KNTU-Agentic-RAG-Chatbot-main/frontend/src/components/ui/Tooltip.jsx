import { cloneElement, isValidElement, useEffect, useId, useRef, useState } from 'react'

/**
 * Tooltip (roadmap 0.4).
 *
 * Shows after a 300ms hover delay, immediately on keyboard focus, and on
 * touch (auto-hides). Escape dismisses. The trigger receives
 * `aria-describedby` while the tooltip is visible.
 */
export default function Tooltip({
  content,
  children,
  position = 'top',
  delay = 300,
  disabled = false,
  className = '',
}) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const showTimer = useRef(null)
  const hideTimer = useRef(null)

  const clearTimers = () => {
    clearTimeout(showTimer.current)
    clearTimeout(hideTimer.current)
  }

  useEffect(() => clearTimers, [])

  useEffect(() => {
    if (disabled) setOpen(false)
  }, [disabled])

  const show = (wait = delay) => {
    if (disabled) return
    clearTimers()
    if (wait <= 0) {
      setOpen(true)
      return
    }
    showTimer.current = setTimeout(() => setOpen(true), wait)
  }

  const hide = () => {
    clearTimers()
    setOpen(false)
  }

  const positions = {
    top: 'bottom-full mb-2 left-1/2 -translate-x-1/2',
    bottom: 'top-full mt-2 left-1/2 -translate-x-1/2',
    start: 'end-full me-2 top-1/2 -translate-y-1/2',
    end: 'start-full ms-2 top-1/2 -translate-y-1/2',
  }

  const trigger = isValidElement(children)
    ? cloneElement(children, {
        'aria-describedby': open
          ? [children.props['aria-describedby'], id].filter(Boolean).join(' ')
          : children.props['aria-describedby'],
      })
    : children

  return (
    <span
      className={`relative inline-flex ${className}`}
      onMouseEnter={() => show()}
      onMouseLeave={hide}
      onFocus={() => show(0)}
      onBlur={hide}
      onTouchStart={() => {
        show(0)
        hideTimer.current = setTimeout(() => setOpen(false), 2200)
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && open) {
          event.stopPropagation()
          hide()
        }
      }}
    >
      {trigger}
      <span
        id={id}
        role="tooltip"
        className={`pointer-events-none absolute z-[80] w-max max-w-[16rem] whitespace-normal rounded-md bg-night-900 px-2.5 py-1.5 text-meta leading-relaxed text-white shadow-float transition-opacity duration-150 dark:bg-night-700 ${
          positions[position] ?? positions.top
        } ${open ? 'opacity-100' : 'opacity-0'}`}
      >
        {content}
      </span>
    </span>
  )
}
