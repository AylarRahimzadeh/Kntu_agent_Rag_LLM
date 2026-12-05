import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { EllipsisHorizontalIcon } from '@heroicons/react/24/outline'

// Page-level header (roadmap 0.3): breadcrumb + one H1 + one-line description +
// actions. Every page renders exactly one of these, so the title and the
// primary action always sit in the same place.
//
// actions: array of { label, icon: Icon, to | href | onClick, variant }
//   variant: 'primary' | 'ghost' (default)
// A plain ReactNode is also accepted (rendered as-is, no mobile overflow).
//
// On < sm the actions collapse into a three-dot menu so nothing is
// hover-only or off-screen on a phone.

const BTN_BASE =
  'inline-flex items-center justify-center gap-2 h-11 rounded-lg text-sm font-medium ui-press disabled:opacity-50 disabled:cursor-not-allowed'

function actionClasses(variant) {
  if (variant === 'primary') {
    return `${BTN_BASE} px-4 bg-kntu-navy text-white dark:bg-kntu-navyLight dark:text-night-950 shadow-sm ui-hover-primary`
  }
  return `${BTN_BASE} px-3 text-kntu-gray-700 dark:text-night-text ui-hover-row`
}

function ActionContent({ icon: Icon, label }) {
  return (
    <>
      {Icon && <Icon className="h-[18px] w-[18px] flex-shrink-0" aria-hidden="true" />}
      <span>{label}</span>
    </>
  )
}

function ActionButton({ action, variant, onNavigate }) {
  const { label, icon, to, href, onClick, disabled } = action
  const className = actionClasses(variant)

  if (to) {
    return (
      <Link to={to} className={className} onClick={onNavigate}>
        <ActionContent icon={icon} label={label} />
      </Link>
    )
  }
  if (href) {
    return (
      <a href={href} className={className} onClick={onNavigate}>
        <ActionContent icon={icon} label={label} />
      </a>
    )
  }
  return (
    <button
      type="button"
      onClick={() => {
        onNavigate?.()
        onClick?.()
      }}
      disabled={disabled}
      className={className}
    >
      <ActionContent icon={icon} label={label} />
    </button>
  )
}

function OverflowMenu({ actions }) {
  const [open, setOpen] = useState(false)
  const wrapRef = useRef(null)
  const buttonRef = useRef(null)
  const firstItemRef = useRef(null)

  useEffect(() => {
    if (!open) return
    const onDown = (event) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target)) setOpen(false)
    }
    const onKey = (event) => {
      if (event.key === 'Escape') {
        setOpen(false)
        buttonRef.current?.focus()
      }
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    firstItemRef.current?.focus()
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const close = () => setOpen(false)

  return (
    <div ref={wrapRef} className="relative">
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="h-11 w-11 flex items-center justify-center rounded-lg text-kntu-gray-700 dark:text-night-text ui-hover-icon ui-press"
        aria-label="اکشن‌های صفحه"
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <EllipsisHorizontalIcon className="h-5 w-5" aria-hidden="true" />
      </button>

      {open && (
        <div
          role="menu"
          aria-label="اکشن‌های صفحه"
          className="absolute left-0 mt-2 w-56 bg-white dark:bg-night-850 border border-kntu-gray-200 dark:border-night-border rounded-xl shadow-cardHover z-40 animate-slideDown overflow-hidden py-1"
        >
          {actions.map((action, index) => {
            const { label, icon: Icon, to, href, onClick, disabled, variant } = action
            const itemClass = `w-full flex items-center gap-2 px-3 py-2.5 text-sm text-start ${
              variant === 'primary'
                ? 'font-medium text-kntu-navy dark:text-kntu-navyLight'
                : 'text-kntu-gray-700 dark:text-night-text'
            } min-h-11 ${disabled ? 'opacity-50 cursor-not-allowed' : 'ui-hover-row'}`
            const ref = index === 0 ? firstItemRef : undefined

            if (to) {
              return (
                <Link key={label} ref={ref} to={to} role="menuitem" className={itemClass} onClick={close}>
                  {Icon && <Icon className="h-[18px] w-[18px] flex-shrink-0" aria-hidden="true" />}
                  <span className="truncate">{label}</span>
                </Link>
              )
            }
            if (href) {
              return (
                <a key={label} ref={ref} href={href} role="menuitem" className={itemClass} onClick={close}>
                  {Icon && <Icon className="h-[18px] w-[18px] flex-shrink-0" aria-hidden="true" />}
                  <span className="truncate">{label}</span>
                </a>
              )
            }
            return (
              <button
                key={label}
                ref={ref}
                type="button"
                role="menuitem"
                disabled={disabled}
                className={itemClass}
                onClick={() => {
                  close()
                  // Keep focus on the visible trigger before the dialog opens so
                  // Modal's focus-restore target survives the menu unmount.
                  buttonRef.current?.focus()
                  onClick?.()
                }}
              >
                {Icon && <Icon className="h-[18px] w-[18px] flex-shrink-0" aria-hidden="true" />}
                <span className="truncate">{label}</span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

function Breadcrumb({ items }) {
  const list = Array.isArray(items) ? items : [{ label: items }]
  return (
    <nav aria-label="مسیر صفحه" className="mb-1.5">
      <ol className="flex flex-wrap items-center gap-1.5 text-meta text-kntu-gray-600 dark:text-night-muted">
        {list.map((item, index) => {
          const last = index === list.length - 1
          return (
            <li key={`${item.label}-${index}`} className="flex items-center gap-1.5 min-w-0">
              {item.to && !last ? (
                <Link to={item.to} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded px-0.5 ui-hover-row truncate">
                  {item.label}
                </Link>
              ) : (
                <span className={last ? 'text-kntu-gray-700 dark:text-night-text truncate' : 'truncate'} aria-current={last ? 'page' : undefined}>
                  {item.label}
                </span>
              )}
              {!last && <span aria-hidden="true" className="text-kntu-gray-400">/</span>}
            </li>
          )
        })}
      </ol>
    </nav>
  )
}

export default function PageHeader({
  title,
  description,
  breadcrumb,
  actions,
  className = '',
}) {
  const actionList = Array.isArray(actions) ? actions : null
  const customActions = actionList ? null : actions
  const primary = actionList?.find((action) => action.variant === 'primary')
  const secondary = actionList?.filter((action) => action !== primary) || []

  return (
    <div className={`relative flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between ${className}`}>
      <div className="min-w-0 pe-12 sm:pe-0">
        {breadcrumb && <Breadcrumb items={breadcrumb} />}
        <h1 className="text-page-title text-kntu-gray-900 dark:text-night-text break-words">{title}</h1>
        {description && (
          <p className="mt-1 text-body text-kntu-gray-600 dark:text-night-muted max-w-3xl">
            {description}
          </p>
        )}
      </div>

      {customActions && (
        <div className="flex items-center gap-2 flex-shrink-0">{customActions}</div>
      )}

      {actionList && actionList.length > 0 && (
        <>
          {/* Desktop: secondary buttons, then the single primary CTA. */}
          <div className="hidden sm:flex items-center gap-2 flex-shrink-0">
            {secondary.map((action) => (
              <ActionButton key={action.label} action={action} variant="ghost" />
            ))}
            {primary && <ActionButton action={primary} variant="primary" />}
          </div>

          {/* Mobile: everything lives in the three-dot menu, pinned to the
              top-end corner so it sits on the title row. */}
          <div className="sm:hidden absolute top-0 end-0">
            <OverflowMenu actions={primary ? [primary, ...secondary] : secondary} />
          </div>
        </>
      )}
    </div>
  )
}
