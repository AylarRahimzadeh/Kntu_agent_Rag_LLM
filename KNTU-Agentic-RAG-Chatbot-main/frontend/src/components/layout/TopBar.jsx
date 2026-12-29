import { useEffect, useRef, useState } from 'react'
import { Link, useOutletContext } from 'react-router-dom'
import {
  ArrowPathIcon,
  BellIcon,
  CalendarDaysIcon,
  ChatBubbleLeftRightIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  MagnifyingGlassIcon,
  MegaphoneIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'
import { useAuth } from '../../context/AuthContext'
import ThemeToggle from '../ui/ThemeToggle'
import IconButton from '../ui/IconButton'
import HamburgerButton from './HamburgerButton'
import EmptyState from '../ui/EmptyState'
import Skeleton from '../ui/Skeleton'
import useNotifications from '../../hooks/useNotifications'
import kntuLogo from '../../assets/kntu-logo.svg'

// Roadmap 4.3 — icons/severity tones for the real role-aware notification feed.
const NOTIFICATION_ICONS = {
  system: ExclamationTriangleIcon,
  document: DocumentTextIcon,
  job: ArrowPathIcon,
  feedback: ChatBubbleLeftRightIcon,
  announcement: MegaphoneIcon,
  answer: SparklesIcon,
}

const SEVERITY_TONES = {
  info: 'text-info',
  success: 'text-success',
  warning: 'text-warning',
  error: 'text-danger',
}

function readStoredIds(key) {
  try {
    const raw = localStorage.getItem(key)
    const parsed = raw ? JSON.parse(raw) : []
    return new Set(Array.isArray(parsed) ? parsed : [])
  } catch {
    return new Set()
  }
}

function formatRelativeTime(value) {
  const date = value ? new Date(value) : null
  if (!date || Number.isNaN(date.getTime())) return ''
  const diff = date.getTime() - Date.now()
  const absolute = Math.abs(diff)
  if (absolute < 60_000) return 'همین حالا'
  try {
    const formatter = new Intl.RelativeTimeFormat('fa', { numeric: 'auto' })
    const units = [
      ['day', 86_400_000],
      ['hour', 3_600_000],
      ['minute', 60_000],
    ]
    for (const [unit, size] of units) {
      if (absolute >= size) return formatter.format(Math.round(diff / size), unit)
    }
  } catch {
    /* fall through to a plain date */
  }
  try {
    return new Intl.DateTimeFormat('fa-IR', { dateStyle: 'medium' }).format(date)
  } catch {
    return ''
  }
}

function NotificationRow({ item, unread, onSelect }) {
  const Icon = NOTIFICATION_ICONS[item.kind] || BellIcon
  const tone = SEVERITY_TONES[item.severity] || 'text-muted'
  const content = (
    <>
      <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-md bg-surfaceMuted ${tone}`}>
        <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block break-words text-sm font-medium leading-relaxed text-ink">
          {item.title}
        </span>
        {item.detail && (
          <span className="mt-0.5 block break-words text-xs leading-relaxed text-muted">
            {item.detail}
          </span>
        )}
        <span className="mt-1 block text-xs text-muted">{formatRelativeTime(item.ts)}</span>
      </span>
      {unread && (
        <span
          aria-hidden="true"
          data-testid={`notification-dot-${item.id}`}
          className="mt-1 h-2 w-2 shrink-0 rounded-full bg-kntu-orange"
        />
      )}
    </>
  )

  if (item.href) {
    return (
      <Link
        to={item.href}
        onClick={onSelect}
        data-testid={`notification-item-${item.id}`}
        className="flex min-h-11 items-start gap-3 px-4 py-3 ui-hover-row ui-press"
      >
        {content}
      </Link>
    )
  }

  return (
    <button
      type="button"
      onClick={onSelect}
      data-testid={`notification-item-${item.id}`}
      className="flex min-h-11 w-full items-start gap-3 px-4 py-3 text-start ui-hover-row ui-press"
    >
      {content}
    </button>
  )
}

export default function TopBar({ title, breadcrumb, drawerOpen, onToggleDrawer, onOpenCommandPalette }) {
  const { currentUser } = useAuth()
  // TopBar lives in AppLayout (outside <Outlet>), so it receives the drawer
  // controls as props. useOutletContext stays as a compatibility fallback.
  const ctx = useOutletContext() || {}
  const isDrawerOpen = drawerOpen ?? ctx.drawerOpen ?? false
  const toggleDrawer = onToggleDrawer || ctx.toggleDrawer || ctx.openSidebar
  const [notifOpen, setNotifOpen] = useState(false)
  const wrapRef = useRef(null)

  const home = currentUser?.role === 'admin' ? '/admin' : '/dashboard'
  // Real current date (Jalali) — no fabricated data, just fills the app chrome
  // on desktop where the page title already lives in PageHeader.
  const todayLabel = (() => {
    try {
      return new Intl.DateTimeFormat('fa-IR', {
        weekday: 'long',
        day: 'numeric',
        month: 'long',
      }).format(new Date())
    } catch {
      return ''
    }
  })()

  // Roadmap 4.3 — real role-aware feed, read state per user in localStorage.
  const notifications = useNotifications()
  const readKey = `kntu_notifications_read_${currentUser?.username || 'guest'}`
  const [readIds, setReadIds] = useState(() => readStoredIds(readKey))
  const bellRef = useRef(null)

  useEffect(() => {
    setReadIds(readStoredIds(readKey))
  }, [readKey])

  const markRead = (ids) => {
    if (!ids.length) return
    setReadIds((previous) => {
      const next = new Set(previous)
      for (const id of ids) next.add(id)
      const stored = Array.from(next).slice(-200)
      try {
        localStorage.setItem(readKey, JSON.stringify(stored))
      } catch {
        /* storage may be unavailable */
      }
      return new Set(stored)
    })
  }

  const unreadItems = notifications.items.filter((item) => !readIds.has(item.id))
  const hasUnread = unreadItems.length > 0

  // Close on outside-click + ESC, reliably (works across any DOM stacking quirk).
  useEffect(() => {
    if (!notifOpen) return
    const onDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) setNotifOpen(false)
    }
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setNotifOpen(false)
        bellRef.current?.focus()
      }
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [notifOpen])

  const toggleNotif = () => {
    const next = !notifOpen
    setNotifOpen(next)
    if (next) notifications.reload()
  }

  const selectNotification = (item) => {
    markRead([item.id])
    setNotifOpen(false)
  }

  return (
    <header className="app-topbar sticky top-0 z-30 h-16 bg-white dark:bg-night-900 border-b border-kntu-gray-200 dark:border-night-border flex items-center justify-between gap-3 px-4 sm:px-6">
      <div className="flex items-center gap-3 min-w-0">
        {/* Mobile navigation control. The desktop sidebar replaces it at lg+. */}
        <div className="lg:hidden">
          <HamburgerButton open={!!isDrawerOpen} onToggle={toggleDrawer} />
        </div>

        {/* Mobile brand: the desktop sidebar already carries it at lg+. */}
        <Link to={home} className="lg:hidden flex min-h-11 items-center gap-2 min-w-0 rounded-lg ui-hover-row">
          <img src={kntuLogo} alt="KNTU" className="h-8 w-8 flex-shrink-0" />
          <span className="text-sm font-bold text-kntu-navy dark:text-night-text truncate">
            سامانه پاسخگویی آموزشی
          </span>
        </Link>

        {/* Optional compatibility title (pages should use PageHeader instead). */}
        {title && (
          <div className="hidden lg:block min-w-0">
            <h1 className="text-kntu-gray-900 dark:text-night-text font-semibold text-base truncate">{title}</h1>
            {breadcrumb && <p className="text-kntu-gray-600 dark:text-night-muted text-xs truncate">{breadcrumb}</p>}
          </div>
        )}

        {!title && todayLabel && (
          <p className="hidden lg:flex items-center gap-1.5 text-meta text-kntu-gray-600 dark:text-night-muted">
            <CalendarDaysIcon className="h-4 w-4" aria-hidden="true" />
            <span>امروز، {todayLabel}</span>
          </p>
        )}
      </div>

      <div className="hidden min-w-0 flex-1 md:flex">
        <button
          type="button"
          onClick={onOpenCommandPalette}
          aria-label="پالت دستورها"
          aria-keyshortcuts="Control+K Meta+K"
          data-testid="command-palette-trigger"
          className="inline-flex h-11 w-full min-w-0 items-center gap-2 rounded-lg border border-kntu-gray-200 dark:border-night-border bg-surface px-3 text-xs text-kntu-gray-600 dark:text-night-muted ui-hover-surface ui-press"
        >
          <MagnifyingGlassIcon className="h-[18px] w-[18px] flex-shrink-0" aria-hidden="true" />
          <span className="truncate">جستجو یا پرش…</span>
          <kbd className="ms-auto flex-shrink-0 rounded border border-border bg-surfaceMuted px-1.5 py-0.5 font-sans text-xs text-muted">
            Ctrl K
          </kbd>
        </button>
      </div>

      <div className="flex shrink-0 items-center gap-1 sm:gap-2">
        <IconButton
          icon={MagnifyingGlassIcon}
          label="پالت دستورها"
          onClick={onOpenCommandPalette}
          aria-keyshortcuts="Control+K Meta+K"
          data-testid="command-palette-trigger-mobile"
          className="md:hidden"
        />

        <ThemeToggle />

        {/* Notifications (roadmap 4.3 — real, role-aware feed) */}
        <div ref={wrapRef} className="relative">
          <button
            ref={bellRef}
            onClick={toggleNotif}
            aria-label="اعلان‌ها"
            aria-haspopup="true"
            aria-expanded={notifOpen}
            aria-controls="topbar-notifications"
            data-testid="topbar-notifications-trigger"
            className="relative flex h-11 w-11 items-center justify-center rounded-lg text-kntu-gray-600 dark:text-night-muted ui-hover-icon ui-press"
          >
            <BellIcon className="h-5 w-5" aria-hidden="true" />
            {hasUnread && (
              <>
                <span className="sr-only">
                  {unreadItems.length.toLocaleString('fa-IR')} اعلان خوانده‌نشده
                </span>
                <span
                  aria-hidden="true"
                  data-testid="notification-unread-dot"
                  className="absolute right-2 top-2 h-2 w-2 rounded-full bg-kntu-orange ring-2 ring-white dark:ring-night-900"
                />
              </>
            )}
          </button>

          {notifOpen && (
            <div
              id="topbar-notifications"
              role="region"
              aria-label="اعلان‌ها"
              data-testid="topbar-notifications-panel"
              className="absolute left-0 z-40 mt-2 w-[min(88vw,20rem)] overflow-hidden rounded-xl border border-kntu-gray-200 bg-white shadow-cardHover animate-slideDown dark:border-night-border dark:bg-night-850"
            >
              <div className="flex items-center justify-between gap-2 border-b border-kntu-gray-200 px-4 py-2.5 dark:border-night-border">
                <p className="font-semibold text-sm text-kntu-gray-900 dark:text-night-text">
                  اعلان‌ها
                </p>
                <div className="flex items-center gap-1">
                  {hasUnread && (
                    <button
                      type="button"
                      onClick={() => markRead(notifications.items.map((item) => item.id))}
                      data-testid="notification-mark-all"
                      className="min-h-11 rounded-lg px-2 text-xs text-kntu-gray-600 ui-hover-row ui-press dark:text-night-muted"
                    >
                      همه خوانده شد
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={notifications.reload}
                    aria-label="به‌روزرسانی اعلان‌ها"
                    data-testid="notification-refresh"
                    className="grid h-11 w-11 place-items-center rounded-lg text-kntu-gray-600 ui-hover-icon ui-press dark:text-night-muted"
                  >
                    <ArrowPathIcon
                      className={`h-[18px] w-[18px] ${notifications.loading ? 'animate-spin' : ''}`}
                      aria-hidden="true"
                    />
                  </button>
                </div>
              </div>

              {notifications.error && (
                <div
                  role="alert"
                  data-testid="notification-error"
                  className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle px-4 py-2 text-xs text-danger"
                >
                  <span>دریافت اعلان‌ها ناموفق بود.</span>
                  <button
                    type="button"
                    onClick={notifications.reload}
                    className="min-h-11 rounded-lg px-2 font-medium ui-hover-row ui-press"
                  >
                    تلاش دوباره
                  </button>
                </div>
              )}

              <div className="max-h-[min(70vh,24rem)] overflow-y-auto">
                {notifications.loading && notifications.items.length === 0 && (
                  <div data-testid="notification-loading" className="space-y-2 p-4">
                    <Skeleton className="h-12 w-full" />
                    <Skeleton className="h-12 w-full" />
                  </div>
                )}

                {!notifications.loading &&
                  !notifications.error &&
                  notifications.items.length === 0 && (
                    <div data-testid="notification-empty">
                      <EmptyState
                        compact
                        icon={BellIcon}
                        title="اعلان تازه‌ای ندارید"
                        description="رخدادهای واقعی سامانه اینجا نمایش داده می‌شوند."
                      />
                    </div>
                  )}

                {notifications.items.length > 0 && (
                  <div className="divide-y divide-kntu-gray-100 dark:divide-night-border">
                    {notifications.items.map((item) => (
                      <NotificationRow
                        key={item.id}
                        item={item}
                        unread={!readIds.has(item.id)}
                        onSelect={() => selectNotification(item)}
                      />
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        <span className="hidden sm:block text-kntu-gray-900 dark:text-night-text text-sm font-medium pr-1">
          {currentUser?.name}
        </span>
      </div>
    </header>
  )
}
