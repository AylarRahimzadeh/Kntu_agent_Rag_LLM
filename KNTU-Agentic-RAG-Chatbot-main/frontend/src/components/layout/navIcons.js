import {
  HomeIcon,
  ChatBubbleLeftRightIcon,
  DocumentTextIcon,
  UserCircleIcon,
  Cog6ToothIcon,
  UsersIcon,
  ArrowUpTrayIcon,
  SparklesIcon,
  MegaphoneIcon,
  CalendarDaysIcon,
  ClipboardDocumentListIcon,
  BookOpenIcon,
} from '@heroicons/react/24/outline'

// Shared icon map for the desktop sidebar and the mobile drawer.
// Keys match the `icon` field in config/nav.js.
export const NAV_ICONS = {
  home: HomeIcon,
  chat: ChatBubbleLeftRightIcon,
  doc: DocumentTextIcon,
  user: UserCircleIcon,
  cog: Cog6ToothIcon,
  users: UsersIcon,
  upload: ArrowUpTrayIcon,
  sparkles: SparklesIcon,
  megaphone: MegaphoneIcon,
  calendar: CalendarDaysIcon,
  audit: ClipboardDocumentListIcon,
  book: BookOpenIcon,
}
