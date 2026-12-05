import { useEffect, useRef, useState } from 'react'
import { EllipsisHorizontalIcon } from '@heroicons/react/24/outline'

/**
 * Three-dot menu (roadmap 0.4).
 *
 * Keyboard: Enter/Space opens, ArrowDown/Up move, Home/End jump, Escape
 * closes and returns focus, Tab closes. Outside click closes. The default
 * trigger is 44x44 for touch; `items` accept `{ label, icon, onClick,
 * danger, disabled, separator }`.
 */
export default function DropdownMenu({
  items = [],
  label = 'گزینه‌های بیشتر',
  icon: Icon = EllipsisHorizontalIcon,
  trigger,
  align = 'end',
  direction = 'down',
  className = '',
  menuClassName = '',
  disabled = false,
}) {
  const [open, setOpen] = useState(false)
  const [activeIndex, setActiveIndex] = useState(-1)
  const rootRef = useRef(null)
  const triggerRef = useRef(null)
  const itemRefs = useRef([])

  const enabled = items.map((item, index) => ({ item, index })).filter(({ item }) => !item.disabled && !item.separator)

  const close = (restoreFocus = true) => {
    setOpen(false)
    setActiveIndex(-1)
    if (restoreFocus) triggerRef.current?.focus?.()
  }

  const focusItem = (index) => {
    setActiveIndex(index)
    itemRefs.current[index]?.focus?.()
  }

  useEffect(() => {
    if (!open) return

    const onPointerDown = (event) => {
      if (rootRef.current && !rootRef.current.contains(event.target)) close(false)
    }
    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.stopPropagation()
        close()
        return
      }
      if (event.key === 'Tab') {
        close(false)
        return
      }
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault()
        if (!enabled.length) return
        const current = enabled.findIndex(({ index }) => index === activeIndex)
        const step = event.key === 'ArrowDown' ? 1 : -1
        const next =
          current === -1
            ? (step === 1 ? 0 : enabled.length - 1)
            : (current + step + enabled.length) % enabled.length
        focusItem(enabled[next].index)
      }
      if (event.key === 'Home') {
        event.preventDefault()
        if (enabled.length) focusItem(enabled[0].index)
      }
      if (event.key === 'End') {
        event.preventDefault()
        if (enabled.length) focusItem(enabled[enabled.length - 1].index)
      }
    }

    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open, activeIndex, enabled.length])

  const openMenu = () => {
    if (disabled) return
    if (open) {
      close()
      return
    }
    setOpen(true)
    requestAnimationFrame(() => {
      const first = items.findIndex((item) => !item.disabled && !item.separator)
      if (first >= 0) itemRefs.current[first]?.focus?.()
      setActiveIndex(first)
    })
  }

  const defaultTrigger = (
    <button
      ref={triggerRef}
      type="button"
      aria-haspopup="menu"
      aria-expanded={open}
      aria-label={label}
      disabled={disabled}
      onClick={openMenu}
      onKeyDown={(event) => {
        if (event.key === 'ArrowDown') {
          event.preventDefault()
          if (!open) openMenu()
        }
      }}
      className={`inline-flex h-11 w-11 items-center justify-center rounded-lg text-subtle ui-hover-icon ui-press disabled:opacity-50 ${className}`}
    >
      <Icon className="h-5 w-5" aria-hidden="true" />
    </button>
  )

  const triggerNode = trigger ? (
    <span
      ref={triggerRef}
      onClick={openMenu}
      className="inline-flex"
      role="presentation"
    >
      {trigger}
    </span>
  ) : (
    defaultTrigger
  )

  return (
    <div ref={rootRef} className="relative inline-flex">
      {triggerNode}

      {open && (
        <div
          role="menu"
          aria-label={label}
          className={`absolute z-[70] min-w-[11rem] overflow-hidden rounded-lg border border-border bg-surface p-1 shadow-float animate-slideDown ${
            direction === 'up' ? 'bottom-full mb-1' : 'top-full mt-1'
          } ${align === 'start' ? 'start-0' : 'end-0'} ${menuClassName}`}
        >
          {items.map((item, index) => {
            if (item.separator) {
              return <div key={item.key ?? `sep-${index}`} role="separator" className="my-1 h-px bg-borderSubtle" />
            }
            const ItemIcon = item.icon
            return (
              <button
                key={item.key ?? item.label ?? index}
                ref={(node) => {
                  itemRefs.current[index] = node
                }}
                type="button"
                role="menuitem"
                tabIndex={-1}
                disabled={item.disabled}
                onClick={(event) => {
                  item.onClick?.(event)
                  close()
                }}
                onMouseEnter={() => setActiveIndex(index)}
                className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-start text-sm ui-hover-row disabled:cursor-not-allowed disabled:opacity-50 ${
                  item.danger
                    ? 'text-danger ui-hover-danger'
                    : 'text-ink'
                }`}
              >
                {ItemIcon && <ItemIcon className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />}
                <span className="flex-1">{item.label}</span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
