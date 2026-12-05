import { useEffect, useId, useRef } from 'react'
import { createPortal } from 'react-dom'
import { XMarkIcon } from '@heroicons/react/24/outline'

/**
 * Single modal implementation (roadmap 0.4).
 *
 * Guarantees: role="dialog" + aria-modal, labelled by the title, focus trap,
 * Escape to close, body scroll lock, focus restore, outside click.
 *
 * Sizes: sm (384) / md (512) / lg (672) / xl (896). `maxWidth` stays for
 * backwards compatibility with callers that pass a Tailwind class.
 */
const SIZES = {
  sm: 'max-w-sm',
  md: 'max-w-lg',
  lg: 'max-w-2xl',
  xl: 'max-w-4xl',
}

const FOCUSABLE =
  'a[href], area[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), ' +
  'textarea:not([disabled]), iframe, [contenteditable="true"], [tabindex]:not([tabindex="-1"])'

// `placement` keeps the one-modal rule while allowing the chat sources sheet
// (bottom on phones) and the session drawer (inline-end on tablets).
const PLACEMENTS = {
  center: {
    wrapper: 'items-center justify-center p-4',
    panel: 'max-h-[85vh] rounded-xl animate-scaleIn',
  },
  bottom: {
    wrapper: 'items-end justify-center p-0 sm:p-4',
    panel: 'max-h-[85vh] rounded-t-2xl sm:rounded-xl animate-slideUp',
  },
  end: {
    wrapper: 'items-stretch justify-end p-0',
    panel: 'h-full max-h-full rounded-none border-y-0 border-e-0 animate-slideInLeft',
  },
  start: {
    wrapper: 'items-stretch justify-start p-0',
    panel: 'h-full max-h-full rounded-none border-y-0 border-s-0 animate-slideInRight',
  },
}

export default function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  size = 'md',
  maxWidth,
  closeOnBackdrop = true,
  className = '',
  bodyClassName = '',
  hideClose = false,
  placement = 'center',
}) {
  const titleId = useId()
  const descriptionId = useId()
  const panelRef = useRef(null)
  const prevFocusRef = useRef(null)
  // Keep the latest onClose without retriggering the effect (callers often
  // pass an inline arrow function).
  const onCloseRef = useRef(onClose)
  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  useEffect(() => {
    if (!open) return

    prevFocusRef.current = document.activeElement
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    const frame = requestAnimationFrame(() => {
      const panel = panelRef.current
      if (!panel) return
      // Respect an input that already grabbed focus (autoFocus / data-autofocus).
      const active = document.activeElement
      if (active && panel.contains(active) && active !== panel) return
      const preferred = panel.querySelector('[data-autofocus]')
      const first = panel.querySelector(FOCUSABLE)
      ;(preferred || first || panel).focus?.()
    })

    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.stopPropagation()
        onCloseRef.current?.()
        return
      }
      if (event.key !== 'Tab') return

      const panel = panelRef.current
      if (!panel) return
      const nodes = Array.from(panel.querySelectorAll(FOCUSABLE)).filter(
        (node) => node.offsetParent !== null || node === document.activeElement
      )
      if (nodes.length === 0) {
        event.preventDefault()
        panel.focus()
        return
      }
      const first = nodes[0]
      const last = nodes[nodes.length - 1]
      if (event.shiftKey && (document.activeElement === first || document.activeElement === panel)) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', onKeyDown)
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener('keydown', onKeyDown)
      document.body.style.overflow = prevOverflow
      prevFocusRef.current?.focus?.()
    }
  }, [open])

  if (!open) return null

  const width = maxWidth || SIZES[size] || SIZES.md
  const layout = PLACEMENTS[placement] || PLACEMENTS.center

  return createPortal(
    <div className={`fixed inset-0 z-[90] flex ${layout.wrapper}`}>
      <div
        className="absolute inset-0 bg-night-950/50 backdrop-blur-sm animate-fadeIn"
        onClick={closeOnBackdrop ? () => onCloseRef.current?.() : undefined}
        aria-hidden="true"
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title ? titleId : undefined}
        aria-describedby={description ? descriptionId : undefined}
        tabIndex={-1}
        className={`relative flex w-full flex-col border border-border bg-surface shadow-cardHover outline-none ${layout.panel} ${width} ${className}`}
      >
        {(title || !hideClose) && (
          <div className="flex items-start justify-between gap-4 border-b border-borderSubtle px-5 py-4">
            <div className="min-w-0">
              {title && (
                <h2
                  id={titleId}
                  className="text-section text-ink"
                >
                  {title}
                </h2>
              )}
              {description && (
                <p id={descriptionId} className="mt-1 text-meta text-muted">
                  {description}
                </p>
              )}
            </div>
            {!hideClose && (
              <button
                type="button"
                onClick={() => onCloseRef.current?.()}
                aria-label="بستن"
                className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-muted ui-hover-icon ui-press"
              >
                <XMarkIcon className="h-5 w-5" aria-hidden="true" />
              </button>
            )}
          </div>
        )}

        <div className={`flex-1 overflow-y-auto px-5 py-4 ${bodyClassName}`}>{children}</div>

        {footer && (
          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-borderSubtle px-5 py-4">
            {footer}
          </div>
        )}
      </div>
    </div>,
    document.body
  )
}
