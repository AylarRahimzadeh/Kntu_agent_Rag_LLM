import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  HomeIcon,
  DocumentTextIcon,
  SparklesIcon,
  CheckCircleIcon,
  CheckIcon,
  ExclamationTriangleIcon,
  PlusIcon,
  PencilSquareIcon,
  TrashIcon,
  ArrowDownTrayIcon,
  MagnifyingGlassIcon,
  UserPlusIcon,
  InboxIcon,
  SunIcon,
  MoonIcon,
  SwatchIcon,
  CubeIcon,
  ArrowsRightLeftIcon,
  Squares2X2Icon,
  XMarkIcon,
  ClipboardDocumentCheckIcon,
  CodeBracketIcon,
  TableCellsIcon,
  BellAlertIcon,
  WindowIcon,
} from '@heroicons/react/24/outline'
import Button from '../../components/ui/Button'
import MotionCard from '../../components/ui/MotionCard'
import Badge from '../../components/ui/Badge'
import Stepper from '../../components/ui/Stepper'
import { SkeletonCard, SkeletonText, SkeletonTable, SkeletonChat } from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import Toggle from '../../components/ui/Toggle'
import Slider from '../../components/ui/Slider'
import Tooltip from '../../components/ui/Tooltip'
import DropdownMenu from '../../components/ui/DropdownMenu'
import Modal from '../../components/ui/Modal'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import { Field, Input, Textarea, Select } from '../../components/ui/Field'
import Table, { THead, TBody, TR, TH, TD, TableEmpty } from '../../components/ui/Table'
import { Tabs, SegmentedControl } from '../../components/ui/Tabs'
import useUrlTab from '../../hooks/useUrlTab'
import { useToast } from '../../context/ToastContext'
import { useTheme } from '../../context/ThemeContext'
import Num from '../../components/ui/Num'
import IconButton from '../../components/ui/IconButton'
import SkipLink from '../../components/layout/SkipLink'
import BarChart from '../../components/ui/BarChart'
import LineChart from '../../components/ui/LineChart'
import DonutChart from '../../components/ui/DonutChart'
import Sparkline from '../../components/ui/Sparkline'
import Markdown from '../../components/ui/Markdown'
import { MOTION } from '../../design/motion'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'

// Living styleguide (roadmap 0.6). This page is the single reference for
// «how a new screen should look». It is dev-only, not linked from the nav.
// Rule: if a pattern is not here, add it here before using it in a page.

const SECTIONS = [
  { id: 'start', label: 'شروع سریع', group: 'مبانی', icon: SparklesIcon },
  { id: 'typography', label: 'تایپوگرافی و مقیاس', group: 'مبانی', icon: DocumentTextIcon },
  { id: 'color', label: 'رنگ و معنا', group: 'مبانی', icon: SwatchIcon },
  { id: 'space', label: 'فاصله، شعاع، سایه', group: 'مبانی', icon: CubeIcon },
  { id: 'hover', label: 'زبان تعاملی (Hover)', group: 'مبانی', icon: Squares2X2Icon },
  { id: 'motion', label: 'حرکت و دسترس‌پذیری', group: 'مبانی', icon: SparklesIcon },
  { id: 'buttons', label: 'دکمه‌ها', group: 'کامپوننت‌ها', icon: PlusIcon },
  { id: 'forms', label: 'فرم‌ها', group: 'کامپوننت‌ها', icon: PencilSquareIcon },
  { id: 'table', label: 'جدول', group: 'کامپوننت‌ها', icon: TableCellsIcon },
  { id: 'feedback', label: 'نشان، تول‌تیپ، منو', group: 'کامپوننت‌ها', icon: BellAlertIcon },
  { id: 'modal', label: 'مودال و تأیید', group: 'کامپوننت‌ها', icon: WindowIcon },
  { id: 'toast', label: 'اعلان‌ها (Toast)', group: 'کامپوننت‌ها', icon: BellAlertIcon },
  { id: 'navigation', label: 'تب، بخش‌بندی، گام‌شمار', group: 'کامپوننت‌ها', icon: Squares2X2Icon },
  { id: 'states', label: 'چهار حالت لیست و فرم', group: 'حالت‌ها', icon: ClipboardDocumentCheckIcon },
  { id: 'charts', label: 'نمودارها', group: 'حالت‌ها', icon: TableCellsIcon },
  { id: 'rtl', label: 'RTL و اعداد', group: 'زبان و حالت', icon: ArrowsRightLeftIcon },
  { id: 'dark', label: 'دارک‌مود', group: 'زبان و حالت', icon: MoonIcon },
  { id: 'usage', label: 'کدام کامپوننت، کجا؟', group: 'مرجع', icon: Squares2X2Icon },
  { id: 'recipe', label: 'دستور ساخت صفحهٔ جدید', group: 'مرجع', icon: CodeBracketIcon },
]

const GROUP_ORDER = ['مبانی', 'کامپوننت‌ها', 'حالت‌ها', 'زبان و حالت', 'مرجع']

const SWATCHES = [
  { name: 'primary (text)', var: '--color-primary', light: '#1b3a6b', dark: '#7fb3e8' },
  { name: 'primary (solid)', var: '--color-primary-solid', light: '#1b3a6b', dark: '#1b3a6b' },
  { name: 'accent (teal)', var: '--color-accent', light: '#0e7c86', dark: '#5eead4' },
  { name: 'surface', var: '--color-surface', light: '#ffffff', dark: '#13213a' },
  { name: 'surface-subtle', var: '--color-surface-subtle', light: '#f4f6f9', dark: '#0f1a2e' },
  { name: 'page', var: '--color-page', light: '#f6f8fb', dark: '#0a1120' },
  { name: 'border', var: '--color-border', light: '#dee2e6', dark: '#293b5c' },
  { name: 'border-subtle', var: '--color-border-subtle', light: '#e5eaf1', dark: '#22324f' },
  { name: 'text', var: '--color-text', light: '#2c3e50', dark: '#e2e8f0' },
  { name: 'text-subtle', var: '--color-text-subtle', light: '#4a5568', dark: '#cbd5e1' },
  { name: 'text-muted', var: '--color-text-muted', light: '#667085', dark: '#94a3b8' },
  { name: 'hover surface', var: '--hover-surface', light: '#f1f4f9', dark: '#182742' },
  { name: 'success', var: '--color-success', light: '#5a9a2e', dark: '#7fbf4d' },
  { name: 'warning', var: '--color-warning', light: '#e07820', dark: '#f0974d' },
  { name: 'info', var: '--color-info', light: '#0e7c86', dark: '#5eead4' },
  { name: 'danger', var: '--color-danger', light: '#dc2626', dark: '#f87171' },
]

const SEMANTIC_RULES = [
  ['primary', 'ناوبری، لینک فعال، تنها CTA اصلی صفحه', 'برای متن بلند یا تأکید تزئینی'],
  ['accent (teal)', 'استناد، شمارهٔ ماده، لینک، نشان AI', 'دکمهٔ اصلی یا پس‌زمینهٔ بزرگ'],
  ['success', 'ایندکس‌شده، ذخیرهٔ موفق، تأیید', 'پیام عمومی یا دکمه'],
  ['warning', 'در انتظار، هشدار قابل‌رفع، مهلت نزدیک', 'خطای واقعی یا موفقیت'],
  ['danger', 'خطا، حذف، عملیات بازگشت‌ناپذیر', 'هشدار ملایم یا وضعیت خنثی'],
  ['muted', 'متادیتا، توضیح، برچسب جدول', 'متن خواندنی اصلی'],
]

const TYPE_SCALE = [
  ['text-page-title', '۲۶px', '۱.۴', '۷۰۰', 'عنوان صفحه — فقط یک H1 در هر صفحه'],
  ['text-section', '۱۸px', '۱.۶', '۶۰۰', 'عنوان بخش یا تیتر مودال'],
  ['text-body', '۱۵px', '۱.۸۵', '۴۰۰', 'متن خواندنی اصلی'],
  ['text-chat', '۱۵px', '۱.۹۵', '۴۰۰', 'پاسخ دستیار و حباب‌های چت'],
  ['text-sm', '۱۴px', '۱.۵', '۴۰۰/۵۰۰', 'کنترل‌ها، برچسب فیلد، ردیف جدول'],
  ['text-meta', '۱۲px', '۱.۶', '۴۰۰', 'متادیتا، تاریخ، شمارنده، توضیح کوچک'],
]

const SPACING = [
  [1, 4, 'فاصلهٔ آیکون و متن'],
  [2, 8, 'فاصلهٔ داخلی چیپ و دکمه'],
  [3, 12, 'فاصلهٔ بین فیلدها و آیتم‌ها'],
  [4, 16, 'پدینگ کارت در موبایل'],
  [6, 24, 'پدینگ کارت و فاصلهٔ بخش‌ها'],
  [8, 32, 'فاصلهٔ بین بخش‌های صفحه'],
  [12, 48, 'فاصلهٔ بالای بخش‌های بزرگ'],
]

const RADII = [
  ['rounded-lg', '۸px', 'دکمه، ورودی، آیتم منو'],
  ['rounded-xl', '۱۲px', 'کارت، مودال، جدول'],
  ['rounded-2xl', '۱۶px', 'بلوک آیکون EmptyState'],
  ['rounded-full', 'کامل', 'نشان، سوییچ، نقطهٔ وضعیت'],
]

const TABLE_ROWS = [
  { id: 1, name: 'آیین‌نامه آموزشی کارشناسی', status: 'indexed', year: '۱۴۰۳', type: 'آیین‌نامه' },
  { id: 2, name: 'شیوه‌نامهٔ حذف و اضافه', status: 'pending', year: '۱۴۰۲', type: 'شیوه‌نامه' },
  { id: 3, name: 'دستورالعمل مهمانی و انتقال', status: 'error', year: '۱۴۰۱', type: 'دستورالعمل' },
]

const USAGE_ROWS = [
  ['دکمهٔ عملیات', 'Button', 'components/ui/Button.jsx', 'در هر نما فقط یک CTA اصلی؛ برای فرم submit صریح بدهید.'],
  ['دکمهٔ فقط-آیکون', 'IconButton', 'components/ui/IconButton.jsx', 'aria-label اجباری؛ همان متن Tooltip.'],
  ['فیلد فرم', 'Field + Input/Select/Textarea', 'components/ui/Field.jsx', 'هرگز placeholder به‌جای label؛ خطا زیر همان فیلد.'],
  ['سوییچ روشن/خاموش', 'Toggle', 'components/ui/Toggle.jsx', 'label یا ariaLabel بدهید؛ برای تنظیمات فوری.'],
  ['بازهٔ عددی', 'Slider', 'components/ui/Slider.jsx', 'مقدار قابل‌مشاهده + label؛ در تنظیمات پیشرفته.'],
  ['تأیید عملیات خطرناک', 'ConfirmDialog + confirmPhrase', 'components/ui/ConfirmDialog.jsx', 'حذف دسته‌جمعی همیشه تایپ تأیید.'],
  ['مودال فرم', 'Modal', 'components/ui/Modal.jsx', 'تنها پیاده‌سازی مجاز؛ فوکوس‌ترپ و ESC داخلی است.'],
  ['اکشن‌های ردیف', 'DropdownMenu', 'components/ui/DropdownMenu.jsx', 'به‌جای چند آیکون فشرده؛ آیتم خطرناک آخر و جدا.'],
  ['جدول داده', 'Table + TD label', 'components/ui/Table.jsx', 'mobileCards روشن باشد؛ هر TD برچسب بگیرد.'],
  ['جدول بدون داده', 'TableEmpty', 'components/ui/Table.jsx', 'همیشه یک CTA یا راه خروج از حالت خالی.'],
  ['فهرست خالی', 'EmptyState', 'components/ui/EmptyState.jsx', 'آیکون + عنوان + توضیح + یک اقدام.'],
  ['بارگذاری محتوا', 'SkeletonTable/Chat/Card', 'components/ui/Skeleton.jsx', 'هم‌شکل محتوای واقعی؛ نه Spinner تمام‌صفحه.'],
  ['بازخورد کوتاه', 'Toast', 'context/ToastContext.jsx', 'خطای پایدار را inline نشان دهید، نه Toast.'],
  ['وضعیت و نقش', 'Badge', 'components/ui/Badge.jsx', 'variant معنایی + dot در جدول‌های متراکم.'],
  ['توضیح کوتاه کنترل', 'Tooltip', 'components/ui/Tooltip.jsx', 'فقط برای آیکون یا عنوان کوتاه؛ محتوای ضروری نه.'],
  ['ناوبری بخش‌ها', 'Tabs + useUrlTab', 'components/ui/Tabs.jsx', 'انتخاب تب در URL بماند.'],
  ['فیلتر فشرده', 'SegmentedControl', 'components/ui/Tabs.jsx', '۲ تا ۴ گزینه؛ برای فیلترهای بیشتر Select.'],
  ['کارت محتوا', 'Card', 'components/ui/Card.jsx', 'فقط کارت کلیک‌پذیر hover/lift بگیرد.'],
  ['گام‌های فرایند', 'Stepper', 'components/ui/Stepper.jsx', 'وضعیت را از دادهٔ job بخوانید، نه state محلی.'],
  ['عدد، تاریخ، شناسه', 'Num', 'components/ui/Num.jsx', 'تاریخ/شمارنده فارسی؛ ID/ایمیل لاتین.'],
  ['پاسخ Markdown', 'Markdown', 'components/ui/Markdown.jsx', 'استناد عددی با onCitation قابل‌کلیک شود.'],
  ['نمودار', 'BarChart / LineChart / DonutChart / Sparkline', 'components/ui/', 'محور RTL، legend، و جدول جایگزین برای a11y.'],
  ['پوستهٔ صفحه', 'AppLayout + PageHeader + ContentContainer', 'components/layout/', 'TopBar را داخل صفحه رندر نکنید.'],
  ['پرش به محتوا', 'SkipLink + main#main', 'components/layout/SkipLink.jsx', 'در هر پوستهٔ تمام‌صفحه لازم است.'],
]

const BAR_DATA = [
  { label: 'فروردین', value: 12 },
  { label: 'اردیبهشت', value: 19 },
  { label: 'خرداد', value: 14 },
  { label: 'تیر', value: 23 },
  { label: 'مرداد', value: 18 },
]

const LINE_DATA = [
  { label: 'شنبه', value: 8 },
  { label: 'یکشنبه', value: 15 },
  { label: 'دوشنبه', value: 11 },
  { label: 'سه‌شنبه', value: 22 },
  { label: 'چهارشنبه', value: 17 },
  { label: 'پنجشنبه', value: 9 },
]

const DONUT_DATA = [
  { label: 'ایندکس‌شده', value: 64, color: '#1B3A6B' },
  { label: 'در انتظار', value: 14, color: '#E07820' },
  { label: 'خطا', value: 6, color: '#DC2626' },
]

function Code({ children, className = '' }) {
  return (
    <code
      dir="ltr"
      className={`inline-block rounded-md bg-surfaceMuted px-1.5 py-0.5 align-middle font-mono text-xs text-ink ${className}`}
    >
      {children}
    </code>
  )
}

function Kbd({ children }) {
  return (
    <kbd className="inline-flex min-w-[1.5rem] items-center justify-center rounded-md border border-border bg-surface px-1.5 py-0.5 font-mono text-xs text-ink">
      {children}
    </kbd>
  )
}

function Section({ id, title, description, tag, children }) {
  return (
    <section
      id={id}
      data-sg-section
      aria-labelledby={`${id}-title`}
      className="scroll-mt-24 rounded-xl border border-borderSubtle bg-surface p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id={`${id}-title`} className="text-section text-ink">
            {title}
          </h2>
          {description && (
            <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted">{description}</p>
          )}
        </div>
        {tag && <Badge variant="neutral">{tag}</Badge>}
      </div>
      <div className="mt-5">{children}</div>
    </section>
  )
}

function Sub({ children, hint }) {
  return (
    <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
      <h3 className="text-sm font-semibold text-ink">{children}</h3>
      {hint && <span className="text-meta text-muted">{hint}</span>}
    </div>
  )
}

function Rules({ items, className = '' }) {
  return (
    <ul className={`grid gap-2 sm:grid-cols-2 ${className}`}>
      {items.map((item) => (
        <li key={item} className="flex items-start gap-2 text-sm leading-relaxed text-subtle">
          <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-hidden="true" />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  )
}

function Dont({ items }) {
  return (
    <ul className="grid gap-2 sm:grid-cols-2">
      {items.map((item) => (
        <li key={item} className="flex items-start gap-2 text-sm leading-relaxed text-subtle">
          <XMarkIcon className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  )
}

function StatePanel({ label, tone = 'neutral', children }) {
  return (
    <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-3">
      <p className="mb-2 flex items-center gap-1.5 text-meta font-medium text-muted">
        <span
          className={`h-2 w-2 rounded-full ${
            tone === 'success' ? 'bg-success' : tone === 'danger' ? 'bg-danger' : tone === 'warning' ? 'bg-warning' : 'bg-muted'
          }`}
          aria-hidden="true"
        />
        {label}
      </p>
      {children}
    </div>
  )
}

export default function StyleguidePage() {
  const toast = useToast()
  const { theme, toggleTheme } = useTheme()
  const reduceMotion = usePrefersReducedMotion()
  const [toggled, setToggled] = useState(true)
  const [modalOpen, setModalOpen] = useState(false)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [confirmPhraseOpen, setConfirmPhraseOpen] = useState(false)
  const [fullName, setFullName] = useState('')
  const [note, setNote] = useState('')
  const [year, setYear] = useState('1403')
  const [volume, setVolume] = useState(35)
  const [tab, setTab] = useUrlTab('tab', 'overview')
  const [segment, setSegment] = useState('all')
  const [active, setActive] = useState(SECTIONS[0].id)
  const [viewport, setViewport] = useState(() => (typeof window === 'undefined' ? 1280 : window.innerWidth))
  const [fontReady, setFontReady] = useState(false)

  useEffect(() => {
    let ticking = false
    const onScroll = () => {
      if (ticking) return
      ticking = true
      requestAnimationFrame(() => {
        ticking = false
        let current = SECTIONS[0].id
        for (const item of SECTIONS) {
          const node = document.getElementById(item.id)
          if (node && node.getBoundingClientRect().top <= 140) current = item.id
        }
        setActive(current)
      })
    }
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    const onResize = () => setViewport(window.innerWidth)
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  useEffect(() => {
    let cancelled = false
    if (document.fonts?.ready) {
      document.fonts.ready.then(() => {
        if (!cancelled) setFontReady(document.fonts.check('16px Vazirmatn'))
      })
    }
    return () => {
      cancelled = true
    }
  }, [])

  const groups = GROUP_ORDER.map((title) => ({
    title,
    items: SECTIONS.filter((item) => item.group === title),
  })).filter((group) => group.items.length > 0)

  return (
    <div className="min-h-screen bg-page">
      <SkipLink />
      <main
        id="main"
        tabIndex={-1}
        className="mx-auto w-full max-w-[1440px] px-4 py-6 focus:outline-none sm:px-6 lg:px-8"
      >
        <header id="top" className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-page-title text-ink">راهنمای سبک زنده</h1>
              <Badge variant="info">dev only</Badge>
              <Badge variant="neutral">نسخهٔ ۱.۰</Badge>
            </div>
            <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted">
              منبع حقیقت ظاهر محصول: مقیاس تایپوگرافی، توکن رنگ، زبان تعاملی و همهٔ کامپوننت‌های پایه
              در همهٔ حالت‌ها. هر صفحهٔ جدید فقط با نگاه به همین صفحه ساخته می‌شود.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" icon={theme === 'dark' ? SunIcon : MoonIcon} onClick={toggleTheme}>
              {theme === 'dark' ? 'تم روشن' : 'تم تیره'}
            </Button>
            <Link
              to="/login"
              className="inline-flex h-10 items-center rounded-lg px-3 text-sm text-muted ui-hover-surface ui-press"
            >
              بازگشت
            </Link>
          </div>
        </header>

        <div className="mt-6 grid gap-6 lg:grid-cols-[240px_minmax(0,1fr)]">
          {/* Desktop table of contents + live system status */}
          <aside className="hidden lg:block">
            <nav
              aria-label="فهرست راهنمای سبک"
              className="sticky top-6 max-h-[calc(100vh-3rem)] overflow-y-auto rounded-xl border border-borderSubtle bg-surface p-2"
            >
              {groups.map((group) => (
                <div key={group.title} className="py-1">
                  <p className="px-3 pb-1 pt-2 text-meta font-semibold text-muted">{group.title}</p>
                  {group.items.map((item) => {
                    const Icon = item.icon
                    const isActive = active === item.id
                    return (
                      <a
                        key={item.id}
                        href={`#${item.id}`}
                        aria-current={isActive ? 'location' : undefined}
                        className={`flex min-h-[38px] items-center gap-2 rounded-lg px-3 py-2 text-sm transition-colors ${
                          isActive
                            ? 'bg-surfaceMuted font-semibold text-primary'
                            : 'text-subtle ui-hover-surface'
                        }`}
                      >
                        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                        <span className="truncate">{item.label}</span>
                      </a>
                    )
                  })}
                </div>
              ))}

              <div className="mt-2 space-y-1.5 rounded-lg bg-surfaceSubtle p-3 text-meta text-muted">
                <p className="flex items-center justify-between gap-2">
                  <span>عرض دید</span>
                  <span className="font-mono text-ink ltr" dir="ltr">{viewport}px</span>
                </p>
                <p className="flex items-center justify-between gap-2">
                  <span>فونت</span>
                  <span className={fontReady ? 'text-success' : 'text-warning'}>
                    {fontReady ? 'Vazirmatn' : 'در حال بارگذاری'}
                  </span>
                </p>
                <p className="flex items-center justify-between gap-2">
                  <span>کاهش حرکت</span>
                  <span className={reduceMotion ? 'text-warning' : 'text-success'}>
                    {reduceMotion ? 'فعال' : 'خاموش'}
                  </span>
                </p>
              </div>
            </nav>
          </aside>

          <div className="min-w-0">
            {/* Mobile/tablet jump menu */}
            <nav
              aria-label="پرش سریع بین بخش‌ها"
              className="sticky top-0 z-20 -mx-4 mb-4 border-b border-borderSubtle bg-page px-4 py-2 sm:-mx-6 sm:px-6 lg:hidden"
            >
              <div className="-mx-1 flex gap-1 overflow-x-auto pb-1">
                {SECTIONS.map((item) => (
                  <a
                    key={item.id}
                    href={`#${item.id}`}
                    aria-current={active === item.id ? 'location' : undefined}
                    className={`inline-flex h-10 shrink-0 items-center whitespace-nowrap rounded-lg px-3 text-sm transition-colors ${
                      active === item.id
                        ? 'bg-surfaceMuted font-semibold text-primary'
                        : 'text-muted ui-hover-surface'
                    }`}
                  >
                    {item.label}
                  </a>
                ))}
              </div>
            </nav>

            <div className="space-y-6">
              <Section
                id="start"
                title="شروع سریع"
                tag="۰.۶"
                description="این صفحه سه کار می‌کند: الگوی بصری می‌دهد، قاعده را ثبت می‌کند و به‌عنوان چک‌لیست قبل از merge استفاده می‌شود."
              >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  {[
                    {
                      icon: ClipboardDocumentCheckIcon,
                      title: 'قاعدهٔ طلایی',
                      body: 'اگر الگویی در این صفحه نیست، اول اینجا اضافه‌اش کنید و بعد در صفحه استفاده کنید؛ در هیچ صفحه‌ای کامپوننت تازه و یک‌بارمصرف نسازید.',
                    },
                    {
                      icon: CodeBracketIcon,
                      title: 'فایل‌های مرجع',
                      body: 'کامپوننت‌ها در components/ui و پوسته در components/layout؛ رنگ در design/tokens.css و مقیاس‌ها در tailwind.config.js.',
                    },
                    {
                      icon: Squares2X2Icon,
                      title: 'ترتیب ساخت صفحه',
                      body: 'پوسته (PageHeader + ContentContainer) ← حالت‌ها (loading/empty/error/success) ← تعامل (hover/focus) ← ریسپانسیو ← دارک‌مود.',
                    },
                    {
                      icon: SparklesIcon,
                      title: 'وضعیت این نشست',
                      body: 'فونت، توکن رنگ، hover، پوسته، کامپوننت پایه و حرکت/دسترس‌پذیری کامل شده‌اند؛ این صفحه بازبینی نهایی فاز ۰ است.',
                    },
                  ].map((card, index) => {
                    const Icon = card.icon
                    return (
                      <MotionCard key={card.title} index={index} className="p-4">
                        <Icon className="mb-2 h-5 w-5 text-primary" aria-hidden="true" />
                        <p className="text-sm font-semibold text-ink">{card.title}</p>
                        <p className="mt-1 text-sm leading-relaxed text-muted">{card.body}</p>
                      </MotionCard>
                    )
                  })}
                </div>

                <div className="mt-4 rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                  <Sub hint="Ctrl+F روی همین صفحه">جستجوی سریع قاعده</Sub>
                  <p className="text-sm leading-relaxed text-subtle">
                    اگر فقط یک چیز از این صفحه یادتان می‌ماند: <strong className="text-ink">متن فارسی زیر ۱۲px ممنوع</strong>،
                    <strong className="mx-1 text-ink">یک CTA اصلی در هر نما</strong>، و
                    <strong className="mx-1 text-ink">هر لیست چهار حالت دارد</strong>.
                    جزئیات هر بخش در ادامه آمده است.
                  </p>
                </div>
              </Section>

              <Section
                id="typography"
                title="تایپوگرافی و مقیاس"
                tag="۰.۱"
                description="فونت Vazirmatn Variable به‌صورت آفلاین از assets/fonts لود می‌شود. متن خواندنی ۱۵px است و هیچ متن فارسی زیر ۱۲px نداریم."
              >
                <div className="overflow-x-auto">
                  <table className="w-full text-right text-sm">
                    <thead>
                      <tr className="border-b border-borderSubtle text-meta text-muted">
                        <th scope="col" className="px-2 py-2 text-start font-medium">توکن</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">اندازه</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">line-height</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">وزن</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">کاربرد</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-borderSubtle">
                      {TYPE_SCALE.map(([token, size, lh, weight, usage]) => (
                        <tr key={token}>
                          <td className="px-2 py-2.5"><Code>{token}</Code></td>
                          <td className="px-2 py-2.5 text-subtle">{size}</td>
                          <td className="px-2 py-2.5 text-subtle ltr" dir="ltr">{lh}</td>
                          <td className="px-2 py-2.5 text-subtle">{weight}</td>
                          <td className="px-2 py-2.5 text-muted">{usage}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="mt-5 space-y-4 rounded-xl border border-borderSubtle p-4">
                  <div>
                    <p className="mb-1 text-meta text-muted">text-page-title — عنوان صفحه (یک H1)</p>
                    <p className="text-page-title text-ink">دستیار هوشمند آموزشی</p>
                  </div>
                  <div>
                    <p className="mb-1 text-meta text-muted">text-section — عنوان بخش</p>
                    <p className="text-section text-ink">مبنای پاسخ و منابع</p>
                  </div>
                  <div>
                    <p className="mb-1 text-meta text-muted">text-body — متن اصلی</p>
                    <p className="text-body text-ink">
                      پاسخ‌ها بر پایهٔ آیین‌نامه‌های آموزشی و با ارجاع به شمارهٔ ماده ارائه می‌شوند. این متن
                      با اندازهٔ ۱۵ پیکسل و ارتفاع خط ۱.۸۵ خوانده می‌شود.
                    </p>
                  </div>
                  <div>
                    <p className="mb-1 text-meta text-muted">text-chat — متن گفتگو</p>
                    <p className="text-chat text-ink">
                      برای متن‌های طولانی چت، ارتفاع خط ۱.۹۵ فاصلهٔ خواندن را بهتر می‌کند.
                    </p>
                  </div>
                  <div>
                    <p className="mb-1 text-meta text-muted">text-meta — متادیتا (حداقل ۱۲px)</p>
                    <p className="text-meta text-muted">
                      آخرین به‌روزرسانی: <Num value="1403/08/09" /> — شناسهٔ سند:{' '}
                      <Num value="DOC-1042" latin />
                    </p>
                  </div>
                </div>

                <div className="mt-4">
                  <Sub>قواعد</Sub>
                  <Rules
                    items={[
                      'متن اصلی ۱۵px/۱.۸۵ و متن چت ۱۵px/۱.۹۵؛ هیچ متن فارسی زیر ۱۲px.',
                      'عنوان صفحه ۲۶px/۷۰۰ و عنوان بخش ۱۸px/۶۰۰؛ سلسله‌مراتب با اندازه، نه رنگ.',
                      'یک H1 در هر صفحه؛ تیترهای بعدی H2 و H3.',
                      'برای متن انگلیسی داخل فارسی از bdi یا کلاس ltr استفاده کنید.',
                      'اعداد و شناسه‌ها را با Num بدهید (بخش RTL و اعداد).',
                    ]}
                  />
                  <Dont
                    items={[
                      'text-[9px] / text-[10px] / text-[11px] برای متن فارسی.',
                      'style={{ fontSize }} و اندازهٔ inline.',
                      'تیتر ۲۴px برای زیربخش یا متن ۱۸px برای پاراگراف.',
                      'placeholder به‌جای label در فرم.',
                    ]}
                  />
                </div>
              </Section>

              <Section
                id="color"
                title="رنگ و معنا"
                tag="۰.۲"
                description="توکن‌های معنایی منبع حقیقت‌اند؛ رنگ hard-code ممنوع است (به‌جز SVG چارت با allowlist). هر رنگ فقط یک معنا دارد."
              >
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {SWATCHES.map((swatch, index) => (
                    <MotionCard key={swatch.name} index={index} className="p-3">
                      <div
                        className="mb-2 h-12 rounded-lg border border-borderSubtle"
                        style={{ background: `var(${swatch.var})` }}
                      />
                      <p className="font-mono text-xs font-bold text-ink ltr" dir="ltr">{swatch.name}</p>
                      <p className="font-mono text-xs text-muted ltr" dir="ltr">
                        {swatch.light} / {swatch.dark}
                      </p>
                    </MotionCard>
                  ))}
                </div>

                <div className="mt-5 overflow-x-auto">
                  <table className="w-full text-right text-sm">
                    <thead>
                      <tr className="border-b border-borderSubtle text-meta text-muted">
                        <th scope="col" className="px-2 py-2 text-start font-medium">نقش</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">استفاده</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">ممنوع</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-borderSubtle">
                      {SEMANTIC_RULES.map(([role, use, avoid]) => (
                        <tr key={role}>
                          <td className="px-2 py-2.5 font-mono text-xs text-ink ltr" dir="ltr">{role}</td>
                          <td className="px-2 py-2.5 text-muted">{use}</td>
                          <td className="px-2 py-2.5 text-muted">{avoid}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>ترکیب پس‌زمینه و سطح</Sub>
                    <div className="space-y-1.5 text-sm text-subtle">
                      <p><Code>bg-page</Code> فقط پس‌زمینهٔ صفحه.</p>
                      <p><Code>bg-surface</Code> کارت، مودال و جدول.</p>
                      <p><Code>bg-surfaceSubtle</Code> هدر جدول و ناحیهٔ آرام.</p>
                      <p><Code>border-border</Code> مرز اصلی، <Code>border-borderSubtle</Code> جداکننده.</p>
                    </div>
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>سنجش کنتراست</Sub>
                    <p className="text-sm leading-relaxed text-subtle">
                      هدف: متن اصلی <bdi>≥ 4.5:1</bdi> و گرافیک/متن بزرگ <bdi>≥ 3:1</bdi> در هر دو تم. گزارش
                      فعلی در <Code>docs/ui/12_contrast.md</Code> است. رنگ تیل فقط برای استناد، لینک و نشان AI.
                    </p>
                  </div>
                </div>
              </Section>

              <Section
                id="space"
                title="فاصله، شعاع، سایه"
                tag="۰.۲"
                description="همهٔ فاصله‌ها روی مقیاس ۴px هستند. سایه فقط دو سطح دارد و روی هر کارتی تکرار نمی‌شود."
              >
                <div className="grid gap-5 lg:grid-cols-2">
                  <div>
                    <Sub hint="مقیاس ۴px">فاصله</Sub>
                    <div className="space-y-2">
                      {SPACING.map(([step, px, usage]) => (
                        <div key={step} className="flex items-center gap-3">
                          <Code className="w-16 text-center">gap-{step}</Code>
                          <span className="w-10 text-xs text-muted ltr" dir="ltr">{px}px</span>
                          <span className="h-3 rounded-sm bg-primary" style={{ width: `${px}px` }} aria-hidden="true" />
                          <span className="text-xs text-muted">{usage}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div>
                    <Sub>شعاع گوشه</Sub>
                    <div className="grid grid-cols-2 gap-2">
                      {RADII.map(([token, px, usage]) => (
                        <div key={token} className="rounded-lg border border-borderSubtle p-3">
                          <div className={`mb-2 h-10 border border-primary bg-surfaceMuted ${token}`} aria-hidden="true" />
                          <p className="font-mono text-xs text-ink ltr" dir="ltr">{token}</p>
                          <p className="text-meta text-muted">{px} — {usage}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="mt-5">
                  <Sub hint="یک سطح ساکن، یک سطح شناور">سایه</Sub>
                  <div className="grid gap-3 sm:grid-cols-3">
                    <div className="rounded-xl border border-borderSubtle bg-surface p-4 shadow-card">
                      <p className="text-sm font-semibold text-ink">shadow-card</p>
                      <p className="text-meta text-muted">کارت ساکن، جدول، پنل — بدون حرکت</p>
                    </div>
                    <div className="rounded-xl border border-borderSubtle bg-surface p-4 shadow-cardHover">
                      <p className="text-sm font-semibold text-ink">shadow-cardHover / shadow-float</p>
                      <p className="text-meta text-muted">فقط hover کارت تعاملی و لایهٔ شناور</p>
                    </div>
                    <div className="rounded-xl border border-dashed border-danger p-4">
                      <p className="flex items-center gap-1.5 text-sm font-semibold text-ink">
                        <XMarkIcon className="h-4 w-4 text-danger" aria-hidden="true" />
                        سایه روی همهٔ کارت‌ها
                      </p>
                      <p className="text-meta text-muted">shadow-xl و shadow-2xl در پروژه نداریم</p>
                    </div>
                  </div>
                </div>

                <div className="mt-4">
                  <Rules
                    items={[
                      'فاصله‌گذاری روی مقیاس ۴px؛ عدد دلخواه مثل p-[18px] ننویسید.',
                      'کارت rounded-xl، ورودی و دکمه rounded-lg، نشان rounded-full.',
                      'سایهٔ کارت ساکن card و hover فقط cardHover/float.',
                      'در RTL از ms/me/ps/pe و start/end استفاده کنید، نه ml/mr.',
                    ]}
                  />
                </div>
              </Section>

              <Section
                id="hover"
                title="زبان تعاملی (Hover)"
                tag="۰.۲.۱"
                description="همهٔ انیمیشن‌های ورود حفظ شده‌اند؛ فقط رفتار hover یکدست شده است. کارت‌ها ۲px بالا می‌آیند، ردیف‌ها فقط رنگ سطح را عوض می‌کنند و فشار همه‌جا ۰.۹۸ است."
              >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div className="ui-hover-lift cursor-pointer rounded-xl border border-borderSubtle bg-surface p-4">
                    <p className="text-sm font-semibold text-ink">کارت تعاملی</p>
                    <p className="mt-1 text-meta text-muted">
                      کلاس <Code>ui-hover-lift</Code> — بالا آمدن ۲px + سایهٔ شناور
                    </p>
                  </div>
                  <div className="overflow-hidden rounded-xl border border-borderSubtle">
                    <div className="ui-hover-row cursor-pointer px-4 py-3 text-sm text-ink">ردیف فهرست</div>
                    <div className="ui-hover-row cursor-pointer border-t border-borderSubtle px-4 py-3 text-sm text-ink">
                      ردیف دوم
                    </div>
                  </div>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <div className="flex flex-wrap items-center gap-2 rounded-xl border border-borderSubtle p-3">
                    <IconButton icon={HomeIcon} label="نمونهٔ دکمهٔ آیکونی" />
                    <IconButton icon={DocumentTextIcon} label="نمونهٔ دکمهٔ آیکونی ۲" />
                    <span className="text-meta text-muted">
                      <Code>ui-hover-icon</Code> + <Code>ui-press</Code>
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 rounded-xl bg-kntu-navy p-2">
                    <span className="ui-hover-on-dark cursor-pointer rounded-lg px-3 py-2 text-sm text-white/70">
                      آیتم منوی تیره
                    </span>
                    <span className="ui-hover-on-dark cursor-pointer rounded-lg px-3 py-2 text-sm text-white/70">
                      آیتم دوم
                    </span>
                  </div>
                </div>

                <div className="mt-4 overflow-x-auto">
                  <table className="w-full text-right text-sm">
                    <thead>
                      <tr className="border-b border-borderSubtle text-meta text-muted">
                        <th scope="col" className="px-2 py-2 text-start font-medium">کلاس</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">برای</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">رفتار</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-borderSubtle">
                      {[
                        ['ui-hover-lift', 'کارت کلیک‌پذیر', 'بالا آمدن ۲px + shadow-cardHover'],
                        ['ui-hover-row', 'ردیف جدول/فهرست', 'فقط tint سطح'],
                        ['ui-hover-surface', 'آیتم منو، دکمهٔ ghost', 'tint سطح'],
                        ['ui-hover-icon', 'دکمهٔ فقط-آیکون', 'tint قوی‌تر + تیره‌شدن آیکون'],
                        ['ui-hover-danger', 'آیکون حذف', 'پس‌زمینهٔ قرمز ملایم + متن قرمز'],
                        ['ui-hover-primary', 'دکمهٔ توپر اصلی', 'یک پله تیره‌تر، بدون scale'],
                        ['ui-hover-border', 'کارت/ورودی قابل‌انتخاب', 'مرز پررنگ‌تر'],
                        ['ui-press', 'همهٔ دکمه‌ها', 'فشار ۰.۹۸'],
                      ].map(([cls, use, behavior]) => (
                        <tr key={cls}>
                          <td className="px-2 py-2.5"><Code>{cls}</Code></td>
                          <td className="px-2 py-2.5 text-muted">{use}</td>
                          <td className="px-2 py-2.5 text-muted">{behavior}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="mt-4">
                  <Dont
                    items={[
                      'hover:scale-* بزرگ‌تر از ۱ و hover:shadow-xl.',
                      'مدت ۳۰۰ms+ برای hover؛ سقف ۲۵۰ms است.',
                      'اکشن hover-only در موبایل.',
                      'حذف انیمیشن‌های ورود به‌بهانهٔ ساده‌سازی.',
                    ]}
                  />
                </div>
              </Section>

              <Section
                id="motion"
                title="حرکت و دسترس‌پذیری"
                tag="۰.۵"
                description="یک مقیاس زمانی واحد، احترام کامل به prefers-reduced-motion، فوکوس قابل‌مشاهده و اسکیپ‌لینک در همهٔ پوسته‌ها."
              >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-3">
                    <p className="text-meta text-muted">تعامل سریع</p>
                    <p className="mt-1 text-lg font-bold text-ink"><Num value={MOTION.durationMs.fast} />ms</p>
                    <p className="text-meta text-muted">تغییر رنگ و آیکون</p>
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-3">
                    <p className="text-meta text-muted">تعامل پایه</p>
                    <p className="mt-1 text-lg font-bold text-ink"><Num value={MOTION.durationMs.base} />ms</p>
                    <p className="text-meta text-muted">hover همهٔ کلاس‌های <Code>ui-*</Code></p>
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-3">
                    <p className="text-meta text-muted">حداکثر تعامل</p>
                    <p className="mt-1 text-lg font-bold text-ink"><Num value={MOTION.durationMs.slow} />ms</p>
                    <p className="text-meta text-muted">هیچ تعامل ۳۰۰ms+ نداریم</p>
                  </div>
                </div>

                <ul className="mt-4 space-y-2 text-sm leading-relaxed text-subtle">
                  <li>• انیمیشن‌های ورود (fadeInUp، GSAP، Typewriter، MotionCard) حذف نشده‌اند؛ فقط مدت تعامل‌ها یکدست شده است.</li>
                  <li>• <Code>usePrefersReducedMotion</Code> برای Typewriter، تایم‌لاین GSAP و اسلایدر اطلاعیه‌ها؛ <Code>MotionConfig reducedMotion=&quot;user&quot;</Code> برای motion/react.</li>
                  <li>• استگر کارت‌ها بعد از <Num value={MOTION.staggerLimit} /> آیتم متوقف می‌شود؛ لیست‌های بلند اصلاً MotionCard نمی‌گیرند.</li>
                  <li>• <Code>animate-bounce</Code> فقط روی آیکون اعلان و با <Code>motion-safe:</Code>.</li>
                  <li>• هر دکمهٔ فقط-آیکون باید <Code>aria-label</Code> داشته باشد.</li>
                </ul>

                <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-borderSubtle bg-surfaceSubtle p-3">
                  <IconButton icon={DocumentTextIcon} label="نمونه: دکمهٔ فقط-آیکون با aria-label" />
                  <p className="text-sm text-muted">
                    با <Kbd>Tab</Kbd> از ابتدای صفحه، لینک «رفتن به محتوای اصلی» ظاهر می‌شود و فوکوس را به{' '}
                    <Code>&lt;main id=&quot;main&quot;&gt;</Code> می‌برد. در مودال هم <Kbd>ESC</Kbd> می‌بندد و{' '}
                    <Kbd>Tab</Kbd> داخل می‌ماند.
                  </p>
                </div>

                <p className="mt-4 text-sm text-muted">
                  وضعیت سیستم شما:{' '}
                  <strong className="text-ink">{reduceMotion ? 'کاهش حرکت فعال است' : 'حرکت عادی'}</strong>
                  {' — '}
                  در حالت کاهش حرکت، محتوا کامل است ولی جابه‌جایی/حلقه متوقف می‌شود.
                </p>
              </Section>

              <Section
                id="buttons"
                title="دکمه‌ها"
                tag="۰.۴"
                description="ارتفاع ثابت ۴۰/۴۴/۴۸، آیکون ۱۸px، فاصلهٔ ۸px و loading با aria-busy. type پیش‌فرض button است."
              >
                <Sub hint="یک CTA اصلی در هر نما">گونه‌ها</Sub>
                <div className="flex flex-wrap items-center gap-2">
                  <Button>اصلی</Button>
                  <Button variant="secondary">ثانویه</Button>
                  <Button variant="outline">کادردار</Button>
                  <Button variant="ghost">شبح</Button>
                  <Button variant="danger" icon={TrashIcon}>خطرناک</Button>
                </div>

                <div className="mt-5">
                  <Sub>اندازه‌ها</Sub>
                  <div className="flex flex-wrap items-center gap-2">
                    <Button size="sm" icon={PlusIcon}>کوچک ۴۰</Button>
                    <Button size="md" icon={PlusIcon}>متوسط ۴۴</Button>
                    <Button size="lg" icon={ArrowDownTrayIcon}>بزرگ ۴۸</Button>
                  </div>
                </div>

                <div className="mt-5">
                  <Sub>حالت‌ها</Sub>
                  <div className="flex flex-wrap items-center gap-2">
                    <Button loading>در حال ذخیره</Button>
                    <Button variant="outline" loading loadingText="در حال بارگذاری…" />
                    <Button disabled>غیرفعال</Button>
                    <Button variant="outline" icon={MagnifyingGlassIcon} iconRight={ArrowDownTrayIcon}>
                      آیکون دوطرفه
                    </Button>
                    <Tooltip content="ویرایش سند">
                      <IconButton icon={PencilSquareIcon} label="ویرایش سند" />
                    </Tooltip>
                    <IconButton icon={TrashIcon} label="حذف سند" danger />
                  </div>
                </div>

                <div className="mt-5">
                  <Sub>whole-width در فرم‌های موبایل</Sub>
                  <Button fullWidth icon={ArrowDownTrayIcon}>دانلود گزارش</Button>
                </div>

                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>درست</Sub>
                    <ul className="space-y-1.5 text-sm text-subtle">
                      <li>• یک دکمهٔ اصلی برای اقدام اصلی صفحه.</li>
                      <li>• دکمهٔ خطرناک فقط برای حذف/بازگشت‌ناپذیر.</li>
                      <li>• loading با متن جایگزین، نه حذف متن.</li>
                      <li>• دکمهٔ فقط-آیکون با aria-label و Tooltip.</li>
                    </ul>
                  </div>
                  <div className="rounded-xl border border-danger p-4">
                    <Sub>نادرست</Sub>
                    <ul className="space-y-1.5 text-sm text-subtle">
                      <li>• سه دکمهٔ اصلی همرنگ در یک نما.</li>
                      <li>• دکمهٔ آیکونی بدون برچسب دسترس‌پذیر.</li>
                      <li>• دکمهٔ قرمز برای اکشن غیرخطرناک.</li>
                      <li>• دکمهٔ disabled بدون توضیح دلیل.</li>
                    </ul>
                  </div>
                </div>
              </Section>

              <Section
                id="forms"
                title="فرم‌ها"
                tag="۰.۴"
                description="Field شناسه، htmlFor، aria-describedby و aria-invalid را خودکار وصل می‌کند؛ ارتفاع فیلدها ۴۴px است. برای هر فرم جدید فقط Field + Input/Select/Textarea."
              >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <Field label="نام و نام خانوادگی" hint="همان‌طور که در پروندهٔ آموزشی ثبت شده است.">
                    <Input
                      value={fullName}
                      onChange={(event) => setFullName(event.target.value)}
                      placeholder="مثلاً: سارا محمدی"
                      icon={UserPlusIcon}
                    />
                  </Field>

                  <Field label="سال ورود" required>
                    <Select value={year} onChange={(event) => setYear(event.target.value)}>
                      <option value="1403">۱۴۰۳</option>
                      <option value="1402">۱۴۰۲</option>
                      <option value="1401">۱۴۰۱</option>
                    </Select>
                  </Field>

                  <Field label="کد ملی" error="کد ملی باید ۱۰ رقم باشد.">
                    <Input defaultValue="۱۲۳۴۵" invalid />
                  </Field>

                  <Field label="فیلد غیرفعال" hint="ویرایش این مقدار فقط توسط مدیر ارشد ممکن است.">
                    <Input defaultValue="۱۲۳۴۵۶۷۸" disabled />
                  </Field>

                  <Field label="درصد پیشرفت" hint="نمونهٔ endAdornment برای واحد.">
                    <Input defaultValue="۷۵" endAdornment={<span className="text-sm text-muted">٪</span>} />
                  </Field>

                  <Field label="جستجو" hint="آیکون داخل ورودی، بدون تغییر ارتفاع.">
                    <Input placeholder="نام سند یا کاربر…" icon={MagnifyingGlassIcon} />
                  </Field>

                  <Field label="توضیح" className="sm:col-span-2">
                    <Textarea
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                      placeholder="توضیح یا یادداشت…"
                      rows={3}
                    />
                  </Field>
                </div>

                <div className="mt-5 grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>سوییچ</Sub>
                    <Toggle checked={toggled} onChange={setToggled} label="نمایش پیشنهادها" description="در حالت خاموش، کارت پیشنهاد پنهان می‌شود." />
                    <div className="mt-4">
                      <Toggle checked={false} onChange={() => {}} label="سوییچ غیرفعال" description="بدون دسترسی برای این نقش." disabled />
                    </div>
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>بازهٔ عددی</Sub>
                    <Slider
                      label="تعداد پاسخ پیشنهادی"
                      value={volume}
                      min={1}
                      max={10}
                      onChange={setVolume}
                      displayValue={<Num value={volume} />}
                      hint="برای تنظیمات پیشرفته؛ مقدار همیشه قابل‌مشاهده است."
                    />
                  </div>
                </div>

                <div className="mt-4">
                  <Sub>قواعد</Sub>
                  <Rules
                    items={[
                      'هر ورودی label متصل و helper/error زیر خودش دارد.',
                      'خطا کنار همان فیلد، نه فقط Toast یا بالای فرم.',
                      'ارتفاع کنترل‌ها ۴۴px و هدف لمسی حداقل ۴۴×۴۴.',
                      'دکمهٔ submit داخل <form> باشد یا با form="id" وصل شود.',
                      'ورودی عددی/شناسه با Num یا bdi لاتین نمایش داده شود.',
                    ]}
                  />
                  <p className="mt-3 text-sm leading-relaxed text-muted">
                    فرم‌های صفحه‌های Settings، Profile، Login و ویزارد در فازهای ۱ تا ۳ به همین
                    کامپوننت‌ها منتقل می‌شوند؛ کامپوننت تازه برای فرم نسازید.
                  </p>
                </div>
              </Section>

              <Section
                id="table"
                title="جدول"
                tag="۰.۴"
                description="هدر چسبان، ارتفاع ردیف ۵۶px، انتخاب ردیف و تبدیل خودکار به کارت زیر ۷۶۸px. هر TD باید label داشته باشد."
              >
                <Sub hint="ردیف ۱ انتخاب‌شده است">جدول داده</Sub>
                <Table mobileCards ariaLabel="نمونهٔ جدول اسناد">
                  <THead>
                    <TR>
                      <TH>نام سند</TH>
                      <TH>نوع</TH>
                      <TH>سال</TH>
                      <TH>وضعیت</TH>
                      <TH numeric>عملیات</TH>
                    </TR>
                  </THead>
                  <TBody>
                    {TABLE_ROWS.map((row) => (
                      <TR key={row.id} selected={row.id === 1}>
                        <TD label="نام سند" className="font-medium text-ink">{row.name}</TD>
                        <TD label="نوع">{row.type}</TD>
                        <TD label="سال"><Num value={row.year} /></TD>
                        <TD label="وضعیت"><Badge variant={row.status} dot /></TD>
                        <TD numeric label="عملیات">
                          <DropdownMenu
                            label={`اکشن‌های ${row.name}`}
                            items={[
                              { key: 'open', label: 'مشاهده', icon: MagnifyingGlassIcon, onClick: () => toast.info('مشاهده') },
                              { key: 'edit', label: 'ویرایش', icon: PencilSquareIcon, onClick: () => toast.info('ویرایش') },
                              { separator: true },
                              { key: 'delete', label: 'حذف', icon: TrashIcon, danger: true, onClick: () => toast.error('حذف') },
                            ]}
                          />
                        </TD>
                      </TR>
                    ))}
                  </TBody>
                </Table>

                <div className="mt-5 grid gap-4 lg:grid-cols-2">
                  <div>
                    <Sub>جدول خالی</Sub>
                    <Table mobileCards ariaLabel="جدول خالی">
                      <THead>
                        <TR><TH>نام</TH><TH>وضعیت</TH></TR>
                      </THead>
                      <TBody>
                        <TableEmpty
                          colSpan={2}
                          icon={InboxIcon}
                          title="سندی یافت نشد"
                          description="فیلترها را تغییر دهید یا سند جدیدی بارگذاری کنید."
                          action={<Button size="sm" icon={PlusIcon}>بارگذاری سند</Button>}
                        />
                      </TBody>
                    </Table>
                  </div>
                  <div>
                    <Sub>جدول در حال بارگذاری</Sub>
                    <SkeletonTable rows={3} columns={4} />
                  </div>
                </div>

                <div className="mt-4">
                  <Rules
                    items={[
                      'برای جدول در موبایل mobileCards را روشن و هر TD را label‌دار کنید.',
                      'اکشن‌های ردیف در DropdownMenu، نه چند آیکون فشرده.',
                      'وضعیت با Badge + dot و متن، نه فقط رنگ.',
                      'اعداد و ستون عملیات را با TD numeric وسط‌چین کنید.',
                      'برای پنهان‌کردن ستون در موبایل، TD را شرطی رندر کنید؛ کلاس hidden در حالت کارت override می‌شود.',
                    ]}
                  />
                </div>
              </Section>

              <Section
                id="feedback"
                title="نشان، تول‌تیپ، منوی سه‌نقطه"
                tag="۰.۴"
                description="نشان وضعیت با variant معنایی و dot؛ تول‌تیپ با تأخیر ۳۰۰ms و پشتیبانی focus/touch؛ منو با کیبورد و outside-click."
              >
                <Sub>نشان‌ها</Sub>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="success" dot>موفق</Badge>
                  <Badge variant="warning" dot>در انتظار</Badge>
                  <Badge variant="danger" dot>خطا</Badge>
                  <Badge variant="info" dot>در حال پردازش</Badge>
                  <Badge variant="primary">مدیر</Badge>
                  <Badge variant="neutral">دانشجو</Badge>
                  <Badge value="indexed" />
                  <Badge value="pending" />
                  <Badge value="error" />
                  <Badge value="admin" />
                  <Badge value="student" />
                  <Badge variant="success" size="md">اندازهٔ بزرگ</Badge>
                </div>

                <div className="mt-5 grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>تول‌تیپ</Sub>
                    <div className="flex flex-wrap items-center gap-3">
                      <Tooltip content="ویرایش سند">
                        <Button variant="outline" icon={PencilSquareIcon}>نگه دارید</Button>
                      </Tooltip>
                      <Tooltip content="این توضیح طولانی‌تر است و در عرض حداکثر ۱۶rem می‌شکند." position="bottom">
                        <Button variant="ghost">Tooltip پایین</Button>
                      </Tooltip>
                    </div>
                    <p className="mt-3 text-meta text-muted">
                      فقط برای توضیح کوتاه کنترل؛ محتوای ضروری را نه در Tooltip پنهان کنید و نه با آن جایگزین label کنید.
                    </p>
                  </div>

                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>منوی سه‌نقطه</Sub>
                    <div className="flex flex-wrap items-center gap-3">
                      <DropdownMenu
                        label="اکشن‌های نمونه"
                        items={[
                          { key: 'edit', label: 'ویرایش', icon: PencilSquareIcon, onClick: () => toast.info('ویرایش انتخاب شد') },
                          { key: 'download', label: 'دانلود', icon: ArrowDownTrayIcon, onClick: () => toast.success('دانلود آغاز شد') },
                          { separator: true },
                          { key: 'delete', label: 'حذف', icon: TrashIcon, danger: true, onClick: () => toast.error('حذف نیاز به تأیید دارد') },
                          { key: 'disabled', label: 'بدون دسترسی', disabled: true },
                        ]}
                      />
                      <span className="text-meta text-muted">
                        <Kbd>↑</Kbd> <Kbd>↓</Kbd> حرکت، <Kbd>Enter</Kbd> انتخاب، <Kbd>ESC</Kbd> بستن
                      </span>
                    </div>
                    <p className="mt-3 text-meta text-muted">
                      دکمهٔ ۴۴×۴۴ با aria-label؛ آیتم خطرناک آخر، بعد از جداکننده و غیرفعال‌ها با توضیح.
                    </p>
                  </div>
                </div>

                <div className="mt-4">
                  <Sub>نقشهٔ وضعیت ← variant</Sub>
                  <div className="overflow-x-auto">
                    <table className="w-full text-right text-sm">
                      <thead>
                        <tr className="border-b border-borderSubtle text-meta text-muted">
                          <th scope="col" className="px-2 py-2 text-start font-medium">وضعیت</th>
                          <th scope="col" className="px-2 py-2 text-start font-medium">variant</th>
                          <th scope="col" className="px-2 py-2 text-start font-medium">نمونه</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-borderSubtle">
                        {[
                          ['ایندکس‌شده / موفق', 'success', 'indexed'],
                          ['در انتظار / هشدار', 'warning', 'pending'],
                          ['خطا / حذف', 'danger', 'error'],
                          ['در حال پردازش / اطلاع', 'info', 'processing'],
                          ['نقش مدیر', 'primary', 'admin'],
                          ['نقش دانشجو / خنثی', 'neutral', 'student'],
                        ].map(([label, variant, value]) => (
                          <tr key={variant + value}>
                            <td className="px-2 py-2.5 text-muted">{label}</td>
                            <td className="px-2 py-2.5"><Code>{variant}</Code></td>
                            <td className="px-2 py-2.5"><Badge value={value} dot /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </Section>

              <Section
                id="modal"
                title="مودال و تأیید"
                tag="۰.۴"
                description="یک Modal واحد با focus trap، ESC، قفل اسکرول و بازگشت فوکوس؛ عملیات خطرناک با تایپ تأیید. هیچ مودال سفارشی خارج از ui/Modal نسازید."
              >
                <div className="flex flex-wrap gap-2">
                  <Button variant="outline" onClick={() => setModalOpen(true)}>باز کردن مودال</Button>
                  <Button variant="outline" onClick={() => setConfirmOpen(true)}>تأیید ساده</Button>
                  <Button variant="danger" onClick={() => setConfirmPhraseOpen(true)}>حذف با تایپ تأیید</Button>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-3">
                  {[
                    ['sm', '۳۸۴px', 'تأیید کوتاه'],
                    ['md', '۵۱۲px', 'فرم دو تا چهار فیلد'],
                    ['lg / xl', '۶۷۲–۸۹۶px', 'فرم پیچیده یا پیش‌نمایش'],
                  ].map(([size, width, usage]) => (
                    <div key={size} className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-3">
                      <p className="font-mono text-xs text-ink ltr" dir="ltr">{size}</p>
                      <p className="text-sm font-semibold text-ink">{width}</p>
                      <p className="text-meta text-muted">{usage}</p>
                    </div>
                  ))}
                </div>

                <Modal
                  open={modalOpen}
                  onClose={() => setModalOpen(false)}
                  title="نمونهٔ مودال"
                  description="اندازهٔ md با فرم و فوتر."
                  size="md"
                  footer={
                    <>
                      <Button variant="outline" onClick={() => setModalOpen(false)}>انصراف</Button>
                      <Button onClick={() => { setModalOpen(false); toast.success('ذخیره شد') }}>ذخیره</Button>
                    </>
                  }
                >
                  <div className="space-y-4">
                    <Field label="عنوان" required>
                      <Input placeholder="عنوان نمونه" data-autofocus />
                    </Field>
                    <Field label="توضیح">
                      <Textarea rows={3} placeholder="توضیح نمونه" />
                    </Field>
                  </div>
                </Modal>

                <ConfirmDialog
                  open={confirmOpen}
                  onClose={() => setConfirmOpen(false)}
                  onConfirm={() => { setConfirmOpen(false); toast.success('تأیید شد') }}
                  message="آیا از انجام این عملیات مطمئن هستید؟"
                  confirmLabel="بله، ادامه بده"
                />

                <ConfirmDialog
                  open={confirmPhraseOpen}
                  onClose={() => setConfirmPhraseOpen(false)}
                  onConfirm={() => { setConfirmPhraseOpen(false); toast.success('حذف انجام شد') }}
                  title="حذف همهٔ اسناد"
                  message="همهٔ اسناد و ایندکس‌ها حذف می‌شوند. این عملیات قابل بازگشت نیست."
                  confirmPhrase="حذف"
                  confirmLabel="حذف همه"
                  danger
                />

                <div className="mt-4">
                  <Rules
                    items={[
                      'فوکوس اولیه روی اولین فیلد یا دادهٔ data-autofocus.',
                      'دکمهٔ انصراف همیشه سمت شروع (راست) و اقدام اصلی سمت پایان (چپ).',
                      'برای حذف دسته‌جمعی confirmPhrase فارسی و صریح بدهید.',
                      'بستن با ESC و کلیک بیرون؛ فوکوس به دکمهٔ قبلی برگردد.',
                    ]}
                  />
                </div>
              </Section>

              <Section
                id="toast"
                title="اعلان‌ها (Toast)"
                tag="۰.۴"
                description="aria-live=polite، نوار پیشرفت، اکشن بازگردانی و بستن. Toast برای بازخورد کوتاه است، نه خطای پایدار."
              >
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" onClick={() => toast.success('عملیات موفق بود')}>موفقیت</Button>
                  <Button size="sm" variant="outline" onClick={() => toast.error('خطایی رخ داد')}>خطا</Button>
                  <Button size="sm" variant="outline" onClick={() => toast.info('یک نکته')}>اطلاع</Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      toast.info('سند «آیین‌نامه» حذف شد.', {
                        action: { label: 'بازگردانی', onClick: () => toast.success('بازگردانی شد') },
                      })
                    }
                  >
                    با بازگردانی
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => toast({ message: 'این اعلان بسته نمی‌شود تا خودتان ببندید.', type: 'info', duration: 0 })}
                  >
                    بدون زمان‌بندی
                  </Button>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>درست</Sub>
                    <ul className="space-y-1.5 text-sm text-subtle">
                      <li>• «سند ذخیره شد» + دکمهٔ بازگردانی.</li>
                      <li>• پیام کوتاه و قابل‌فهم، بدون اصطلاح فنی.</li>
                      <li>• خطای موقت شبکه با تلاش دوباره.</li>
                    </ul>
                  </div>
                  <div className="rounded-xl border border-danger p-4">
                    <Sub>نادرست</Sub>
                    <ul className="space-y-1.5 text-sm text-subtle">
                      <li>• خطای اعتبارسنجی فیلد فقط با Toast.</li>
                      <li>• چند Toast پشت‌سرهم برای یک عمل.</li>
                      <li>• پیام دائمی بدون دکمهٔ بستن.</li>
                    </ul>
                  </div>
                </div>
              </Section>

              <Section
                id="navigation"
                title="تب، بخش‌بندی، گام‌شمار"
                tag="۰.۴"
                description="Tabs با کیبورد و حالت در URL؛ SegmentedControl برای فیلترهای فشرده؛ Stepper برای فرایند چندمرحله‌ای."
              >
                <Sub hint="تب فعلی از URL خوانده می‌شود">Tabs</Sub>
                <Tabs
                  ariaLabel="نمونهٔ تب‌ها"
                  value={tab}
                  onChange={setTab}
                  tabs={[
                    { value: 'overview', label: 'نمای کلی', icon: HomeIcon },
                    { value: 'documents', label: 'اسناد', icon: DocumentTextIcon, count: 12 },
                    { value: 'users', label: 'کاربران', icon: UserPlusIcon },
                    { value: 'disabled', label: 'غیرفعال', disabled: true },
                  ]}
                />
                <p className="mt-3 text-sm text-muted">
                  تب فعلی از URL خوانده می‌شود: <Code>?tab={tab || '—'}</Code> — با{' '}
                  <Code>useUrlTab</Code> رفرش و Back حفظ می‌شود.
                </p>

                <div className="mt-5 flex flex-wrap items-center gap-3">
                  <SegmentedControl
                    ariaLabel="فیلتر وضعیت"
                    value={segment}
                    onChange={setSegment}
                    options={[
                      { value: 'all', label: 'همه' },
                      { value: 'indexed', label: 'ایندکس‌شده' },
                      { value: 'pending', label: 'در انتظار' },
                    ]}
                  />
                  <SegmentedControl
                    ariaLabel="نقش"
                    size="sm"
                    value={segment}
                    onChange={setSegment}
                    options={[
                      { value: 'student', label: 'دانشجو' },
                      { value: 'admin', label: 'مدیر' },
                    ]}
                  />
                </div>

                <div className="mt-6 space-y-5">
                  <div>
                    <Sub hint="مرحلهٔ ۲ از ۳">گام‌شمار در حال انجام</Sub>
                    <Stepper
                      steps={[
                        { key: 'up', label: 'بارگذاری و تبدیل' },
                        { key: 'rev', label: 'بازبینی ساختار' },
                        { key: 'pub', label: 'تأیید و انتشار' },
                      ]}
                      currentIndex={1}
                    />
                  </div>
                  <div>
                    <Sub hint="مرحلهٔ ناموفق">گام‌شمار با خطا</Sub>
                    <Stepper
                      steps={[
                        { key: 'up', label: 'بارگذاری و تبدیل' },
                        { key: 'rev', label: 'بازبینی ساختار' },
                        { key: 'pub', label: 'تأیید و انتشار' },
                      ]}
                      currentIndex={2}
                      failedIndex={2}
                    />
                  </div>
                </div>

                <div className="mt-4">
                  <p className="text-sm leading-relaxed text-muted">
                    در موبایل Stepper فقط «مرحله ۲ از ۳» را با aria-live اعلام می‌کند و برچسب‌ها را پنهان
                    می‌کند. برای Tab از فلش‌های RTL استفاده کنید: چپ = بعدی.
                  </p>
                </div>
              </Section>

              <Section
                id="states"
                title="چهار حالت لیست و فرم"
                tag="قاعدهٔ تعاملی"
                description="هر لیست یا فرم باید چهار حالت داشته باشد: loading، empty، error و success. حالت خالی یا خطا هرگز «صفحهٔ سفید» نیست."
              >
                <div className="grid gap-4 lg:grid-cols-2">
                  <StatePanel label="Loading — اسکلت هم‌شکل محتوا" tone="neutral">
                    <SkeletonTable rows={3} columns={3} />
                  </StatePanel>

                  <StatePanel label="Empty — با یک اقدام روشن" tone="warning">
                    <div className="rounded-lg border border-borderSubtle bg-surface">
                      <EmptyState
                        compact
                        icon={DocumentTextIcon}
                        title="سندی یافت نشد"
                        description="فیلترها را تغییر دهید یا اولین آیین‌نامه را بارگذاری کنید."
                        action={<Button size="sm" icon={PlusIcon}>بارگذاری سند</Button>}
                      />
                    </div>
                  </StatePanel>

                  <StatePanel label="Error — پیام + تلاش دوباره" tone="danger">
                    <div className="rounded-lg border border-danger bg-surface p-4">
                      <div className="flex items-start gap-3">
                        <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 shrink-0 text-danger" aria-hidden="true" />
                        <div className="min-w-0 flex-1">
                          <p className="text-sm font-semibold text-ink">دریافت فهرست اسناد ناموفق بود</p>
                          <p className="mt-1 text-meta leading-relaxed text-muted">
                            اتصال به موتور برقرار نشد. دادهٔ نمایش‌داده‌شده ممکن است قدیمی باشد.
                          </p>
                          <Button className="mt-3" size="sm" variant="outline" onClick={() => toast.info('تلاش دوباره…')}>
                            تلاش دوباره
                          </Button>
                        </div>
                      </div>
                    </div>
                  </StatePanel>

                  <StatePanel label="Success — تأیید کوتاه و قابل‌بازگشت" tone="success">
                    <div className="rounded-lg border border-success bg-surface p-4">
                      <div className="flex items-start gap-3">
                        <CheckCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-success" aria-hidden="true" />
                        <div className="min-w-0 flex-1">
                          <p className="text-sm font-semibold text-ink">سند با موفقیت منتشر شد</p>
                          <p className="mt-1 text-meta leading-relaxed text-muted">
                            اکنون در چت قابل جستجو است. برای بازبینی، فهرست اسناد را ببینید.
                          </p>
                          <div className="mt-3 flex flex-wrap gap-2">
                            <Button size="sm" variant="outline" onClick={() => toast.info('مشاهده در اسناد')}>
                              مشاهده در اسناد
                            </Button>
                          </div>
                        </div>
                      </div>
                    </div>
                  </StatePanel>
                </div>

                <div className="mt-5 grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle p-4">
                    <Sub>اسکلت‌های آماده</Sub>
                    <div className="space-y-3">
                      <SkeletonText lines={3} />
                      <SkeletonCard />
                    </div>
                  </div>
                  <div className="rounded-xl border border-borderSubtle p-4">
                    <Sub>اسکلت چت</Sub>
                    <SkeletonChat messages={2} />
                  </div>
                </div>

                <div className="mt-4">
                  <Rules
                    items={[
                      'loading: اسکلت هم‌شکل محتوا، نه Spinner تمام‌صفحه.',
                      'empty: آیکون + عنوان + توضیح + یک CTA.',
                      'error: پیام روشن + تلاش دوباره + حفظ دادهٔ قبلی اگر ممکن است.',
                      'success: تأیید کوتاه؛ عملیات بازگشت‌پذیر با Undo.',
                    ]}
                  />
                </div>
              </Section>

              <Section
                id="charts"
                title="نمودارها"
                tag="فاز ۱"
                description="نمودارهای SVG بدون کتابخانه. محور و legend باید RTL باشد و رنگ تنها حامل معنا نباشد؛ برای دسترس‌پذیری جدول جایگزین بدهید."
              >
                <div className="grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub hint="نمودار میله‌ای">پرسش‌های ماهانه</Sub>
                    <BarChart data={BAR_DATA} height={180} />
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub hint="روند هفتگی">پرسش‌ها در هفته</Sub>
                    <LineChart data={LINE_DATA} height={220} />
                    <details className="mt-3 text-sm text-muted">
                      <summary className="cursor-pointer rounded-md px-1 py-1 ui-hover-surface">
                        نمایش جدول جایگزین
                      </summary>
                      <table className="mt-2 w-full text-right text-sm">
                        <thead>
                          <tr className="border-b border-borderSubtle text-meta text-muted">
                            <th scope="col" className="px-2 py-1.5 text-start font-medium">روز</th>
                            <th scope="col" className="px-2 py-1.5 text-start font-medium">تعداد</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-borderSubtle">
                          {LINE_DATA.map((row) => (
                            <tr key={row.label}>
                              <td className="px-2 py-1.5 text-subtle">{row.label}</td>
                              <td className="px-2 py-1.5 text-ink"><Num value={row.value} /></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </details>
                  </div>
                </div>

                <div className="mt-4 grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub hint="فقط یک دونات در هر نما">وضعیت ایندکس</Sub>
                    <DonutChart data={DONUT_DATA} centerValue={<Num value="64" />} centerLabel="ایندکس‌شده" />
                  </div>
                  <div className="rounded-xl border border-borderSubtle p-4">
                    <Sub>قواعد</Sub>
                    <ul className="space-y-1.5 text-sm text-subtle">
                      <li>• در هر نما فقط یک دونات؛ بقیه میله‌ای یا نوار پیشرفت.</li>
                      <li>• هر نمودار legend، tooltip و جدول جایگزین دارد.</li>
                      <li>• رنگ تنها حامل معنا نیست؛ برچسب و عدد هم لازم است.</li>
                      <li>• رنگ hard-code فقط داخل SVG چارت مجاز است.</li>
                      <li>• sparkline فقط برای کارت KPI؛ بدون محور و با مقدار متنی در کنارش.</li>
                    </ul>
                    <div className="mt-4">
                      <Sub hint="روند کوتاه، بدون محور">Sparkline</Sub>
                      <Sparkline
                        values={[4, 9, 6, 12, 8, 14, 11]}
                        className="mt-2 text-primary"
                      />
                    </div>
                  </div>
                </div>
              </Section>

              <Section
                id="rtl"
                title="RTL و اعداد"
                tag="۰.۱"
                description="RTL پیش‌فرض است. اعداد فارسی برای تاریخ و شمارنده، لاتین و LTR برای شناسه‌ها و ایمیل. همه‌جا از ویژگی‌های منطقی استفاده کنید."
              >
                <div className="grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>نمونه‌های درست</Sub>
                    <div className="space-y-3 text-sm leading-relaxed text-subtle">
                      <p>
                        مهلت انتخاب واحد: <Num value="1403/07/15" /> — <Num value="3" /> روز باقی مانده است.
                      </p>
                      <p>
                        شناسهٔ سند: <Num value="DOC-1042" latin /> — ایمیل:{' '}
                        <bdi className="ltr">student@kntu.ac.ir</bdi>
                      </p>
                      <p>
                        شمارهٔ مادهٔ استنادشده: <Num value="12" /> — کد فنی:{' '}
                        <Code>RAG-v2.1.4</Code>
                      </p>
                      <p>
                        درصد پیشرفت ایندکس: <Num value="78" />٪
                      </p>
                    </div>
                  </div>

                  <div className="rounded-xl border border-danger p-4">
                    <Sub>اشتباه‌های رایج</Sub>
                    <ul className="space-y-2 text-sm leading-relaxed text-subtle">
                      <li>• تاریخ با ارقام لاتین: <Code>1403/07/15</Code></li>
                      <li>• شناسهٔ لاتین بدون جداسازی: <Code>DOC-1042</Code> داخل جملهٔ فارسی</li>
                      <li>• جهت‌دهی با <Code>mr-2</Code> / <Code>ml-2</Code> / <Code>left-0</Code></li>
                      <li>• درصد با ارقام لاتین و علامت ٪ در سمت اشتباه</li>
                    </ul>
                  </div>
                </div>

                <div className="mt-5 overflow-x-auto">
                  <table className="w-full text-right text-sm">
                    <thead>
                      <tr className="border-b border-borderSubtle text-meta text-muted">
                        <th scope="col" className="px-2 py-2 text-start font-medium">نوع داده</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">نمایش</th>
                        <th scope="col" className="px-2 py-2 text-start font-medium">ابزار</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-borderSubtle">
                      {[
                        ['تاریخ جلالی، شمارنده، مقدار', 'ارقام فارسی', '<Num value={...} />'],
                        ['شناسه دانشجویی، کد سند، ایمیل', 'لاتین + LTR', '<Num latin /> یا <bdi class="ltr">'],
                        ['اصطلاح/کد فنی در متن', 'لاتین ایزوله', '<bdi class="font-mono"> یا <Code>'],
                        ['درصد و بازه', 'ارقام فارسی + ٪', '<Num /> + ٪'],
                        ['شمارهٔ ماده و استناد', 'ارقام فارسی + تیل', '<Num /> + Citation chip'],
                      ].map(([type, display, tool]) => (
                        <tr key={type}>
                          <td className="px-2 py-2.5 text-muted">{type}</td>
                          <td className="px-2 py-2.5 text-subtle">{display}</td>
                          <td className="px-2 py-2.5"><Code>{tool}</Code></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="mt-4 grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle p-4">
                    <Sub>ویژگی‌های منطقی</Sub>
                    <div className="flex flex-wrap gap-2">
                      {['ms-2', 'me-2', 'ps-3', 'pe-3', 'start-0', 'end-0', 'text-start', 'border-s-4'].map((token) => (
                        <Code key={token}>{token}</Code>
                      ))}
                    </div>
                    <p className="mt-3 text-sm leading-relaxed text-muted">
                      جای <Code>margin-left/right</Code>، <Code>padding-left/right</Code> و{' '}
                      <Code>left/right</Code> از معادل‌های منطقی استفاده کنید تا در RTL و LTR یکسان بماند.
                    </p>
                  </div>
                  <div className="rounded-xl border border-borderSubtle p-4">
                    <Sub>پاسخ Markdown و استناد</Sub>
                    <Markdown
                      content={'بر اساس **ماده ۱۲** آیین‌نامه، حذف و اضافه تا پایان **هفتهٔ دوم** مجاز است [1].\n\n- همراه داشتن کارت دانشجویی الزامی است.\n- درخواست از سامانهٔ آموزشی ثبت شود.'}
                      onCitation={(n) => toast.info(`منبع ${n} انتخاب شد`)}
                    />
                  </div>
                </div>
              </Section>

              <Section
                id="dark"
                title="دارک‌مود"
                tag="در هر قدم"
                description="دارک‌مود با کلاس dark روی html فعال می‌شود و همهٔ توکن‌ها مقدار تیره می‌گیرند. این دو پنل مستقل از تم فعلی‌اند تا هر دو حالت را همزمان ببینید."
              >
                <div className="grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surface p-4">
                    <p className="mb-3 flex items-center gap-2 text-meta text-muted">
                      <SunIcon className="h-4 w-4" aria-hidden="true" /> تم روشن
                    </p>
                    <div className="rounded-xl border border-borderSubtle bg-page p-4">
                      <p className="text-sm font-semibold text-ink">کارت نمونه</p>
                      <p className="mt-1 text-meta leading-relaxed text-muted">این متن باید در هر دو تم خوانا باشد.</p>
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Button size="sm">اصلی</Button>
                        <Button size="sm" variant="outline">ثانویه</Button>
                        <Badge variant="success" dot>ایندکس‌شده</Badge>
                        <Badge variant="warning" dot>در انتظار</Badge>
                      </div>
                      <div className="mt-3">
                        <Field label="جستجو">
                          <Input placeholder="نام سند…" icon={MagnifyingGlassIcon} />
                        </Field>
                      </div>
                    </div>
                  </div>

                  <div className="dark rounded-xl border border-border bg-page p-4 text-ink">
                    <p className="mb-3 flex items-center gap-2 text-meta text-muted">
                      <MoonIcon className="h-4 w-4" aria-hidden="true" /> تم تیره
                    </p>
                    <div className="rounded-xl border border-borderSubtle bg-page p-4">
                      <p className="text-sm font-semibold text-ink">کارت نمونه</p>
                      <p className="mt-1 text-meta leading-relaxed text-muted">این متن باید در هر دو تم خوانا باشد.</p>
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Button size="sm">اصلی</Button>
                        <Button size="sm" variant="outline">ثانویه</Button>
                        <Badge variant="success" dot>ایندکس‌شده</Badge>
                        <Badge variant="warning" dot>در انتظار</Badge>
                      </div>
                      <div className="mt-3">
                        <Field label="جستجو">
                          <Input placeholder="نام سند…" icon={MagnifyingGlassIcon} />
                        </Field>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>قواعد</Sub>
                    <ul className="space-y-1.5 text-sm text-subtle">
                      <li>• هر صفحه در هر دو تم بررسی شود، نه فقط تم دلخواه.</li>
                      <li>• متن روی primarySolid در هر دو تم سفید و ≥ 4.5:1 است.</li>
                      <li>• hover و disabled در دارک‌مود جدا بررسی شوند.</li>
                      <li>• برای رنگ‌های وضعیت از variantهای Badge استفاده کنید.</li>
                    </ul>
                  </div>
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>ابزار بررسی</Sub>
                    <p className="text-sm leading-relaxed text-subtle">
                      دکمهٔ بالای صفحه تم را عوض می‌کند و در <Code>kntu_theme</Code> ذخیره می‌شود. با DevTools
                      کلاس <Code>dark</Code> را روی <Code>&lt;html&gt;</Code> بگذارید و هر دو حالت را کنار هم ببینید.
                    </p>
                  </div>
                </div>
              </Section>

              <Section
                id="usage"
                title="کدام کامپوننت، کجا؟"
                tag="مرجع"
                description="قبل از ساختن هر المان جدید، این جدول را ببینید. اگر نیاز اینجا نیست، اول کامپوننت مشترک را بسازید و در همین صفحه مستند کنید."
              >
                <Table mobileCards ariaLabel="راهنمای استفاده از کامپوننت‌ها">
                  <THead>
                    <TR>
                      <TH>نیاز</TH>
                      <TH>کامپوننت</TH>
                      <TH>مسیر</TH>
                      <TH>نکته</TH>
                    </TR>
                  </THead>
                  <TBody>
                    {USAGE_ROWS.map(([need, component, file, note]) => (
                      <TR key={need}>
                        <TD label="نیاز" className="font-medium text-ink">{need}</TD>
                        <TD label="کامپوننت"><Code>{component}</Code></TD>
                        <TD label="مسیر" className="text-meta text-muted ltr" dir="ltr">
                          {file}
                        </TD>
                        <TD label="نکته" className="text-muted">{note}</TD>
                      </TR>
                    ))}
                  </TBody>
                </Table>

                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                    <Sub>ترتیب تصمیم</Sub>
                    <ol className="list-decimal space-y-1.5 pe-5 text-sm text-subtle">
                      <li>آیا کامپوننت موجود این نیاز را پوشش می‌دهد؟ از همان استفاده کن.</li>
                      <li>اگر variant کم است، variant را به کامپوننت اضافه کن، نه کپی.</li>
                      <li>اگر الگوی تازه است، اول در Styleguide بساز و مستند کن.</li>
                      <li>اگر داده/API نیست، صریح «نمونه» یا «در دسترس نیست» بنویس.</li>
                    </ol>
                  </div>
                  <div className="rounded-xl border border-danger p-4">
                    <Sub>ممنوع</Sub>
                    <ul className="space-y-1.5 text-sm text-subtle">
                      <li>• مودال، جدول، تول‌تیپ یا Toast سفارشی.</li>
                      <li>• کتابخانهٔ UI جدید یا CDN.</li>
                      <li>• رنگ hard-code و اندازهٔ inline.</li>
                      <li>• آمار و اعلان ساختگی بدون برچسب.</li>
                    </ul>
                  </div>
                </div>
              </Section>

              <Section
                id="recipe"
                title="دستور ساخت صفحهٔ جدید"
                tag="مرجع"
                description="این ترتیب را دنبال کنید تا صفحه از روز اول با پوسته، تایپوگرافی و حالت‌ها هماهنگ باشد."
              >
                <div className="grid gap-4 lg:grid-cols-2">
                  <div className="min-w-0">
                    <Sub>۱. اسکلت</Sub>
                    <pre
                      dir="ltr"
                      className="overflow-x-auto rounded-lg border border-borderSubtle bg-surfaceSubtle p-4 text-left font-mono text-xs leading-relaxed text-ink"
                    >
{`<ContentContainer>
  <PageHeader
    title="مدیریت اسناد"
    description="…"
    actions={<Button icon={PlusIcon}>بارگذاری</Button>}
  />

  <section className="mt-6 space-y-4">
    {/* loading / empty / error / success */}
  </section>
</ContentContainer>`}
                    </pre>
                  </div>
                  <div className="min-w-0">
                    <Sub>۲. چک‌لیست قبل از merge</Sub>
                    <ul className="space-y-2 text-sm leading-relaxed text-subtle">
                      {[
                        'npm run build بدون خطا.',
                        'بررسی ۳۶۰ / ۷۶۸ / ۱۰۲۴ / ۱۲۸۰ / ۱۴۴۰.',
                        'دارک‌مود همان صفحه.',
                        'Tab و Enter و Esc برای همهٔ اکشن‌ها.',
                        'چهار حالت loading/empty/error/success.',
                        'بدون متن فارسی زیر ۱۲px و بدون رنگ hard-code.',
                        'اسکرین‌شات قبل/بعد در docs/ui/roadmap/.',
                        'کامیت با پیام ui(<area>): <change>.',
                      ].map((item) => (
                        <li key={item} className="flex items-start gap-2">
                          <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-hidden="true" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                <div className="mt-5 rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                  <Sub>۳. الگوهای آمادهٔ صفحه</Sub>
                  <div className="grid gap-2 text-sm text-subtle sm:grid-cols-2">
                    <p>• فهرست + فیلتر: <Code>PageHeader</Code> + <Code>SegmentedControl</Code> + <Code>Table</Code></p>
                    <p>• فرم تک‌ستونه: <Code>ContentContainer narrow</Code> + <Code>Field</Code></p>
                    <p>• جزئیات ردیف: <Code>Table</Code> + <Code>Modal</Code>/Drawer</p>
                    <p>• تنظیمات: ناوبری بخش‌ها + <Code>Toggle</Code>/<Code>Slider</Code></p>
                    <p>• چت: <Code>ContentContainer wide</Code> + هدر مکالمه</p>
                    <p>• داشبورد: <Code>Card</Code> + <Code>BarChart</Code> + <Code>EmptyState</Code></p>
                  </div>
                </div>

                <p className="mt-4 text-sm leading-relaxed text-muted">
                  مرجع نهایی: این صفحه + <Code>docs/ui/roadmap/</Code>. اگر جایی بین کد و این صفحه اختلاف بود،
                  اول این صفحه را به‌روز کنید تا اختلاف از بین برود؛ Styleguide باید همیشه صادق باشد.
                </p>
              </Section>
            </div>

            <footer className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-borderSubtle py-4 text-meta text-muted">
              <p>Styleguide زنده — فاز ۰.۶ · KNTU Agentic RAG</p>
              <a href="#top" className="rounded-md px-2 py-1 font-medium text-primary ui-hover-surface">
                بازگشت به بالا
              </a>
            </footer>
          </div>
        </div>
      </main>
    </div>
  )
}
