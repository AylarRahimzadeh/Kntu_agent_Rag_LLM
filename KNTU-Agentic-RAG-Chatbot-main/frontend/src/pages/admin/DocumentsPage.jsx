import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  ArrowDownTrayIcon,
  ArrowPathIcon,
  ArrowUpTrayIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  CircleStackIcon,
  ClockIcon,
  ExclamationTriangleIcon,
  FunnelIcon,
  InboxIcon,
  MagnifyingGlassIcon,
  TrashIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Badge from '../../components/ui/Badge'
import EmptyState from '../../components/ui/EmptyState'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import { Field, Input, Select } from '../../components/ui/Field'
import Skeleton, { SkeletonTable } from '../../components/ui/Skeleton'
import DocumentTable from '../../components/admin/DocumentTable'
import DocumentDetailsDrawer from '../../components/admin/DocumentDetailsDrawer'
import DocumentMetadataModal from '../../components/admin/DocumentMetadataModal'
import DocumentUploadModal from '../../components/admin/DocumentUploadModal'
import ReindexBanner from '../../components/admin/ReindexBanner'
import useResource from '../../hooks/useResource'
import { useToast } from '../../context/ToastContext'
import * as documentService from '../../services/documentService'

const PAGE_SIZE = 10
const DEFAULT_SORT = 'date_desc'
const STATUS_OPTIONS = [
  { value: 'all', label: 'همهٔ وضعیت‌ها' },
  { value: 'indexed', label: 'ایندکس‌شده' },
  { value: 'pending', label: 'در انتظار' },
  { value: 'error', label: 'خطا' },
]
const TYPE_OPTIONS = [
  { value: 'all', label: 'همهٔ انواع' },
  { value: 'markdown', label: 'Markdown' },
  { value: 'pdf', label: 'PDF' },
]
const SORT_OPTIONS = [
  { value: 'date_desc', label: 'جدیدترین بارگذاری' },
  { value: 'date_asc', label: 'قدیمی‌ترین بارگذاری' },
  { value: 'name_asc', label: 'نام (الفبا)' },
  { value: 'name_desc', label: 'نام (معکوس)' },
  { value: 'year_desc', label: 'سال تصویب (نزولی)' },
  { value: 'year_asc', label: 'سال تصویب (صعودی)' },
  { value: 'size_desc', label: 'بزرگ‌ترین حجم' },
]

function toFa(value) {
  return String(value ?? '').replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[Number(digit)])
}

function readFilters(searchParams) {
  return {
    status: searchParams.get('status') || 'all',
    type: searchParams.get('type') || 'all',
    year: searchParams.get('year') || '',
    search: searchParams.get('search') || '',
    sort: searchParams.get('sort') || DEFAULT_SORT,
    page: Math.max(1, Number(searchParams.get('page') || 1) || 1),
  }
}

function toApiParams(filters, { withPage = true } = {}) {
  const params = {
    status: filters.status === 'all' ? undefined : filters.status,
    type: filters.type === 'all' ? undefined : filters.type,
    year: filters.year || undefined,
    search: filters.search || undefined,
    sort: filters.sort === DEFAULT_SORT ? undefined : filters.sort,
  }
  if (withPage) {
    params.page = filters.page
    params.page_size = PAGE_SIZE
  }
  return params
}

function hasActiveFilters(filters) {
  return (
    filters.status !== 'all' ||
    filters.type !== 'all' ||
    Boolean(filters.year) ||
    Boolean(filters.search) ||
    filters.sort !== DEFAULT_SORT
  )
}

function StatCard({ icon: Icon, label, value, tone = 'primary', hint, loading }) {
  const tones = {
    primary: 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight',
    success: 'bg-success/10 text-success',
    warning: 'bg-warning/10 text-warning',
    danger: 'bg-danger/10 text-danger',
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
        <Skeleton className="mt-2 h-7 w-16" />
      ) : (
        <p className="mt-1 text-2xl font-bold text-ink" data-testid={`documents-stat-${tone}`}>
          {toFa(value)}
        </p>
      )}
      {hint && <p className="mt-0.5 text-meta text-muted">{hint}</p>}
    </div>
  )
}

function Pagination({ page, pages, total, onChange }) {
  if (pages <= 1) {
    return (
      <p className="px-1 py-2 text-meta text-muted" data-testid="documents-pagination">
        {toFa(total)} سند · یک صفحه
      </p>
    )
  }
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 px-1 py-2" data-testid="documents-pagination">
      <p className="text-meta text-muted">
        صفحهٔ {toFa(page)} از {toFa(pages)} · {toFa(total)} سند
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

export default function DocumentsPage({ embedded = false }) {
  const toast = useToast()
  const [searchParams, setSearchParams] = useSearchParams()
  const filters = useMemo(() => readFilters(searchParams), [searchParams])
  const queryKey = searchParams.toString()

  const [searchInput, setSearchInput] = useState(filters.search)
  const [selectedIds, setSelectedIds] = useState([])
  const [previewDoc, setPreviewDoc] = useState(null)
  const [metadataDoc, setMetadataDoc] = useState(null)
  const [deleteDoc, setDeleteDoc] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [processingId, setProcessingId] = useState(null)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [uploadQuick, setUploadQuick] = useState(false)
  const [showReindex, setShowReindex] = useState(false)
  const [reindexing, setReindexing] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [bulkDelete, setBulkDelete] = useState(null)
  const [bulkDeleting, setBulkDeleting] = useState(false)
  const [bulkReindexing, setBulkReindexing] = useState(false)
  const [reindexPending, setReindexPending] = useState(false)

  const stats = useResource(() => documentService.getDocumentStats(), [])
  const list = useResource(
    () => documentService.listDocuments(toApiParams(filters)),
    [queryKey]
  )

  const loadReindexStatus = useCallback(() => {
    documentService
      .getReindexStatus()
      .then((status) => setReindexPending(Boolean(status.pending_reindex && status.document_count > 0)))
      .catch(() => setReindexPending(false))
  }, [])

  useEffect(() => {
    loadReindexStatus()
  }, [loadReindexStatus])

  useEffect(() => {
    setSearchInput(filters.search)
    // The URL is the source of truth after back/forward navigation.
  }, [filters.search])

  // Roadmap 4.1: the Command Palette deep-links to the existing quick upload
  // modal. Consume the one-shot flag so refresh/back does not reopen it.
  useEffect(() => {
    if (searchParams.get('upload') !== '1') return
    setUploadQuick(true)
    setUploadOpen(true)
    const next = new URLSearchParams(searchParams)
    next.delete('upload')
    setSearchParams(next, { replace: true })
  }, [searchParams, setSearchParams])

  useEffect(() => {
    setSelectedIds([])
  }, [queryKey])

  const setParam = useCallback(
    (key, value, { replace = false } = {}) => {
      setSearchParams(
        (previous) => {
          const next = new URLSearchParams(previous)
          if (value === null || value === '' || value === 'all') next.delete(key)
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
    const current = filters.search
    const next = searchInput.trim()
    if (next === current) return undefined
    const timer = window.setTimeout(() => setParam('search', next || null), 350)
    return () => window.clearTimeout(timer)
  }, [searchInput, filters.search, setParam])

  const refreshAll = () => {
    list.reload()
    stats.reload()
    loadReindexStatus()
  }

  const handleUploaded = () => {
    refreshAll()
  }

  const handleMetadataSaved = () => {
    refreshAll()
    setMetadataDoc(null)
  }

  const handleReprocess = async (doc) => {
    setProcessingId(doc.id)
    try {
      const updated = await documentService.reprocessDocument(doc.id)
      toast.success(`سند «${doc.original_name}» بازایندکس شد`)
      if (updated?.status === 'error') {
        toast.error('ایندکس سند ناموفق بود؛ وضعیت ردیف را بررسی کنید')
      }
      refreshAll()
    } catch {
      toast.error('بازایندکس ناموفق بود')
    } finally {
      setProcessingId(null)
    }
  }

  const confirmReindex = async () => {
    setReindexing(true)
    try {
      const res = await documentService.reindexAll()
      if (res?.note) {
        toast.info('موتور ریموت متصل نیست — چیزی بازسازی نشد')
      } else {
        const { indexed = 0, total = 0, failed = 0 } = res || {}
        if (total === 0) toast.info('سند قابل‌ایندکسی (.md) برای بازسازی یافت نشد')
        else if (failed > 0)
          toast.error(`${indexed} از ${total} سند ری‌ایندکس شد؛ ${failed} مورد ناموفق بود`)
        else toast.success(`${indexed} سند با موفقیت دوباره ایندکس شد`)
      }
      refreshAll()
    } catch {
      toast.error('بازسازی ایندکس ناموفق بود')
    } finally {
      setReindexing(false)
      setShowReindex(false)
    }
  }

  const confirmDelete = async () => {
    setDeleting(true)
    try {
      await documentService.deleteDocument(deleteDoc.id)
      toast.success('سند حذف شد')
      setDeleteDoc(null)
      refreshAll()
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'حذف ناموفق بود')
    } finally {
      setDeleting(false)
    }
  }

  const confirmBulkDelete = async () => {
    if (!bulkDelete?.ids?.length) return
    setBulkDeleting(true)
    try {
      const res = await documentService.deleteDocuments(bulkDelete.ids)
      const deletedIds = res?.deleted_ids || []
      const failed = res?.failed_count || 0
      setSelectedIds((prev) => prev.filter((id) => !deletedIds.includes(id)))
      if (failed) {
        toast.error(
          `${deletedIds.length} سند حذف شد؛ ${failed} سند به دلیل خطا در حذف از موتور RAG باقی ماند`
        )
      } else {
        toast.success(`${deletedIds.length} سند از پنل و موتور RAG حذف شد`)
      }
      setBulkDelete(null)
      refreshAll()
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'حذف گروهی ناموفق بود')
    } finally {
      setBulkDeleting(false)
    }
  }

  const requestDeleteAll = async () => {
    try {
      const ids = await documentService.getDocumentIds()
      if (!ids.length) {
        toast.info('سندی برای حذف وجود ندارد')
        return
      }
      setBulkDelete({ ids, mode: 'all' })
    } catch {
      toast.error('دریافت فهرست اسناد برای حذف ناموفق بود')
    }
  }

  const handleBulkReindex = async () => {
    if (!selectedIds.length) return
    setBulkReindexing(true)
    try {
      const res = await documentService.bulkReindexDocuments(selectedIds)
      if (res?.failed_count) {
        toast.error(
          `${res.indexed || 0} سند بازایندکس شد؛ ${res.failed_count} مورد ناموفق بود`
        )
      } else {
        toast.success(`${res?.indexed ?? selectedIds.length} سند بازایندکس شد`)
      }
      setSelectedIds([])
      refreshAll()
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'بازایندکس گروهی ناموفق بود')
    } finally {
      setBulkReindexing(false)
    }
  }

  const handleExport = async () => {
    setExporting(true)
    try {
      const { blob } = await documentService.exportDocumentsCsv(
        toApiParams(filters, { withPage: false })
      )
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = 'documents.csv'
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      URL.revokeObjectURL(url)
      toast.success('خروجی CSV آماده شد')
    } catch {
      toast.error('خروجی CSV ناموفق بود')
    } finally {
      setExporting(false)
    }
  }

  const documents = list.data?.items || []
  const visibleIds = documents.map((doc) => doc.id)
  const allVisibleSelected =
    visibleIds.length > 0 && visibleIds.every((id) => selectedIds.includes(id))
  const total = list.data?.total ?? stats.data?.total ?? 0
  const activeFilters = hasActiveFilters(filters)

  const handleToggleSelect = (id) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    )
  }

  const handleToggleSelectAll = () => {
    setSelectedIds((prev) => {
      if (allVisibleSelected) return prev.filter((id) => !visibleIds.includes(id))
      return Array.from(new Set([...prev, ...visibleIds]))
    })
  }

  const clearFilters = () => {
    setSearchParams(new URLSearchParams())
  }

  const openUpload = (quick = false) => {
    setUploadQuick(quick)
    setUploadOpen(true)
  }

  const statsData = stats.data
  const years = statsData?.years || []

  return (
    <ContentContainer
      bare={embedded}
      size="wide"
      className={embedded ? 'space-y-5' : 'space-y-6'}
    >
      {!embedded && (
        <PageHeader
          title="مدیریت اسناد"
          breadcrumb="دانش / مدیریت اسناد"
          description="آمار پایگاه دانش، مسیر رسمی الحاق آیین‌نامه و مدیریت فایل‌ها با فیلترهای قابل‌اشتراک."
          actions={[
            {
              label: 'بارگذاری سند',
              icon: ArrowUpTrayIcon,
              variant: 'primary',
              onClick: () => openUpload(false),
            },
            {
              label: 'آزمایش در چت',
              icon: ChatBubbleLeftRightIcon,
              to: '/admin/chat',
            },
            {
              label: exporting ? 'در حال آماده‌سازی…' : 'خروجی CSV',
              icon: ArrowDownTrayIcon,
              onClick: handleExport,
              disabled: exporting,
            },
            {
              label: 'بازسازی ایندکس',
              icon: ArrowPathIcon,
              onClick: () => setShowReindex(true),
              disabled: reindexing,
            },
          ]}
        />
      )}

      <ReindexBanner show={reindexPending}>
        اسناد شما در کالکشن فعالِ موتور ایندکس نشده‌اند (مثلاً پس از تغییر مدل بُرداری‌سازی یا
        ری‌استارت سرور موتور). برای اعمال، دکمهٔ <b>«بازسازی ایندکس»</b> را بزنید.
      </ReindexBanner>

      <section aria-label="آمار اسناد" data-testid="documents-stats">
        {stats.error ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warning/30 bg-warning/5 px-4 py-3">
            <p className="text-sm text-ink">آمار اسناد دریافت نشد؛ فهرست پایین مستقل از این بخش است.</p>
            <Button variant="ghost" onClick={stats.reload}>
              تلاش دوباره
            </Button>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <StatCard
                icon={CircleStackIcon}
                label="کل اسناد"
                value={statsData?.total ?? 0}
                loading={stats.loading && !statsData}
              />
              <StatCard
                icon={CheckCircleIcon}
                label="ایندکس‌شده"
                value={statsData?.indexed ?? 0}
                tone="success"
                loading={stats.loading && !statsData}
              />
              <StatCard
                icon={ClockIcon}
                label="در انتظار"
                value={statsData?.pending ?? 0}
                tone="warning"
                loading={stats.loading && !statsData}
              />
              <StatCard
                icon={ExclamationTriangleIcon}
                label="خطا"
                value={statsData?.error ?? 0}
                tone="danger"
                loading={stats.loading && !statsData}
              />
            </div>
            {statsData && (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-meta text-muted">
                <Badge
                  variant="success"
                  dot
                  label={`شناسنامهٔ کامل: ${toFa(statsData.metadata_complete)}`}
                />
                <Badge
                  variant="info"
                  dot
                  label={`نسخهٔ جاری: ${toFa(statsData.current)}`}
                />
                <span>برای دیدن اسناد ناقص، فیلتر وضعیت را تغییر دهید یا از جدول استفاده کنید.</span>
              </div>
            )}
          </>
        )}
      </section>

      <Card className="p-4">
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
          <div className="flex flex-wrap items-center gap-2">
            {activeFilters && (
              <Button variant="ghost" onClick={clearFilters}>
                <XMarkIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                پاک کردن فیلترها
              </Button>
            )}
            <Button
              variant="ghost"
              onClick={requestDeleteAll}
              disabled={!statsData?.total || bulkDeleting}
            >
              <TrashIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              حذف همه
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
          <Field label="جستجو" className="lg:col-span-4">
            <Input
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="نام سند، عنوان آیین‌نامه، مرجع…"
              icon={MagnifyingGlassIcon}
              data-testid="documents-search"
            />
          </Field>
          <Field label="وضعیت" className="lg:col-span-2">
            <Select
              value={filters.status}
              onChange={(event) => setParam('status', event.target.value)}
              data-testid="documents-filter-status"
            >
              {STATUS_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="نوع" className="lg:col-span-2">
            <Select
              value={filters.type}
              onChange={(event) => setParam('type', event.target.value)}
              data-testid="documents-filter-type"
            >
              {TYPE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="سال تصویب" className="lg:col-span-2">
            <Select
              value={filters.year}
              onChange={(event) => setParam('year', event.target.value)}
              data-testid="documents-filter-year"
            >
              <option value="">همهٔ سال‌ها</option>
              {years.map((year) => (
                <option key={year} value={year}>
                  {toFa(year)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="مرتب‌سازی" className="lg:col-span-2">
            <Select
              value={filters.sort}
              onChange={(event) => setParam('sort', event.target.value)}
              data-testid="documents-filter-sort"
            >
              {SORT_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      </Card>

      <Card className="p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink">
            فهرست اسناد{' '}
            <span className="font-normal text-muted">({toFa(total)})</span>
          </h2>
          {hasActiveFilters(filters) && (
            <p className="text-meta text-muted">فیلترها در آدرس صفحه ذخیره شده‌اند.</p>
          )}
        </div>

        <div data-testid="documents-list">
          {list.loading && !list.data ? (
            <SkeletonTable rows={6} columns={6} />
          ) : list.error ? (
            <EmptyState
              icon={ExclamationTriangleIcon}
              title="فهرست اسناد دریافت نشد"
              description="اتصال به سرور را بررسی کنید. داده‌های آمار و جزئیات مستقل از این بخش بارگذاری می‌شوند."
              action={
                <Button variant="primary" onClick={list.reload}>
                  تلاش دوباره
                </Button>
              }
            />
          ) : documents.length === 0 ? (
            <EmptyState
              icon={InboxIcon}
              title={activeFilters ? 'سندی مطابق فیلتر پیدا نشد' : 'هنوز سندی بارگذاری نشده'}
              description={
                activeFilters
                  ? 'فیلترها را پاک کنید یا عبارت جستجو را کوتاه‌تر کنید.'
                  : 'برای شروع، ویزارد آیین‌نامه را باز کنید یا یک فایل آمادهٔ متنی را سریع بارگذاری کنید.'
              }
              action={
                <>
                  {activeFilters && (
                    <Button variant="ghost" onClick={clearFilters}>
                      پاک کردن فیلترها
                    </Button>
                  )}
                  <Button variant="primary" onClick={() => openUpload(!activeFilters)}>
                    <ArrowUpTrayIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                    بارگذاری سند
                  </Button>
                </>
              }
            />
          ) : (
            <>
              <DocumentTable
                documents={documents}
                onDetails={setPreviewDoc}
                onDeleteRequest={setDeleteDoc}
                onReprocess={handleReprocess}
                onEditMetadata={setMetadataDoc}
                processingId={processingId}
                selectedIds={selectedIds}
                onToggleSelect={handleToggleSelect}
                onToggleSelectAll={handleToggleSelectAll}
                allVisibleSelected={allVisibleSelected}
              />
              <Pagination
                page={list.data?.page || filters.page}
                pages={list.data?.pages || 1}
                total={list.data?.total ?? 0}
                onChange={(page) => setParam('page', page, { replace: true })}
              />
            </>
          )}
        </div>
      </Card>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-borderSubtle bg-surfaceSubtle px-4 py-3">
        <div className="min-w-0">
          <p className="text-sm font-medium text-ink">مسیر اصلی برای آیین‌نامه‌ها</p>
          <p className="text-meta text-muted">
            ویزارد تبدیل PDF، استخراج ساختار و بازبینی پیش از انتشار را انجام می‌دهد.
          </p>
        </div>
        <Link
          to="/officer/ingest/wizard"
          className="inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-kntu-navy px-4 text-sm font-medium text-white ui-hover-primary ui-press dark:bg-kntu-navyLight dark:text-night-950"
        >
          <ArrowUpTrayIcon className="h-[18px] w-[18px]" aria-hidden="true" />
          شروع ویزارد آیین‌نامه
        </Link>
      </div>

      {selectedIds.length > 0 && (
        <div
          className="sticky bottom-4 z-30 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-kntu-navy/20 bg-surface px-4 py-3 shadow-cardHover animate-slideUp dark:border-kntu-navyLight/30"
          role="region"
          aria-label="عملیات گروهی اسناد"
          data-testid="documents-bulk-bar"
        >
          <p className="text-sm font-medium text-ink">
            <span className="rounded-full bg-kntu-navy/10 px-2 py-0.5 text-primary dark:bg-kntu-navyLight/15">
              {toFa(selectedIds.length)}
            </span>{' '}
            سند انتخاب شده است
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="ghost" onClick={() => setSelectedIds([])}>
              لغو انتخاب
            </Button>
            <Button variant="ghost" onClick={handleBulkReindex} loading={bulkReindexing}>
              <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              بازایندکس انتخاب‌شده‌ها
            </Button>
            <Button
              variant="danger"
              onClick={() => setBulkDelete({ ids: selectedIds, mode: 'selected' })}
              disabled={bulkDeleting}
            >
              <TrashIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              حذف انتخاب‌شده‌ها
            </Button>
          </div>
        </div>
      )}

      <DocumentDetailsDrawer
        doc={previewDoc}
        open={previewDoc != null}
        onClose={() => setPreviewDoc(null)}
        onEditMetadata={setMetadataDoc}
        onReprocess={handleReprocess}
        onChanged={refreshAll}
      />
      <DocumentUploadModal
        open={uploadOpen}
        startInQuick={uploadQuick}
        onClose={() => setUploadOpen(false)}
        onUploaded={handleUploaded}
      />
      <DocumentMetadataModal
        doc={metadataDoc}
        open={metadataDoc != null}
        onClose={() => setMetadataDoc(null)}
        onSaved={handleMetadataSaved}
      />
      <ConfirmDialog
        open={deleteDoc != null}
        onClose={() => setDeleteDoc(null)}
        onConfirm={confirmDelete}
        title="حذف سند"
        message={`آیا از حذف «${deleteDoc?.original_name}» مطمئن هستید؟ این عملیات سند را از دیتابیس محلی و در صورت ایندکس بودن از موتور RAG حذف می‌کند.`}
        confirmLabel="حذف"
        danger
        loading={deleting}
      />
      <ConfirmDialog
        open={bulkDelete != null}
        onClose={() => setBulkDelete(null)}
        onConfirm={confirmBulkDelete}
        title={bulkDelete?.mode === 'all' ? 'حذف همهٔ اسناد' : 'حذف گروهی اسناد'}
        message={
          bulkDelete?.mode === 'all'
            ? `آیا از حذف همهٔ ${toFa(bulkDelete?.ids?.length || 0)} سند مطمئن هستید؟ اسناد ایندکس‌شده ابتدا از ChromaDB موتور RAG حذف می‌شوند و سپس رکوردهای محلی پاک می‌شوند.`
            : `آیا از حذف ${toFa(bulkDelete?.ids?.length || 0)} سند انتخاب‌شده مطمئن هستید؟ اسناد ایندکس‌شده ابتدا از ChromaDB موتور RAG حذف می‌شوند و سپس رکوردهای محلی پاک می‌شوند.`
        }
        confirmLabel="حذف"
        confirmPhrase={bulkDelete?.mode === 'all' ? 'حذف همه' : undefined}
        danger
        loading={bulkDeleting}
      />
      <ConfirmDialog
        open={showReindex}
        onClose={() => setShowReindex(false)}
        onConfirm={confirmReindex}
        title="بازسازی ایندکس"
        message="همهٔ اسناد همین پنل دوباره برای موتور فرستاده و ایندکس می‌شوند (برای مثال پس از تغییر مدل بُرداری‌سازی). این کار بسته به تعداد اسناد ممکن است چند لحظه طول بکشد. ادامه می‌دهید؟"
        confirmLabel="بازسازی"
        loading={reindexing}
      />
    </ContentContainer>
  )
}
