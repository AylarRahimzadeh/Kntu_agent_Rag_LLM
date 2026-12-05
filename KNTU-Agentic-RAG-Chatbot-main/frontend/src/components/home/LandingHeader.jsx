import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRightOnRectangleIcon,
  Bars3Icon,
  ChatBubbleLeftRightIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import ThemeToggle from '../ui/ThemeToggle'
import { landingAnchors, landingPrimaryButton } from '../../data/landingNav'
import kntuLogo from '../../assets/kntu-logo.svg'

/**
 * Public site header (roadmap 1.4).
 *
 * Phase 13 contract kept: the primary login/enter-app CTA stays in the
 * physical top-right corner at 360/768/1280 (RTL start), with branding and the
 * theme toggle at the physical left. Desktop keeps anchor navigation inline;
 * below `lg` the anchors move into a disclosure menu. The menu closes on link
 * click, outside click and Escape, and returns focus to its trigger.
 */
export default function LandingHeader({ currentUser, authedTarget }) {
  const [open, setOpen] = useState(false)
  const menuRef = useRef(null)
  const triggerRef = useRef(null)

  useEffect(() => {
    if (!open) return undefined

    const onKeyDown = (event) => {
      if (event.key !== 'Escape') return
      setOpen(false)
      triggerRef.current?.focus()
    }
    const onPointerDown = (event) => {
      if (menuRef.current?.contains(event.target)) return
      if (triggerRef.current?.contains(event.target)) return
      setOpen(false)
    }

    document.addEventListener('keydown', onKeyDown)
    document.addEventListener('pointerdown', onPointerDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.removeEventListener('pointerdown', onPointerDown)
    }
  }, [open])

  // Phase 13 test expects this exact copy when a session exists.
  const ctaLabel = currentUser ? 'ورود به پنل کاربری' : 'شروع گفتگو'
  const CtaIcon = currentUser ? ArrowRightOnRectangleIcon : ChatBubbleLeftRightIcon

  return (
    <header className="sticky top-0 z-40 w-full border-b border-borderSubtle bg-surface backdrop-blur-md transition-colors">
      <div className="mx-auto flex h-16 w-full max-w-7xl items-center justify-between gap-2 px-4 sm:h-20 sm:gap-3 sm:px-6 lg:px-8">
        {/* Physical RIGHT slot (RTL start): login / enter app */}
        <Link
          to={authedTarget}
          data-testid="landing-login-btn"
          className={`h-11 px-3 text-xs sm:px-4 sm:text-sm ${landingPrimaryButton}`}
        >
          <CtaIcon className="h-[18px] w-[18px]" aria-hidden="true" />
          <span>{ctaLabel}</span>
        </Link>

        {/* Center: desktop anchor navigation */}
        <nav aria-label="بخش‌های صفحه" className="hidden items-center gap-1 lg:flex">
          {landingAnchors.slice(0, 5).map((item) => (
            <a
              key={item.href}
              href={item.href}
              className="inline-flex h-11 items-center whitespace-nowrap rounded-lg px-3 text-sm font-medium text-subtle ui-hover-row"
            >
              {item.label}
            </a>
          ))}
        </nav>

        {/* Physical LEFT slot: brand, theme, mobile menu */}
        <div className="flex items-center gap-1">
          <Link to="/" className="flex min-h-11 min-w-11 items-center gap-2.5">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-borderSubtle bg-surfaceSubtle p-2 sm:h-12 sm:w-12">
              <img
                src={kntuLogo}
                alt="نشان دانشگاه صنعتی خواجه نصیرالدین طوسی"
                className="h-full w-full object-contain"
              />
            </span>
            <span className="hidden min-w-0 sm:block">
              <span className="block text-sm font-bold leading-snug text-primary lg:whitespace-nowrap">
                دانشگاه صنعتی خواجه نصیرالدین طوسی
              </span>
              <span className="hidden text-meta text-muted lg:block lg:whitespace-nowrap">
                سامانهٔ هوشمند پاسخگویی آموزشی
              </span>
            </span>
          </Link>

          <ThemeToggle />

          <button
            ref={triggerRef}
            type="button"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={open}
            aria-controls="landing-mobile-nav"
            aria-label={open ? 'بستن فهرست بخش‌ها' : 'بازکردن فهرست بخش‌ها'}
            className="flex h-11 w-11 items-center justify-center rounded-lg text-subtle ui-hover-icon ui-press lg:hidden"
          >
            {open ? (
              <XMarkIcon className="h-5 w-5" aria-hidden="true" />
            ) : (
              <Bars3Icon className="h-5 w-5" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {open && (
        <div
          ref={menuRef}
          id="landing-mobile-nav"
          className="absolute inset-x-0 top-full border-y border-borderSubtle bg-surface shadow-card animate-slideDown lg:hidden"
        >
          <nav aria-label="بخش‌های صفحه (موبایل)" className="mx-auto w-full max-w-7xl px-4 py-3 sm:px-6">
            <ul className="grid gap-0.5">
              {landingAnchors.map((item) => (
                <li key={item.href}>
                  <a
                    href={item.href}
                    onClick={() => setOpen(false)}
                    className="flex min-h-[44px] items-center rounded-lg px-3 text-body text-ink ui-hover-row"
                  >
                    {item.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      )}
    </header>
  )
}
