import { useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import {
  ArrowRightOnRectangleIcon,
  ChevronDoubleRightIcon,
} from '@heroicons/react/24/outline'
import { useAuth } from '../../context/AuthContext'
import { getNavGroupsFor } from '../../config/nav'
import { NAV_ICONS } from './navIcons'
import kntuLogo from '../../assets/kntu-logo.svg'

const STORAGE_KEY = 'kntu_sidebar_collapsed'

function roleLabel(user) {
  if (user?.role !== 'admin') return 'دانشجو'
  return user?.admin_level === 'super' ? 'مدیر کل سامانه' : 'مسئول آموزش'
}

// Desktop navigation rail (roadmap 0.3). The mobile drawer stays in NavDrawer;
// this sidebar is only rendered at lg+ and can collapse to 72px. The state is
// persisted per browser so the layout doesn't jump on every reload.
export default function AppSidebar() {
  const { currentUser, logout } = useAuth()
  const navigate = useNavigate()
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem(STORAGE_KEY) === '1' } catch { return false }
  })

  const groups = getNavGroupsFor(currentUser)
  const home = currentUser?.role === 'admin' ? '/admin' : '/dashboard'

  const toggleCollapsed = () => {
    setCollapsed((value) => {
      const next = !value
      try { localStorage.setItem(STORAGE_KEY, next ? '1' : '0') } catch { /* ignore */ }
      return next
    })
  }

  const handleLogout = async () => {
    await logout()
    navigate('/')
  }

  return (
    <aside
      aria-label="ناوبری کناری"
      className={`app-sidebar hidden lg:flex sticky top-0 h-screen flex-shrink-0 flex-col bg-white dark:bg-night-900 border-l border-kntu-gray-200 dark:border-night-border transition-[width] duration-200 ${
        collapsed ? 'w-[72px]' : 'w-[260px]'
      }`}
    >
      {/* Brand */}
      <div className={`h-16 flex items-center border-b border-kntu-gray-200 dark:border-night-border ${collapsed ? 'justify-center px-2' : 'gap-3 px-4'}`}>
        <Link to={home} className="flex min-h-11 items-center gap-3 min-w-0" title="خانه">
          <img src={kntuLogo} alt="KNTU" className="h-9 w-9 flex-shrink-0" />
          {!collapsed && (
            <span className="min-w-0">
              <span className="block text-xs font-bold text-kntu-navy dark:text-night-text truncate leading-tight">
                دانشگاه صنعتی خواجه نصیرالدین طوسی
              </span>
              <span className="block text-xs text-kntu-gray-500 dark:text-night-muted truncate mt-0.5">
                سامانه پاسخگویی آموزشی
              </span>
            </span>
          )}
        </Link>
        {!collapsed && (
          <button
            type="button"
            onClick={toggleCollapsed}
            className="ms-auto inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-kntu-gray-500 dark:text-night-muted ui-hover-icon ui-press"
            aria-label="جمع‌کردن منوی کناری"
            title="جمع‌کردن منو"
          >
            <ChevronDoubleRightIcon className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Collapsed expand control */}
      {collapsed && (
        <button
          type="button"
          onClick={toggleCollapsed}
          className="mx-auto mt-2 inline-flex h-11 w-11 items-center justify-center rounded-lg text-kntu-gray-500 dark:text-night-muted ui-hover-icon ui-press"
          aria-label="بازکردن منوی کناری"
          title="بازکردن منو"
        >
          <ChevronDoubleRightIcon className="h-4 w-4 rotate-180" />
        </button>
      )}

      {/* Grouped navigation */}
      <nav aria-label="ناوبری اصلی" className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {groups.map((group) => (
          <div key={group.label}>
            {!collapsed && (
              <p className="px-2 mb-1.5 text-xs font-medium text-kntu-gray-500 dark:text-night-muted">
                {group.label}
              </p>
            )}
            <div className="space-y-1">
              {group.items.map((item) => {
                const Icon = NAV_ICONS[item.icon] || NAV_ICONS.home
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end || item.to === '/admin'}
                    title={collapsed ? item.label : undefined}
                    className={({ isActive }) =>
                      `flex min-h-11 items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium ${
                        collapsed ? 'justify-center px-0' : ''
                      } ${
                        isActive
                          ? 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight'
                          : 'text-kntu-gray-700 dark:text-night-muted ui-hover-row'
                      }`
                    }
                  >
                    <Icon className="h-5 w-5 flex-shrink-0" />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </NavLink>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      {/* User + logout */}
      <div className="border-t border-kntu-gray-200 dark:border-night-border p-3">
        <div className={`flex items-center gap-3 ${collapsed ? 'justify-center' : ''}`}>
          <div
            className="h-9 w-9 rounded-full bg-kntu-navy/10 dark:bg-kntu-navyLight/15 text-kntu-navy dark:text-kntu-navyLight flex items-center justify-center text-sm font-bold flex-shrink-0"
            aria-hidden="true"
          >
            {currentUser?.name?.[0]}
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-kntu-gray-900 dark:text-night-text truncate">
                {currentUser?.name}
              </p>
              <p className="text-xs text-kntu-gray-500 dark:text-night-muted truncate">
                {roleLabel(currentUser)}
              </p>
            </div>
          )}
          {!collapsed && (
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-kntu-gray-500 dark:text-night-muted ui-hover-danger ui-press"
              aria-label="خروج از سیستم"
              title="خروج"
            >
              <ArrowRightOnRectangleIcon className="h-4 w-4" />
            </button>
          )}
        </div>
        {collapsed && (
          <button
            type="button"
            onClick={handleLogout}
            className="mt-2 w-full flex min-h-11 items-center justify-center p-2 rounded-lg text-kntu-gray-500 dark:text-night-muted ui-hover-danger ui-press"
            aria-label="خروج از سیستم"
            title="خروج"
          >
            <ArrowRightOnRectangleIcon className="h-4 w-4" />
          </button>
        )}
      </div>
    </aside>
  )
}
