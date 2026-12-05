import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRightOnRectangleIcon,
  Bars3Icon,
  ChatBubbleLeftRightIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import ThemeToggle from '../ui/ThemeToggle'
import { useAuth } from '../../context/AuthContext'
import { useTheme } from '../../context/ThemeContext'
import { landingAnchors } from '../../data/landingNav'
import kntuLogo from '../../assets/kntu-logo.svg'

/**
 * Preview header. Same information architecture and accessibility behaviour as
 * the live landing header (the primary CTA stays at the physical top-right and
 * keeps `data-testid="landing-login-btn"`), but the surface is transparent over
 * the hero in both themes — so the mesh and grid continue behind the header —
 * and turns to glass once the page scrolls.
 */
export default function PreviewHeader() {
  const { currentUser } = useAuth()
  const { isDark } = useTheme()
  const [open, setOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)
  const menuRef = useRef(null)
  const triggerRef = useRef(null)

  const authedTarget = currentUser
    ? currentUser.role === 'admin'
      ? '/admin'
      : '/chat'
    : '/login'
  const ctaLabel = currentUser ? 'ورود به پنل کاربری' : 'شروع گفتگو'
  const CtaIcon = currentUser ? ArrowRightOnRectangleIcon : ChatBubbleLeftRightIcon
  const solid = scrolled || open

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 18)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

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

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 w-full transition-[background-color,border-color,box-shadow,color] duration-300 ${
        solid
          ? 'border-b border-[rgba(15,35,61,0.09)] bg-white/[0.85] text-lp-ink shadow-[0_18px_44px_-34px_rgba(10,28,58,0.45)] backdrop-blur-xl dark:border-white/10 dark:bg-lp-dark/[0.85] dark:text-lp-dark-text'
          : `border-b border-transparent bg-transparent ${
              isDark ? 'text-white' : 'text-lp-ink'
            }`
      }`}
    >
      <div className="relative mx-auto flex h-16 w-full max-w-[1320px] items-center justify-between gap-2 px-4 sm:h-20 sm:gap-3 sm:px-6 lg:px-8">
        {/* Physical right (RTL start): the one primary action */}
        <Link
          to={authedTarget}
          data-testid="landing-login-btn"
          className={`inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-full px-3.5 text-[11.5px] font-semibold transition-all duration-200 active:scale-[0.985] sm:px-5 sm:text-[12.5px] ${
            solid
              ? 'h-11 bg-lp-navy text-white shadow-[0_14px_30px_-18px_rgba(27,58,107,0.9)] hover:bg-lp-navy2 dark:bg-lp-blue-50 dark:text-lp-ink-deep dark:hover:bg-white'
              : isDark
                ? 'lp-btn lp-btn-hero h-11'
                : 'h-11 bg-lp-navy text-white shadow-[0_14px_30px_-18px_rgba(27,58,107,0.9)] hover:bg-lp-navy2'
          }`}
          style={{ minHeight: 44 }}
        >
          <CtaIcon className="h-[17px] w-[17px]" aria-hidden="true" />
          <span>{ctaLabel}</span>
        </Link>

        {/* Center navigation */}
        <nav
          aria-label="بخش‌های صفحه"
          className="absolute left-1/2 top-1/2 hidden -translate-x-1/2 -translate-y-1/2 items-center gap-0.5 lg:flex"
        >
          {landingAnchors.slice(0, 5).map((item) => (
            <a
              key={item.href}
              href={item.href}
              className={`inline-flex h-10 items-center whitespace-nowrap rounded-full px-3 text-[13px] font-medium transition-colors ${
                solid
                  ? 'text-lp-nav-muted hover:bg-lp-ink/[0.05] hover:text-lp-ink dark:text-lp-dark-muted dark:hover:bg-white/[0.06] dark:hover:text-white'
                  : isDark
                    ? 'text-white/[0.65] hover:bg-white/[0.07] hover:text-white'
                    : 'text-lp-nav-muted hover:bg-lp-ink/[0.05] hover:text-lp-ink'
              }`}
            >
              {item.label}
            </a>
          ))}
        </nav>

        {/* Physical left: brand, theme, mobile trigger */}
        <div className="flex min-w-0 items-center gap-1">
          <Link to="/" className="flex min-h-11 min-w-11 items-center gap-2.5">
            <span
              className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border p-1.5 transition-colors sm:h-11 sm:w-11 ${
                solid
                  ? 'border-[rgba(15,35,61,0.09)] bg-lp-surface dark:border-white/10 dark:bg-white/[0.06]'
                  : isDark
                    ? 'border-white/[0.15] bg-white/[0.06] backdrop-blur-md'
                    : 'border-[rgba(15,35,61,0.12)] bg-white/45 backdrop-blur-md'
              }`}
            >
              <img
                src={kntuLogo}
                alt="نشان دانشگاه صنعتی خواجه نصیرالدین طوسی"
                className="h-full w-full object-contain"
              />
            </span>

            <span className="hidden min-w-0 sm:block">
              <span
                className={`block text-[12px] font-bold leading-snug lg:whitespace-nowrap ${
                  solid
                    ? 'text-lp-navy dark:text-lp-blue-100'
                    : isDark
                      ? 'text-white'
                      : 'text-lp-navy'
                }`}
              >
                خواجه نصیرالدین طوسی
              </span>
              <span
                className={`mt-0.5 flex items-center gap-1.5 text-[10px] lg:whitespace-nowrap ${
                  solid ? 'text-lp-gray2' : isDark ? 'text-white/[0.45]' : 'text-lp-gray'
                }`}
              >
                <span className="lp-latin text-[9px] font-semibold tracking-[0.06em]">NOTUS</span>
                <span className="h-0.5 w-0.5 rounded-full bg-current" />
                پاسخگویی آموزشی
              </span>
            </span>
          </Link>

          <ThemeToggle className={!solid && isDark ? '!text-white/70 hover:!text-white' : ''} />

          <button
            ref={triggerRef}
            type="button"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={open}
            aria-controls="lp-mobile-nav"
            aria-label={open ? 'بستن فهرست بخش‌ها' : 'بازکردن فهرست بخش‌ها'}
            className={`flex h-11 w-11 items-center justify-center rounded-full transition-colors lg:hidden ${
              solid
                ? 'text-lp-gray hover:bg-lp-ink/[0.05] dark:text-lp-dark-muted dark:hover:bg-white/[0.06]'
                : isDark
                  ? 'text-white/75 hover:bg-white/[0.07]'
                  : 'text-lp-nav-muted hover:bg-lp-ink/[0.05]'
            }`}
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
          id="lp-mobile-nav"
          className="absolute inset-x-0 top-full border-y border-[rgba(15,35,61,0.09)] bg-white shadow-[0_24px_50px_-30px_rgba(10,28,58,0.4)] dark:border-white/10 dark:bg-lp-dark lg:hidden"
        >
          <nav aria-label="بخش‌های صفحه (موبایل)" className="mx-auto w-full max-w-[1320px] px-4 py-3 sm:px-6">
            <ul className="grid gap-0.5">
              {landingAnchors.map((item) => (
                <li key={item.href}>
                  <a
                    href={item.href}
                    onClick={() => setOpen(false)}
                    className="flex min-h-[46px] items-center rounded-xl px-3 text-[13.5px] text-lp-ink transition-colors hover:bg-lp-ink/[0.05] dark:text-lp-dark-text dark:hover:bg-white/[0.06]"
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
