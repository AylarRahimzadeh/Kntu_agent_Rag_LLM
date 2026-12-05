import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import {
  CheckCircleIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'

/**
 * Toasts (roadmap 0.4).
 *
 * - Announced through `aria-live="polite"`.
 * - Optional action (e.g. «بازگردانی») and dismiss button.
 * - Progress bar for timed toasts; `duration: 0` keeps it until dismissed.
 *
 * Usage:
 *   toast.success('ذخیره شد')
 *   toast.info('سند حذف شد', { action: { label: 'بازگردانی', onClick: undo } })
 *   toast({ message: '...', type: 'error', duration: 6000 })
 */
const ToastContext = createContext(null)

const ICONS = {
  success: CheckCircleIcon,
  error: ExclamationTriangleIcon,
  info: InformationCircleIcon,
}

const TONES = {
  success: 'border-s-success text-success',
  error: 'border-s-danger text-danger',
  info: 'border-s-info text-info',
}

const DEFAULT_DURATION = {
  success: 3500,
  error: 6000,
  info: 4000,
}

let nextId = 0

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const timers = useRef(new Map())

  const clearTimer = (id) => {
    const timer = timers.current.get(id)
    if (timer) clearTimeout(timer)
    timers.current.delete(id)
  }

  const dismiss = useCallback((id) => {
    clearTimer(id)
    setToasts((prev) => prev.filter((item) => item.id !== id))
  }, [])

  useEffect(() => {
    const map = timers.current
    return () => {
      map.forEach((timer) => clearTimeout(timer))
      map.clear()
    }
  }, [])

  const push = useCallback(
    (message, type = 'info', options = {}) => {
      const id = ++nextId
      const duration =
        options.duration === undefined ? DEFAULT_DURATION[type] ?? 4000 : options.duration
      setToasts((prev) => [
        ...prev.slice(-3),
        { id, message, type, duration, action: options.action },
      ])
      if (duration > 0) {
        timers.current.set(
          id,
          setTimeout(() => dismiss(id), duration)
        )
      }
      return id
    },
    [dismiss]
  )

  const toast = useCallback(
    (input, type = 'info', options) => {
      if (input && typeof input === 'object') {
        const { message, type: itemType = 'info', ...rest } = input
        return push(message, itemType, rest)
      }
      const opts = typeof options === 'number' ? { duration: options } : options || {}
      return push(input, type, opts)
    },
    [push]
  )

  const api = useMemo(
    () => ({
      toast,
      success: (message, options) => toast(message, 'success', options),
      error: (message, options) => toast(message, 'error', options),
      info: (message, options) => toast(message, 'info', options),
      dismiss,
    }),
    [toast, dismiss]
  )

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        aria-live="polite"
        aria-relevant="additions"
        className="fixed bottom-4 left-4 z-[100] flex w-[calc(100%-2rem)] max-w-sm flex-col gap-2"
      >
        {toasts.map((item) => {
          const Icon = ICONS[item.type] || InformationCircleIcon
          return (
            <div
              key={item.id}
              className={`relative overflow-hidden flex items-start gap-3 rounded-lg border border-border border-s-4 bg-surface px-4 py-3 shadow-cardHover animate-slideInRight ${TONES[item.type] ?? TONES.info}`}
            >
              <Icon className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="text-sm leading-relaxed text-ink">{item.message}</p>
                {item.action && (
                  <button
                    type="button"
                    onClick={() => {
                      item.action.onClick?.()
                      dismiss(item.id)
                    }}
                    className="mt-1.5 -mx-1 rounded px-1 text-meta font-semibold text-primary underline underline-offset-4 dark:text-kntu-navyLight ui-hover-surface"
                  >
                    {item.action.label}
                  </button>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismiss(item.id)}
                aria-label="بستن اعلان"
                className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-md text-muted ui-hover-icon ui-press"
              >
                <XMarkIcon className="h-4 w-4" aria-hidden="true" />
              </button>

              {item.duration > 0 && (
                <span className="pointer-events-none absolute inset-x-0 bottom-0 h-0.5 bg-kntu-gray-200 dark:bg-night-700" aria-hidden="true">
                  <span
                    className="toast-progress block h-full bg-current"
                    style={{ animationDuration: `${item.duration}ms` }}
                  />
                </span>
              )}
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  return useContext(ToastContext)
}
