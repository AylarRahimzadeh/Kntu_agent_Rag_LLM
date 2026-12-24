import {
  ArrowRightOnRectangleIcon,
  ArrowUpTrayIcon,
  ChatBubbleLeftRightIcon,
  DocumentTextIcon,
  MegaphoneIcon,
  MoonIcon,
  QuestionMarkCircleIcon,
  RocketLaunchIcon,
  SunIcon,
  UserCircleIcon,
  UsersIcon,
} from '@heroicons/react/24/outline'
import { getNavFor } from '../config/nav'
import { NAV_ICONS } from '../components/layout/navIcons'
import { STATUS_META, getAnnouncementStatus } from './announcements'

// Roadmap 4.1 — shared command catalog. Navigation entries come exclusively
// from config/nav.js so the palette can never drift from the sidebar/drawer.
// Actions are role-gated here; the palette only renders what the user may run.
// Roadmap 4.2 adds entity groups to the same flat list; the palette stays one
// combobox/listbox and students never receive entity groups.
export const COMMAND_GROUP_NAV = 'ناوبری'
export const COMMAND_GROUP_ACTIONS = 'اکشن‌ها'
export const COMMAND_GROUP_DOCUMENTS = 'اسناد'
export const COMMAND_GROUP_USERS = 'کاربران'
export const COMMAND_GROUP_FAQS = 'پرسش‌های متداول'
export const COMMAND_GROUP_ANNOUNCEMENTS = 'اطلاعیه‌ها'

export const COMMAND_GROUP_ORDER = [
  COMMAND_GROUP_NAV,
  COMMAND_GROUP_ACTIONS,
  COMMAND_GROUP_DOCUMENTS,
  COMMAND_GROUP_USERS,
  COMMAND_GROUP_FAQS,
  COMMAND_GROUP_ANNOUNCEMENTS,
]

// Persian/Arabic search normalization: Arabic yeh/kaf → Persian, strip
// zero-width joiners/marks, collapse whitespace and lower-case.
export function normalizeCommandText(value) {
  return String(value ?? '')
    .replace(/[\u064A\u0649]/g, 'ی')
    .replace(/\u0643/g, 'ک')
    .replace(/[\u200C\u200D\u200E\u200F\uFEFF]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase()
}

function navCommandId(to) {
  const slug = String(to ?? '')
    .replace(/^\/+/, '')
    .replace(/[^a-zA-Z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
  return `nav-${slug || 'home'}`
}

function navCommands(user, navigate) {
  return getNavFor(user).map((item) => ({
    id: navCommandId(item.to),
    group: COMMAND_GROUP_NAV,
    label: item.label,
    // The route itself is searchable metadata; labels stay exactly as nav.js.
    keywords: [item.to],
    icon: NAV_ICONS[item.icon],
    run: () => navigate(item.to),
  }))
}

function actionCommands({ user, navigate, startNewSession, toggleTheme, logout, isDark }) {
  if (user?.role === 'admin') {
    return [
      {
        id: 'action-admin-new-chat',
        group: COMMAND_GROUP_ACTIONS,
        label: 'گفتگوی آزمایشی جدید',
        keywords: ['چت', 'گفتگو', 'آزمایش', 'تست', 'دستیار'],
        icon: ChatBubbleLeftRightIcon,
        run: () => {
          startNewSession?.()
          navigate('/admin/chat')
        },
      },
      {
        id: 'action-ingest-wizard',
        group: COMMAND_GROUP_ACTIONS,
        label: 'شروع بارگذاری آیین‌نامه',
        keywords: ['ویزارد', 'بارگذاری', 'آپلود', 'آیین نامه', 'آیین‌نامه'],
        icon: RocketLaunchIcon,
        run: () => navigate('/officer/ingest/wizard'),
      },
      {
        id: 'action-quick-upload',
        group: COMMAND_GROUP_ACTIONS,
        label: 'بارگذاری سریع سند',
        keywords: ['آپلود', 'بارگذاری', 'سند', 'فایل'],
        icon: ArrowUpTrayIcon,
        run: () => navigate('/admin/documents?upload=1'),
      },
      {
        id: 'action-theme',
        group: COMMAND_GROUP_ACTIONS,
        label: 'تغییر پوسته',
        keywords: ['تم', 'پوسته', 'روشن', 'تاریک', 'دارک'],
        icon: isDark ? SunIcon : MoonIcon,
        run: () => toggleTheme?.(),
      },
      {
        id: 'action-logout',
        group: COMMAND_GROUP_ACTIONS,
        label: 'خروج',
        keywords: ['خروج', 'بیرون', 'پایان نشست'],
        icon: ArrowRightOnRectangleIcon,
        run: () => logout?.(),
      },
    ]
  }

  return [
    {
      id: 'action-new-chat',
      group: COMMAND_GROUP_ACTIONS,
      label: 'چت جدید',
      keywords: ['گفتگو', 'چت', 'شروع', 'پرسش', 'سوال'],
      icon: ChatBubbleLeftRightIcon,
      run: () => {
        startNewSession?.()
        navigate('/chat')
      },
    },
    {
      id: 'action-profile',
      group: COMMAND_GROUP_ACTIONS,
      label: 'پروفایل',
      keywords: ['حساب', 'مشخصات', 'پروفایل من'],
      icon: UserCircleIcon,
      run: () => navigate('/profile'),
    },
    {
      id: 'action-theme',
      group: COMMAND_GROUP_ACTIONS,
      label: 'تغییر پوسته',
      keywords: ['تم', 'پوسته', 'روشن', 'تاریک', 'دارک'],
      icon: isDark ? SunIcon : MoonIcon,
      run: () => toggleTheme?.(),
    },
  ]
}

export function buildCommands({ user, navigate, startNewSession, toggleTheme, logout, isDark = false }) {
  return [
    ...navCommands(user, navigate),
    ...actionCommands({ user, navigate, startNewSession, toggleTheme, logout, isDark }),
  ]
}

// Every whitespace-separated token must appear in the label + keywords.
export function filterCommands(commands, query) {
  const tokens = normalizeCommandText(query).split(' ').filter(Boolean)
  if (tokens.length === 0) return commands
  return commands.filter((command) => {
    const haystack = normalizeCommandText(
      [command.label, ...(command.keywords || [])].join(' ')
    )
    return tokens.every((token) => haystack.includes(token))
  })
}

export function groupCommands(commands) {
  return COMMAND_GROUP_ORDER.map((label) => ({
    label,
    items: commands.filter((command) => command.group === label),
  })).filter((group) => group.items.length > 0)
}

// Roadmap 4.2 — entity results are command-shaped so the palette keeps one
// flat, keyboard-navigable list. Labels come from real endpoint fields only.
const FA_DIGITS = '۰۱۲۳۴۵۶۷۸۹'

function faDigits(value) {
  return String(value ?? '').replace(/\d/g, (digit) => FA_DIGITS[Number(digit)])
}

function withSearchParam(path, key, value) {
  const search = String(value ?? '').trim()
  if (!search) return path
  return `${path}?${new URLSearchParams({ [key]: search }).toString()}`
}

function documentMeta(document) {
  const parts = []
  if (document.regulation_year) parts.push(`سال ${faDigits(document.regulation_year)}`)
  if (document.file_type) parts.push(String(document.file_type).toUpperCase())
  return parts.join(' · ') || 'سند'
}

function userMeta(user) {
  const role =
    user.role === 'admin'
      ? user.admin_level === 'super'
        ? 'مدیر کل سامانه'
        : 'مسئول دانشکده'
      : 'دانشجو'
  return [role, user.faculty].filter(Boolean).join(' · ')
}

function faqMeta(faq) {
  if (faq.category) return faq.category
  return faq.is_active === false ? 'غیرفعال' : 'پرسش متداول'
}

function announcementMeta(item) {
  const status = getAnnouncementStatus(item)
  return STATUS_META[status]?.label || 'اطلاعیه'
}

export function buildEntityCommands({
  documents = [],
  users = [],
  faqs = [],
  announcements = [],
  navigate,
} = {}) {
  const run = (path) => () => navigate?.(path)

  const documentItems = documents.map((document) => {
    const title = document.original_name || document.regulation_title || document.filename || `سند ${document.id}`
    return {
      id: `entity-document-${document.id}`,
      group: COMMAND_GROUP_DOCUMENTS,
      label: title,
      meta: documentMeta(document),
      entityType: 'document',
      testId: `global-search-item-document-${document.id}`,
      icon: DocumentTextIcon,
      run: run(withSearchParam('/admin/documents', 'search', title)),
    }
  })

  const userItems = users.map((user) => ({
    id: `entity-user-${user.username}`,
    group: COMMAND_GROUP_USERS,
    label: user.name || user.username,
    meta: userMeta(user),
    entityType: 'user',
    testId: `global-search-item-user-${user.username}`,
    icon: UsersIcon,
    run: run(withSearchParam('/admin/users', 'q', user.username)),
  }))

  const faqItems = faqs.map((faq) => ({
    id: `entity-faq-${faq.id}`,
    group: COMMAND_GROUP_FAQS,
    label: faq.prompt_text || `پرسش ${faq.id}`,
    meta: faqMeta(faq),
    entityType: 'faq',
    testId: `global-search-item-faq-${faq.id}`,
    icon: QuestionMarkCircleIcon,
    run: run(withSearchParam('/admin/prompts', 'q', faq.prompt_text)),
  }))

  const announcementItems = announcements.map((item) => ({
    id: `entity-announcement-${item.id}`,
    group: COMMAND_GROUP_ANNOUNCEMENTS,
    label: item.title || `اطلاعیه ${item.id}`,
    meta: announcementMeta(item),
    entityType: 'announcement',
    testId: `global-search-item-announcement-${item.id}`,
    icon: MegaphoneIcon,
    // /admin/announcements has no URL filter parameter yet; do not invent one.
    run: run('/admin/announcements'),
  }))

  return [...documentItems, ...userItems, ...faqItems, ...announcementItems]
}
