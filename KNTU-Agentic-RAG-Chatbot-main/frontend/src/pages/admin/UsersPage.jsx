import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  ArrowPathIcon,
  CheckCircleIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ExclamationTriangleIcon,
  FunnelIcon,
  InboxIcon,
  KeyIcon,
  LockClosedIcon,
  MagnifyingGlassIcon,
  PencilSquareIcon,
  ShieldCheckIcon,
  TrashIcon,
  UserGroupIcon,
  UserMinusIcon,
  UserPlusIcon,
  UsersIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import DropdownMenu from '../../components/ui/DropdownMenu'
import EmptyState from '../../components/ui/EmptyState'
import Modal from '../../components/ui/Modal'
import Table, { TBody, TD, TH, THead, TR, TableEmpty } from '../../components/ui/Table'
import { Field, Input, Select } from '../../components/ui/Field'
import Skeleton, { SkeletonTable } from '../../components/ui/Skeleton'
import UserDetailsDrawer, { formatDateTime } from '../../components/admin/UserDetailsDrawer'
import UserFormModal from '../../components/admin/UserFormModal'
import PasswordResetDialog from '../../components/admin/PasswordResetDialog'
import { withFacultyOptions } from '../../data/faculties'
import useResource from '../../hooks/useResource'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import * as adminService from '../../services/adminService'

const PAGE_SIZE = 8
const ROLE_OPTIONS = [
  { value: 'all', label: 'همهٔ نقش‌ها' },
  { value: 'admin', label: 'مسئولان آموزش' },
  { value: 'student', label: 'دانشجویان' },
]
const STATUS_OPTIONS = [
  { value: 'all', label: 'همهٔ وضعیت‌ها' },
  { value: 'active', label: 'فعال' },
  { value: 'inactive', label: 'غیرفعال' },
]
const AVATAR_TONES = [
  'bg-teal-600 text-white dark:bg-teal-500 dark:text-teal-950',
  'bg-indigo-600 text-white dark:bg-indigo-400 dark:text-indigo-950',
  'bg-rose-600 text-white dark:bg-rose-400 dark:text-rose-950',
  'bg-amber-600 text-white dark:bg-amber-400 dark:text-amber-950',
  'bg-sky-600 text-white dark:bg-sky-400 dark:text-sky-950',
  'bg-emerald-600 text-white dark:bg-emerald-400 dark:text-emerald-950',
]

function faNumber(value) {
  return String(value ?? '').replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[Number(digit)])
}

function avatarTone(username = '') {
  let hash = 0
  for (let index = 0; index < username.length; index += 1) {
    hash = (hash + username.charCodeAt(index)) % AVATAR_TONES.length
  }
  return AVATAR_TONES[hash]
}

function readFilters(searchParams) {
  const role = searchParams.get('role')
  const status = searchParams.get('status')
  return {
    q: searchParams.get('q') || '',
    role: ['all', 'admin', 'student'].includes(role) ? role : 'all',
    faculty: searchParams.get('faculty') || '',
    status: ['all', 'active', 'inactive'].includes(status) ? status : 'all',
    page: Math.max(1, Number(searchParams.get('page') || 1) || 1),
  }
}

function hasActiveFilters(filters) {
  return (
    Boolean(filters.q) ||
    filters.role !== 'all' ||
    Boolean(filters.faculty) ||
    filters.status !== 'all'
  )
}

function roleLevelLabel(user) {
  if (user.role !== 'admin') return null
  return user.admin_level === 'super' ? 'مدیر کل سامانه' : 'مسئول دانشکده'
}

function StatCard({ icon: Icon, label, value, tone = 'primary', loading, testId }) {
  const tones = {
    primary: 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight',
    success: 'bg-success/10 text-success',
    info: 'bg-info/10 text-info',
    warning: 'bg-warning/10 text-warning',
  }
  return (
    <div className="rounded-xl border border-borderSubtle bg-surface p-3.5">
      <div className="flex items-center justify-between gap-2">
        <p className="text-meta text-muted">{label}</p>
        <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ${tones[tone]}`}>
          <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
        </span>
      </div>
      {loading ? (
        <Skeleton className="mt-2 h-7 w-14" />
      ) : (
        <p className="mt-1 text-2xl font-bold tabular-nums text-ink" data-testid={testId}>
          {faNumber(value)}
        </p>
      )}
    </div>
  )
}

function Pagination({ page, pages, total, onChange }) {
  if (pages <= 1) {
    return (
      <p className="px-1 py-2 text-meta text-muted" data-testid="users-pagination">
        {faNumber(total)} کاربر · یک صفحه
      </p>
    )
  }
  return (
    <div
      className="flex flex-wrap items-center justify-between gap-2 px-1 py-2"
      data-testid="users-pagination"
    >
      <p className="text-meta text-muted">
        صفحهٔ {faNumber(page)} از {faNumber(pages)} · {faNumber(total)} کاربر
      </p>
      <div className="flex items-center gap-2">
        <Button variant="ghost" onClick={() => onChange(page - 1)} disabled={page <= 1}>
          <ChevronRightIcon className="h-[18px] w-[18px]" aria-hidden="true" />
          قبلی
        </Button>
        <Button variant="ghost" onClick={() => onChange(page + 1)} disabled={page >= pages}>
          بعدی
          <ChevronLeftIcon className="h-[18px] w-[18px]" aria-hidden="true" />
        </Button>
      </div>
    </div>
  )
}

export default function UsersPage() {
  const { currentUser } = useAuth()
  const toast = useToast()
  const [searchParams, setSearchParams] = useSearchParams()
  const filters = useMemo(() => readFilters(searchParams), [searchParams])

  const [searchInput, setSearchInput] = useState(filters.q)
  const [selected, setSelected] = useState([])
  const [formOpen, setFormOpen] = useState(false)
  const [formMode, setFormMode] = useState('create')
  const [formUser, setFormUser] = useState(null)
  const [detailUser, setDetailUser] = useState(null)
  const [pwUser, setPwUser] = useState(null)
  const [deleteUser, setDeleteUser] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [bulkAction, setBulkAction] = useState(null)
  const [bulkRunning, setBulkRunning] = useState(false)
  const [bulkResult, setBulkResult] = useState(null)
  const [togglingUser, setTogglingUser] = useState(null)

  const stats = useResource(() => adminService.getUsers(), [])
  const list = useResource(() => adminService.getUsers(), [])

  const isSuper = currentUser?.admin_level === 'super'

  const refresh = useCallback(() => {
    stats.reload()
    list.reload()
  }, [stats, list])

  useEffect(() => {
    setSearchInput(filters.q)
  }, [filters.q])

  const setParam = useCallback(
    (key, value, { replace = false } = {}) => {
      setSearchParams(
        (previous) => {
          const next = new URLSearchParams(previous)
          if (value == null || value === '' || value === 'all') next.delete(key)
          else next.set(key, String(value))
          if (key !== 'page') next.delete('page')
          return next
        },
        { replace }
      )
    },
    [setSearchParams]
  )

  useEffect(() => {
    const current = filters.q
    const next = searchInput.trim()
    if (next === current) return undefined
    const timer = window.setTimeout(() => setParam('q', next || null, { replace: true }), 350)
    return () => window.clearTimeout(timer)
  }, [searchInput, filters.q, setParam])

  useEffect(() => {
    setSelected([])
  }, [filters.q, filters.role, filters.faculty, filters.status, filters.page])

  const allUsers = list.data || []
  const facultyOptions = useMemo(
    () => withFacultyOptions([...allUsers.map((user) => user.faculty).filter(Boolean), filters.faculty]),
    [allUsers, filters.faculty]
  )

  const filtered = useMemo(() => {
    const query = filters.q.trim().toLowerCase()
    return allUsers.filter((user) => {
      if (filters.role !== 'all' && user.role !== filters.role) return false
      if (filters.faculty && user.faculty !== filters.faculty) return false
      if (filters.status === 'active' && !user.active) return false
      if (filters.status === 'inactive' && user.active) return false
      if (!query) return true
      return [user.name, user.username, user.email, user.id_code, user.faculty]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(query))
    })
  }, [allUsers, filters])

  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const page = Math.min(filters.page, pages)
  const pageUsers = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)
  const visibleUsernames = pageUsers.map((user) => user.username)

  const canModify = useCallback(
    (user) => {
      if (!user) return false
      if (user.role === 'admin') return isSuper
      return true
    },
    [isSuper]
  )
  const isSelf = useCallback(
    (user) => user?.username === currentUser?.username,
    [currentUser?.username]
  )
  const canSelect = useCallback(
    (user) => canModify(user) && !isSelf(user),
    [canModify, isSelf]
  )

  const selectableVisible = pageUsers.filter(canSelect)
  const allVisibleSelected =
    selectableVisible.length > 0 &&
    selectableVisible.every((user) => selected.includes(user.username))

  const toggleSelect = (username) => {
    setSelected((previous) =>
      previous.includes(username)
        ? previous.filter((item) => item !== username)
        : [...previous, username]
    )
  }

  const toggleSelectAll = () => {
    setSelected((previous) => {
      if (allVisibleSelected) {
        return previous.filter((username) => !visibleUsernames.includes(username))
      }
      return Array.from(new Set([...previous, ...selectableVisible.map((user) => user.username)]))
    })
  }

  const openCreate = () => {
    setFormMode('create')
    setFormUser(null)
    setFormOpen(true)
  }
  const openEdit = (user) => {
    setDetailUser(null)
    setFormMode('edit')
    setFormUser(user)
    setFormOpen(true)
  }

  const handleToggleActive = async (user) => {
    setTogglingUser(user.username)
    try {
      await adminService.updateUser(user.username, { active: !user.active })
      toast.success(user.active ? `«${user.name}» غیرفعال شد` : `«${user.name}» فعال شد`)
      setDetailUser((current) =>
        current?.username === user.username ? { ...current, active: !user.active } : current
      )
      refresh()
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'تغییر وضعیت ناموفق بود')
    } finally {
      setTogglingUser(null)
    }
  }

  const confirmDelete = async () => {
    if (!deleteUser) return
    setDeleting(true)
    try {
      await adminService.deleteUser(deleteUser.username)
      toast.success('کاربر حذف شد')
      setSelected((previous) => previous.filter((username) => username !== deleteUser.username))
      setDeleteUser(null)
      refresh()
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'حذف ناموفق بود')
    } finally {
      setDeleting(false)
    }
  }

  const selectedUsers = useMemo(
    () => allUsers.filter((user) => selected.includes(user.username)),
    [allUsers, selected]
  )

  const runBulkAction = async () => {
    if (!bulkAction || selectedUsers.length === 0) return
    setBulkRunning(true)
    const targets = selectedUsers
    const settled = await Promise.allSettled(
      targets.map((user) => {
        if (bulkAction === 'activate') {
          return adminService.updateUser(user.username, { active: true })
        }
        if (bulkAction === 'deactivate') {
          return adminService.updateUser(user.username, { active: false })
        }
        return adminService.deleteUser(user.username)
      })
    )
    const results = targets.map((user, index) => {
      const outcome = settled[index]
      return {
        username: user.username,
        name: user.name,
        ok: outcome.status === 'fulfilled',
        message:
          outcome.status === 'fulfilled'
            ? bulkAction === 'delete'
              ? 'حذف شد'
              : bulkAction === 'activate'
                ? 'فعال شد'
                : 'غیرفعال شد'
            : outcome.reason?.response?.data?.detail || 'خطای نامشخص',
      }
    })
    const failed = results.filter((result) => !result.ok)
    setBulkResult({ action: bulkAction, results })
    setBulkAction(null)
    setSelected([])
    setBulkRunning(false)
    if (failed.length === 0) {
      toast.success(`عملیات برای ${faNumber(results.length)} کاربر انجام شد`)
    } else {
      toast.error(`${faNumber(results.length - failed.length)} موفق · ${faNumber(failed.length)} ناموفق`)
    }
    refresh()
  }

  const clearFilters = () => setSearchParams(new URLSearchParams())

  const statsData = stats.data
  const totalUsers = statsData?.length ?? 0
  const adminCount = statsData?.filter((user) => user.role === 'admin').length ?? 0
  const studentCount = statsData?.filter((user) => user.role === 'student').length ?? 0
  const activeCount = statsData?.filter((user) => user.active).length ?? 0
  const activeFilters = hasActiveFilters(filters)

  const bulkCopy = {
    activate: {
      title: 'فعال کردن گروهی کاربران',
      message: `${faNumber(selectedUsers.length)} کاربر انتخاب‌شده فعال می‌شوند و می‌توانند وارد سامانه شوند.`,
      confirmLabel: 'فعال کردن',
      danger: false,
    },
    deactivate: {
      title: 'غیرفعال کردن گروهی کاربران',
      message: `${faNumber(selectedUsers.length)} کاربر انتخاب‌شده غیرفعال می‌شوند. سابقهٔ پرسش‌هایشان حفظ می‌شود اما اجازهٔ ورود ندارند.`,
      confirmLabel: 'غیرفعال کردن',
      danger: false,
    },
    delete: {
      title: 'حذف گروهی کاربران',
      message: `${faNumber(selectedUsers.length)} حساب انتخاب‌شده برای همیشه حذف می‌شوند. این عملیات قابل بازگشت نیست.`,
      confirmLabel: 'حذف',
      danger: true,
    },
  }

  return (
    <ContentContainer size="wide" className="space-y-6" data-testid="users-page">
      <PageHeader
        title="مدیریت کاربران"
        breadcrumb="کاربران سامانه"
        description="افزودن، ویرایش و کنترل دسترسی کاربران دانشجو و کارشناسان آموزش."
        actions={[
          {
            label: isSuper ? 'کاربر جدید' : 'دانشجوی جدید',
            icon: UserPlusIcon,
            onClick: openCreate,
            variant: 'primary',
          },
        ]}
      />

      <section aria-label="آمار کاربران" data-testid="users-stats">
        {stats.error ? (
          <div
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warning/30 bg-warning/5 px-4 py-3"
            data-testid="users-stats-error"
          >
            <p className="flex items-center gap-2 text-sm text-ink">
              <ExclamationTriangleIcon className="h-[18px] w-[18px] text-warning" aria-hidden="true" />
              آمار کاربران دریافت نشد؛ جدول پایین مستقل از این بخش است.
            </p>
            <Button variant="ghost" onClick={stats.reload}>
              <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              تلاش دوباره
            </Button>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard
              icon={UsersIcon}
              label="کل کاربران"
              value={totalUsers}
              loading={stats.loading && !statsData}
              testId="users-stat-total"
            />
            <StatCard
              icon={ShieldCheckIcon}
              label="مسئولان آموزش"
              value={adminCount}
              tone="info"
              loading={stats.loading && !statsData}
              testId="users-stat-admins"
            />
            <StatCard
              icon={UserGroupIcon}
              label="دانشجویان"
              value={studentCount}
              tone="success"
              loading={stats.loading && !statsData}
              testId="users-stat-students"
            />
            <StatCard
              icon={CheckCircleIcon}
              label="فعال"
              value={activeCount}
              tone="warning"
              loading={stats.loading && !statsData}
              testId="users-stat-active"
            />
          </div>
        )}
      </section>

      {!isSuper && (
        <div className="flex items-start gap-2 rounded-lg border border-kntu-navyLight/30 bg-kntu-navyLight/10 px-3 py-2.5 text-meta text-subtle">
          <LockClosedIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <p className="leading-relaxed">
            با سطح <span className="font-medium">مسئول آموزش دانشکده</span> وارد شده‌اید؛ ویرایش حساب سایر
            مسئولان آموزش فقط برای <span className="font-medium">مدیر کل سامانه</span> امکان‌پذیر است.
          </p>
        </div>
      )}

      <div className="rounded-xl border border-borderSubtle bg-surface p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <FunnelIcon className="h-[18px] w-[18px] text-primary" aria-hidden="true" />
            فیلترها
            {activeFilters && (
              <span className="rounded-full bg-kntu-navy/10 px-2 py-0.5 text-meta text-primary dark:bg-kntu-navyLight/15">
                فعال
              </span>
            )}
          </h2>
          {activeFilters && (
            <Button variant="ghost" onClick={clearFilters} data-testid="users-clear-filters">
              <XMarkIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              پاک کردن فیلترها
            </Button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-12">
          <Field label="جستجو" className="xl:col-span-4">
            <Input
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="نام، نام کاربری، ایمیل یا شناسه…"
              icon={MagnifyingGlassIcon}
              data-testid="users-search"
            />
          </Field>
          <Field label="نقش" className="xl:col-span-2">
            <Select
              value={filters.role}
              onChange={(event) => setParam('role', event.target.value)}
              data-testid="users-filter-role"
            >
              {ROLE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="دانشکده" className="xl:col-span-3">
            <Select
              value={filters.faculty}
              onChange={(event) => setParam('faculty', event.target.value)}
              data-testid="users-filter-faculty"
            >
              <option value="">همهٔ دانشکده‌ها</option>
              {facultyOptions.map((faculty) => (
                <option key={faculty} value={faculty}>
                  {faculty}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="وضعیت" className="xl:col-span-2">
            <Select
              value={filters.status}
              onChange={(event) => setParam('status', event.target.value)}
              data-testid="users-filter-status"
            >
              {STATUS_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      </div>

      <div className="rounded-xl border border-borderSubtle bg-surface p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink">
            فهرست کاربران <span className="font-normal text-muted">({faNumber(filtered.length)})</span>
          </h2>
          <p className="text-meta text-muted">فیلترها و صفحه در آدرس ذخیره می‌شوند.</p>
        </div>

        <div data-testid="users-list">
          {list.loading && !list.data ? (
            <SkeletonTable rows={6} columns={7} />
          ) : list.error ? (
            <div data-testid="users-error">
              <EmptyState
                icon={ExclamationTriangleIcon}
                title="فهرست کاربران دریافت نشد"
                description="اتصال به سرور را بررسی کنید. آمار بالای صفحه مستقل از این بخش بارگذاری می‌شود."
                action={
                  <Button variant="primary" onClick={list.reload}>
                    <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                    تلاش دوباره
                  </Button>
                }
              />
            </div>
          ) : filtered.length === 0 ? (
            <div data-testid="users-empty">
              <EmptyState
                icon={InboxIcon}
                title={activeFilters ? 'کاربری با این فیلتر پیدا نشد' : 'هنوز کاربری ثبت نشده'}
                description={
                  activeFilters
                    ? 'عبارت جستجو را کوتاه‌تر کنید یا فیلترها را پاک کنید.'
                    : 'برای شروع، نخستین دانشجو یا مسئول آموزش را ایجاد کنید.'
                }
                action={
                  <>
                    {activeFilters && (
                      <Button variant="ghost" onClick={clearFilters}>
                        پاک کردن فیلترها
                      </Button>
                    )}
                    <Button variant="primary" onClick={openCreate}>
                      <UserPlusIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                      کاربر جدید
                    </Button>
                  </>
                }
              />
            </div>
          ) : (
            <>
              <Table
                mobileCards
                ariaLabel="فهرست کاربران سامانه"
                className="border-0 md:border"
              >
                <THead>
                  <TR className="h-11">
                    <TH className="w-12 pe-0">
                      <input
                        type="checkbox"
                        checked={allVisibleSelected}
                        onChange={toggleSelectAll}
                        disabled={selectableVisible.length === 0}
                        className="h-4 w-4 rounded border-border text-primary focus:ring-kntu-navy"
                        aria-label="انتخاب همهٔ کاربران قابل‌مدیریت در این صفحه"
                        data-testid="users-select-all"
                      />
                    </TH>
                    <TH>کاربر</TH>
                    <TH>نقش</TH>
                    <TH>دانشکده</TH>
                    <TH>آخرین ورود</TH>
                    <TH numeric>پرسش</TH>
                    <TH>وضعیت</TH>
                    <TH className="text-end">عملیات</TH>
                  </TR>
                </THead>
                <TBody>
                  {pageUsers.length === 0 ? (
                    <TableEmpty colSpan={8} title="کاربری در این صفحه نیست" />
                  ) : (
                    pageUsers.map((user) => {
                      const editable = canModify(user)
                      const selectable = canSelect(user)
                      const self = isSelf(user)
                      const tone = avatarTone(user.username)
                      const level = roleLevelLabel(user)
                      return (
                        <TR
                          key={user.username}
                          selected={selected.includes(user.username)}
                          onClick={() => setDetailUser(user)}
                          data-testid={`users-row-${user.username}`}
                        >
                          <TD label="" className="w-12 pe-0">
                            <input
                              type="checkbox"
                              checked={selected.includes(user.username)}
                              disabled={!selectable}
                              onClick={(event) => event.stopPropagation()}
                              onChange={() => toggleSelect(user.username)}
                              className="h-4 w-4 rounded border-border text-primary focus:ring-kntu-navy disabled:opacity-40"
                              aria-label={`انتخاب ${user.name || user.username}`}
                              data-testid={`users-select-${user.username}`}
                            />
                          </TD>

                          <TD label="" className="min-w-0">
                            <div className="flex min-w-0 items-start gap-2.5 text-start">
                              <span
                                className={`grid h-9 w-9 shrink-0 place-items-center rounded-full text-sm font-bold ${tone}`}
                                aria-hidden="true"
                              >
                                {(user.name || user.username || '?').trim().charAt(0)}
                              </span>
                              <div className="min-w-0">
                                <p className="max-w-[16rem] truncate font-medium text-ink">
                                  {user.name || user.username}
                                </p>
                                <p className="max-w-[16rem] truncate text-meta text-muted" dir="ltr">
                                  {user.email || `@${user.username}`}
                                </p>
                                {user.id_code && (
                                  <p className="mt-0.5 text-meta text-muted" dir="ltr">
                                    {user.id_code}
                                  </p>
                                )}
                              </div>
                            </div>
                          </TD>

                          <TD label="نقش">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge value={user.role} />
                              {level && (
                                <Badge
                                  variant={user.admin_level === 'super' ? 'warning' : 'info'}
                                  label={level}
                                />
                              )}
                            </div>
                          </TD>

                          <TD label="دانشکده">
                            <span className="block max-w-[10rem] truncate text-sm text-subtle">
                              {user.faculty || '—'}
                            </span>
                          </TD>

                          <TD label="آخرین ورود">
                            <span className="whitespace-nowrap text-sm text-subtle">
                              {formatDateTime(user.last_login_at)}
                            </span>
                          </TD>

                          <TD label="پرسش" numeric>
                            <span className="text-sm font-medium tabular-nums text-ink">
                              {faNumber(user.question_count ?? 0)}
                            </span>
                          </TD>

                          <TD label="وضعیت">
                            <Badge
                              variant={user.active ? 'success' : 'neutral'}
                              label={user.active ? 'فعال' : 'غیرفعال'}
                              dot
                            />
                          </TD>

                          <TD label="" className="justify-end">
                            <div
                              onClick={(event) => event.stopPropagation()}
                              className="flex justify-end"
                            >
                              <DropdownMenu
                                label={`گزینه‌های ${user.name || user.username}`}
                                items={[
                                  {
                                    key: 'details',
                                    label: 'مشاهدهٔ جزئیات',
                                    icon: UserGroupIcon,
                                    onClick: () => setDetailUser(user),
                                  },
                                  {
                                    key: 'edit',
                                    label: 'ویرایش کاربر',
                                    icon: PencilSquareIcon,
                                    disabled: !editable,
                                    onClick: () => openEdit(user),
                                  },
                                  {
                                    key: 'password',
                                    label: 'بازنشانی گذرواژه',
                                    icon: KeyIcon,
                                    disabled: !editable,
                                    onClick: () => setPwUser(user),
                                  },
                                  {
                                    key: 'toggle',
                                    label: togglingUser === user.username
                                      ? 'در حال تغییر…'
                                      : user.active
                                        ? 'غیرفعال کردن'
                                        : 'فعال کردن',
                                    icon: user.active ? UserMinusIcon : CheckCircleIcon,
                                    disabled: !editable || togglingUser === user.username,
                                    onClick: () => handleToggleActive(user),
                                  },
                                  { separator: true },
                                  {
                                    key: 'delete',
                                    label: self ? 'حذف خود ممکن نیست' : 'حذف کاربر',
                                    icon: TrashIcon,
                                    danger: true,
                                    disabled: !editable || self,
                                    onClick: () => setDeleteUser(user),
                                  },
                                ]}
                              />
                            </div>
                          </TD>
                        </TR>
                      )
                    })
                  )}
                </TBody>
              </Table>
              <Pagination
                page={page}
                pages={pages}
                total={filtered.length}
                onChange={(nextPage) => setParam('page', nextPage)}
              />
            </>
          )}
        </div>
      </div>

      {selected.length > 0 && (
        <div
          className="sticky bottom-4 z-30 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-kntu-navy/20 bg-surface px-4 py-3 shadow-cardHover animate-slideUp dark:border-kntu-navyLight/30"
          role="region"
          aria-label="عملیات گروهی کاربران"
          data-testid="users-bulk-bar"
        >
          <p className="text-sm font-medium text-ink">
            <span className="rounded-full bg-kntu-navy/10 px-2 py-0.5 text-primary dark:bg-kntu-navyLight/15">
              {faNumber(selected.length)}
            </span>{' '}
            کاربر انتخاب شده است
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="ghost" onClick={() => setSelected([])}>
              لغو انتخاب
            </Button>
            <Button
              variant="ghost"
              onClick={() => setBulkAction('activate')}
              disabled={bulkRunning}
              data-testid="users-bulk-activate"
            >
              <CheckCircleIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              فعال کردن
            </Button>
            <Button
              variant="ghost"
              onClick={() => setBulkAction('deactivate')}
              disabled={bulkRunning}
              data-testid="users-bulk-deactivate"
            >
              <UserMinusIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              غیرفعال کردن
            </Button>
            <Button
              variant="danger"
              onClick={() => setBulkAction('delete')}
              disabled={bulkRunning}
              data-testid="users-bulk-delete"
            >
              <TrashIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              حذف انتخاب‌شده‌ها
            </Button>
          </div>
        </div>
      )}

      <UserDetailsDrawer
        user={detailUser}
        open={detailUser != null}
        onClose={() => setDetailUser(null)}
        onEdit={openEdit}
        onResetPassword={(user) => {
          setDetailUser(null)
          setPwUser(user)
        }}
        onDelete={(user) => {
          setDetailUser(null)
          setDeleteUser(user)
        }}
        onToggleActive={handleToggleActive}
        canEdit={canModify(detailUser)}
        canDelete={canModify(detailUser) && !isSelf(detailUser)}
      />

      <UserFormModal
        open={formOpen}
        mode={formMode}
        user={formUser}
        actorIsSuper={isSuper}
        facultyOptions={facultyOptions}
        onSaved={() => refresh()}
        onClose={() => setFormOpen(false)}
      />

      <PasswordResetDialog
        open={pwUser != null}
        user={pwUser || {}}
        onClose={() => setPwUser(null)}
      />

      <ConfirmDialog
        open={deleteUser != null}
        onClose={() => setDeleteUser(null)}
        onConfirm={confirmDelete}
        title="حذف کاربر"
        message={`آیا از حذف حساب «${deleteUser?.name || deleteUser?.username}» مطمئن هستید؟ این عملیات قابل بازگشت نیست.`}
        confirmLabel="حذف"
        danger
        loading={deleting}
      />

      <ConfirmDialog
        open={bulkAction != null}
        onClose={() => {
          if (!bulkRunning) setBulkAction(null)
        }}
        onConfirm={runBulkAction}
        title={bulkAction ? bulkCopy[bulkAction].title : 'عملیات گروهی'}
        message={bulkAction ? bulkCopy[bulkAction].message : ''}
        confirmLabel={bulkAction ? bulkCopy[bulkAction].confirmLabel : 'تأیید'}
        danger={Boolean(bulkAction && bulkCopy[bulkAction].danger)}
        loading={bulkRunning}
      />

      <Modal
        open={bulkResult != null}
        onClose={() => setBulkResult(null)}
        title="نتیجهٔ عملیات گروهی"
        description={
          bulkResult
            ? `${faNumber(bulkResult.results.filter((item) => item.ok).length)} موفق · ${faNumber(
                bulkResult.results.filter((item) => !item.ok).length
              )} ناموفق`
            : undefined
        }
        footer={<Button onClick={() => setBulkResult(null)}>بستن</Button>}
      >
        <ul className="space-y-2" data-testid="users-bulk-result">
          {bulkResult?.results.map((result) => (
            <li
              key={result.username}
              className="flex items-start justify-between gap-3 rounded-lg border border-borderSubtle px-3 py-2.5"
              data-testid={`users-bulk-result-item-${result.username}`}
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-ink">{result.name || result.username}</p>
                <p className="truncate text-meta text-muted" dir="ltr">
                  @{result.username}
                </p>
              </div>
              <Badge
                variant={result.ok ? 'success' : 'danger'}
                label={result.ok ? result.message : `ناموفق: ${result.message}`}
                dot
              />
            </li>
          ))}
        </ul>
      </Modal>
    </ContentContainer>
  )
}
