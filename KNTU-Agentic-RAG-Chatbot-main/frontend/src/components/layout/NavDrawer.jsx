import { useEffect, useRef } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { ArrowRightOnRectangleIcon } from '@heroicons/react/24/outline'
import { useAuth } from '../../context/AuthContext'
import { getNavFor } from '../../config/nav'
import Badge from '../ui/Badge'
import kntuLogo from '../../assets/kntu-logo.svg'
import { NAV_ICONS } from './navIcons'

// Primary navigation drawer on EVERY breakpoint (Phase 12.3).
// Slides in from the RTL start side (right), with overlay, Escape close,
// focus trap, and body-scroll lock. Menu items come from one config object.
export default function NavDrawer({ open, onClose, id = 'app-nav-drawer' }) {
  const { currentUser, logout } = useAuth()
  const navigate = useNavigate()
  const drawerRef = useRef(null)
  const prevFocusRef = useRef(null)
  const navItems = getNavFor(currentUser)

  const handleLogout = async () => {
    await logout()
    onClose?.()
    navigate('/')
  }

  // Escape close + scroll lock + focus management
  useEffect(() => {
    if (!open) return
    prevFocusRef.current = document.activeElement
    document.body.style.overflow = 'hidden'
    const onKey = (e) => {
      if (e.key === 'Escape') onClose?.()
      // Simple focus trap: keep Tab cycling inside the drawer
      if (e.key === 'Tab' && drawerRef.current) {
        const focusables = drawerRef.current.querySelectorAll(
          'a[href], button:not([disabled]), input, select, [tabindex]:not([tabindex="-1"])'
        )
        if (!focusables.length) return
        const first = focusables[0]
        const last = focusables[focusables.length - 1]
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault()
          last.focus()
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault()
          first.focus()
        }
      }
    }
    document.addEventListener('keydown', onKey)
    // Focus the drawer on open for keyboard users
    drawerRef.current?.focus()
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
      prevFocusRef.current?.focus?.()
    }
  }, [open, onClose])

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 bg-night-950/60 backdrop-blur-sm z-40 animate-fadeIn"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        ref={drawerRef}
        id={id}
        role="dialog"
        aria-modal="true"
        aria-label="منوی ناوبری اصلی"
        tabIndex={-1}
        aria-hidden={!open}
        className={`fixed top-0 right-0 h-screen w-72 max-w-[85vw] bg-kntu-navy dark:bg-night-900 border-l border-transparent dark:border-night-border flex flex-col z-50 transition-transform duration-250 outline-none ${
          open ? 'translate-x-0' : 'translate-x-full'
        }`}
      >
        {/* User identity at top */}
        <div className="flex items-center gap-3 px-4 py-5 border-b border-white/10">
          <img src={kntuLogo} alt="KNTU" className="h-10 w-10 flex-shrink-0" />
          <div className="min-w-0 flex-1">
            <p className="text-white font-bold text-sm leading-tight truncate">{currentUser?.name}</p>
            <p className="text-white/70 text-xs leading-tight mt-0.5">
              {currentUser?.role === 'admin' ? 'پنل مسئول آموزش' : 'پنل دانشجو'}
            </p>
          </div>
        </div>

        {/* Nav */}
        <nav aria-label="ناوبری اصلی" className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {navItems.map(({ to, label, icon, end }) => {
            const Icon = NAV_ICONS[icon] || NAV_ICONS.home
            return (
              <NavLink
                key={to}
                to={to}
                end={end || to === '/admin'}
                onClick={onClose}
                tabIndex={open ? 0 : -1}
                className={({ isActive }) =>
                  `flex min-h-11 items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium ${
                    isActive
                      ? 'bg-white/15 text-white shadow-sm'
                      : 'text-white/70 ui-hover-on-dark'
                  }`
                }
              >
                <Icon className="h-5 w-5 flex-shrink-0" />
                {label}
              </NavLink>
            )
          })}
        </nav>

        {/* Role + logout at bottom */}
        <div className="border-t border-white/10 px-4 py-4">
          <div className="flex items-center gap-2 mb-3">
            <div className="h-9 w-9 rounded-full bg-white/20 flex items-center justify-center text-white font-bold text-sm flex-shrink-0">
              {currentUser?.name?.[0]}
            </div>
            <div className="min-w-0">
              <p className="text-white text-sm font-medium truncate">{currentUser?.name}</p>
              <Badge value={currentUser?.role} />
            </div>
          </div>
          <button
            onClick={handleLogout}
            tabIndex={open ? 0 : -1}
            className="w-full flex min-h-11 items-center gap-2 px-3 py-2 rounded-lg text-white/70 ui-hover-on-dark text-sm"
          >
            <ArrowRightOnRectangleIcon className="h-5 w-5" />
            خروج از سیستم
          </button>
        </div>
      </aside>
    </>
  )
}
