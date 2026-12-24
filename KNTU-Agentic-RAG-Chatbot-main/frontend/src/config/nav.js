// Single source of truth for role-based navigation.
// `*_NAV` stays flat for the mobile drawer; `*_NAV_GROUPS` is the grouped
// structure used by the desktop sidebar (roadmap 0.3).

export const STUDENT_NAV = [
  { to: '/dashboard', label: 'خانه', icon: 'home' },
  { to: '/chat', label: 'گفتگوی هوشمند', icon: 'chat' },
  { to: '/profile', label: 'پروفایل من', icon: 'user' },
]

export const ADMIN_NAV = [
  { to: '/admin', label: 'داشبورد و آمار', icon: 'home', end: true },
  // Admin-side chat workspace: officers and the supervisor can test the same
  // answering pipeline students use and see the effect of their changes.
  { to: '/admin/chat', label: 'گفتگوی آزمایشی', icon: 'chat' },
  { to: '/admin/calendar', label: 'تقویم آموزشی', icon: 'calendar' },
  { to: '/admin/documents', label: 'مدیریت اسناد', icon: 'doc' },
  { to: '/admin/dataset', label: 'پایگاه دانش', icon: 'book' },
  { to: '/admin/prompts', label: 'پرسش‌های متداول (FAQs)', icon: 'sparkles' },
  { to: '/admin/announcements', label: 'اطلاعیه‌های مهم', icon: 'megaphone' },
  // Regulation ingestion wizard (Phase 14.2)
  { to: '/officer/ingest', label: 'بارگذاری آیین‌نامه', icon: 'upload' },
  { to: '/admin/users', label: 'مدیریت کاربران', icon: 'users' },
  { to: '/admin/audit', label: 'گزارش فعالیت‌ها', icon: 'audit' },
  // RAG engine settings are technical (model names, chunking strategy, weights,
  // temperature) — only visible to the super-admin tier.
  { to: '/admin/settings', label: 'تنظیمات سامانه', icon: 'cog', requiresSuper: true },
  { to: '/admin/profile', label: 'حساب کاربری', icon: 'user' },
]

const byRoute = (items, route) => items.find((item) => item.to === route)

export const STUDENT_NAV_GROUPS = [
  { label: 'خانه', items: [byRoute(STUDENT_NAV, '/dashboard')] },
  { label: 'دانشجو', items: [byRoute(STUDENT_NAV, '/chat'), byRoute(STUDENT_NAV, '/profile')] },
]

export const ADMIN_NAV_GROUPS = [
  {
    label: 'خانه',
    items: [byRoute(ADMIN_NAV, '/admin'), byRoute(ADMIN_NAV, '/admin/chat')],
  },
  {
    label: 'دانش',
    items: [
      byRoute(ADMIN_NAV, '/admin/calendar'),
      byRoute(ADMIN_NAV, '/admin/documents'),
      byRoute(ADMIN_NAV, '/admin/dataset'),
      byRoute(ADMIN_NAV, '/officer/ingest'),
      byRoute(ADMIN_NAV, '/admin/prompts'),
    ],
  },
  { label: 'ارتباطات', items: [byRoute(ADMIN_NAV, '/admin/announcements')] },
  {
    label: 'سیستم',
    items: [
      byRoute(ADMIN_NAV, '/admin/users'),
      byRoute(ADMIN_NAV, '/admin/audit'),
      byRoute(ADMIN_NAV, '/admin/settings'),
      byRoute(ADMIN_NAV, '/admin/profile'),
    ],
  },
]

export function getNavFor(user) {
  if (user?.role === 'admin') {
    const isSuper = user?.admin_level === 'super'
    return ADMIN_NAV.filter((item) => !item.requiresSuper || isSuper)
  }
  return STUDENT_NAV
}

export function getNavGroupsFor(user) {
  const isSuper = user?.role === 'admin' && user?.admin_level === 'super'
  const groups = user?.role === 'admin' ? ADMIN_NAV_GROUPS : STUDENT_NAV_GROUPS
  return groups
    .map((group) => ({
      ...group,
      items: group.items.filter(Boolean).filter((item) => !item.requiresSuper || isSuper),
    }))
    .filter((group) => group.items.length > 0)
}
