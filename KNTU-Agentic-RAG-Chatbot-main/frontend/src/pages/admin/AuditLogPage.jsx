import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  ArrowPathIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ExclamationTriangleIcon,
  FunnelIcon,
  InboxIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import ContentContainer from '../../components/layout/ContentContainer'
import PageHeader from '../../components/layout/PageHeader'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import EmptyState from '../../components/ui/EmptyState'
import { Field, Input, Select } from '../../components/ui/Field'
import { SkeletonTable } from '../../components/ui/Skeleton'
import Table, { TBody, TD, TH, THead, TR } from '../../components/ui/Table'
import useResource from '../../hooks/useResource'
import * as auditService from '../../services/auditService'

const PAGE_SIZE = 20
const RANGE_OPTIONS = [
  { value: '', label: 'همهٔ زمان‌ها' },
  { value: '7', label: '۷ روز گذشته' },
  { value: '30', label: '۳۰ روز گذشته' },
  { value: '90', label: '۹۰ روز گذشته' },
]
const STATUS_META = {
  indexed: { variant: 'success', label: 'ایندکس شد' },
  error: { variant: 'danger', label: 'خطا' },
  pending: { variant: 'warning', label: 'در انتظار' },
  processing: { variant: 'info', label: 'در حال پردازش' },
}

function faNumber(value) {
  return String(value ?? '').replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[Number(digit)])
}

function formatDateTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('fa-IR', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function statusMeta(value) {
  return STATUS_META[value] || { variant: 'neutral', label: value || '—' }
}

function documentTypeLabel(value) {
  if (value === 'markdown' || value === 'md') return 'Markdown'
  if (value === 'pdf') return 'PDF'
  return value || '—'
}

function readFilters(searchParams) {
  const days = searchParams.get('days')
  return {
    actor: searchParams.get('actor') || '',
    action: searchParams.get('action') || '',
    status: searchParams.get('status') || '',
    days: ['7', '30', '90'].includes(days) ? days : '',
    page: Math.max(1, Number(searchParams.get('page') || 1) || 1),
  }
}

function hasActiveFilters(filters) {
  return Boolean(filters.actor || filters.action || filters.status || filters.days)
}

function Pagination({ page, pages, total, onChange }) {
  if (!total) return null
  return (
    <div
      className="flex flex-wrap items-center justify-between gap-2 border-t border-borderSubtle px-1 pt-3"
      data-testid="audit-pagination"
    >
      <p className="text-meta text-muted" data-testid="audit-total">
        صفحهٔ {faNumber(page)} از {faNumber(pages)} · {faNumber(total)} رویداد
      </p>
      <div className="flex items-center gap-2">
        <Button
          variant="ghost"
          onClick={() => onChange(page - 1)}
          disabled={page <= 1}
          data-testid="audit-prev"
        >
          <ChevronRightIcon className="h-[18px] w-[18px]" aria-hidden="true" />
          قبلی
        </Button>
        <Button
          variant="ghost"
          onClick={() => onChange(page + 1)}
          disabled={page >= pages}
          data-testid="audit-next"
        >
          بعدی
          <ChevronLeftIcon className="h-[18px] w-[18px]" aria-hidden="true" />
        </Button>
      </div>
    </div>
  )
}

export default function AuditLogPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const filters = useMemo(() => readFilters(searchParams), [searchParams])
  const [actorInput, setActorInput] = useState(filters.actor)

  const list = useResource(
    () =>
      auditService.getAuditLog({
        actor: filters.actor,
        action: filters.action,
        status: filters.status,
        days: filters.days ? Number(filters.days) : undefined,
        page: filters.page,
        pageSize: PAGE_SIZE,
      }),
    [filters.actor, filters.action, filters.status, filters.days, filters.page]
  )

  useEffect(() => {
    setActorInput(filters.actor)
  }, [filters.actor])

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
    const current = filters.actor
    const next = actorInput.trim()
    if (next === current) return undefined
    const timer = window.setTimeout(
      () => setParam('actor', next || null, { replace: true }),
      350
    )
    return () => window.clearTimeout(timer)
  }, [actorInput, filters.actor, setParam])

  const clearFilters = () => setSearchParams(new URLSearchParams())

  const data = list.data
  const items = data?.items || []
  const facets = data?.facets
  const activeFilters = hasActiveFilters(filters)

  const actionOptions = useMemo(() => {
    const real = facets?.actions || []
    if (filters.action && !real.some((option) => option.value === filters.action)) {
      return [...real, { value: filters.action, label: filters.action }]
    }
    return real
  }, [facets, filters.action])

  const statusOptions = useMemo(() => {
    const real = facets?.statuses || []
    if (filters.status && !real.includes(filters.status)) {
      return [...real, filters.status]
    }
    return real
  }, [facets, filters.status])

  return (
    <ContentContainer size="wide" className="space-y-6" data-testid="audit-page">
      <PageHeader
        title="گزارش فعالیت‌ها"
        breadcrumb={[
          { label: 'داشبورد', to: '/admin' },
          { label: 'گزارش فعالیت‌ها' },
        ]}
        description="چه کسی، چه سندی را، چه زمانی و با چه نتیجه‌ای تغییر داده است."
        actions={[
          {
            label: 'به‌روزرسانی',
            icon: ArrowPathIcon,
            onClick: list.reload,
          },
        ]}
      />

      <section
        aria-label="فیلترهای گزارش فعالیت‌ها"
        className="rounded-xl border border-borderSubtle bg-surface p-4"
        data-testid="audit-filters"
      >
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
            <Button
              variant="ghost"
              onClick={clearFilters}
              data-testid="audit-clear-filters"
            >
              <XMarkIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              پاک کردن فیلترها
            </Button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-12">
          <Field label="کاربر" className="xl:col-span-4">
            <Input
              value={actorInput}
              onChange={(event) => setActorInput(event.target.value)}
              placeholder="نام کاربری انجام‌دهنده…"
              list="audit-actor-options"
              data-testid="audit-filter-actor"
            />
            <datalist id="audit-actor-options">
              {(facets?.actors || []).map((actor) => (
                <option key={actor} value={actor} />
              ))}
            </datalist>
          </Field>

          <Field label="عملیات" className="xl:col-span-3">
            <Select
              value={filters.action}
              onChange={(event) => setParam('action', event.target.value)}
              data-testid="audit-filter-action"
            >
              <option value="">همهٔ عملیات‌ها</option>
              {actionOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="نتیجه" className="xl:col-span-2">
            <Select
              value={filters.status}
              onChange={(event) => setParam('status', event.target.value)}
              data-testid="audit-filter-status"
            >
              <option value="">همهٔ نتیجه‌ها</option>
              {statusOptions.map((value) => (
                <option key={value} value={value}>
                  {statusMeta(value).label}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="بازهٔ زمانی" className="xl:col-span-3">
            <Select
              value={filters.days}
              onChange={(event) => setParam('days', event.target.value)}
              data-testid="audit-filter-days"
            >
              {RANGE_OPTIONS.map((option) => (
                <option key={option.value || 'all'} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      </section>

      <section
        aria-label="فهرست رویدادهای ممیزی"
        className="rounded-xl border border-borderSubtle bg-surface p-4"
      >
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink">
            رویدادها{' '}
            <span className="font-normal text-muted">
              ({faNumber(data?.total ?? 0)})
            </span>
          </h2>
          <p className="text-meta text-muted">
            فیلترها و صفحه در آدرس ذخیره می‌شوند. مرتب‌سازی: تازه‌ترین ابتدا.
          </p>
        </div>

        <div data-testid="audit-list">
          {list.loading && !data ? (
            <div data-testid="audit-loading" role="status" aria-label="در حال بارگذاری گزارش">
              <SkeletonTable rows={6} columns={6} />
              <span className="sr-only">در حال بارگذاری گزارش فعالیت‌ها…</span>
            </div>
          ) : list.error ? (
            <div data-testid="audit-error">
              <EmptyState
                icon={ExclamationTriangleIcon}
                title="گزارش فعالیت‌ها دریافت نشد"
                description="اتصال به سرور را بررسی کنید. فیلترهای فعلی حفظ شده‌اند و می‌توانید دوباره تلاش کنید."
                action={
                  <Button variant="primary" onClick={list.reload}>
                    <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                    تلاش دوباره
                  </Button>
                }
              />
            </div>
          ) : items.length === 0 ? (
            <div data-testid={activeFilters ? 'audit-empty-filtered' : 'audit-empty'}>
              <EmptyState
                icon={InboxIcon}
                title={
                  activeFilters
                    ? 'رویدادی با این فیلترها پیدا نشد'
                    : 'هنوز رویدادی ثبت نشده'
                }
                description={
                  activeFilters
                    ? 'عبارت کاربر را کوتاه‌تر کنید یا بازه/نوع عملیات را تغییر دهید.'
                    : 'با نخستین بارگذاری، انتشار، بازایندکس یا ویرایش سند، رخداد واقعی همین‌جا ثبت می‌شود.'
                }
                action={
                  activeFilters ? (
                    <Button variant="ghost" onClick={clearFilters}>
                      <XMarkIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                      پاک کردن فیلترها
                    </Button>
                  ) : (
                    <Link
                      to="/admin/documents"
                      className="inline-flex h-11 items-center rounded-lg px-3 text-sm font-medium text-primary ui-hover-row ui-press focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-kntu-navy/40 dark:text-kntu-navyLight dark:focus-visible:ring-kntu-navyLight/40"
                    >
                      رفتن به مدیریت اسناد
                    </Link>
                  )
                }
              />
            </div>
          ) : (
            <>
              <Table
                mobileCards
                ariaLabel="گزارش فعالیت‌های مدیران"
                className="border-0 md:border"
              >
                <THead>
                  <TR className="h-11">
                    <TH>زمان</TH>
                    <TH>کاربر</TH>
                    <TH>عملیات</TH>
                    <TH>سند</TH>
                    <TH>نتیجه</TH>
                    <TH>توضیح</TH>
                  </TR>
                </THead>
                <TBody>
                  {items.map((item) => {
                    const result = statusMeta(item.status)
                    return (
                      <TR key={item.id} data-testid={`audit-row-${item.id}`}>
                        <TD label="زمان">
                          <time
                            dateTime={item.created_at}
                            className="whitespace-nowrap text-sm text-subtle"
                          >
                            {formatDateTime(item.created_at)}
                          </time>
                        </TD>

                        <TD label="کاربر">
                          {item.actor ? (
                            <span className="text-sm text-ink" dir="ltr">
                              {item.actor}
                            </span>
                          ) : (
                            <span className="text-sm text-muted">نامشخص</span>
                          )}
                        </TD>

                        <TD label="عملیات">
                          <p className="text-sm font-medium text-ink">
                            {item.action_label}
                          </p>
                          <p className="text-meta text-muted" dir="ltr">
                            {item.action}
                          </p>
                        </TD>

                        <TD label="سند">
                          {item.document_name ? (
                            <Link
                              to={`/admin/documents?search=${encodeURIComponent(
                                item.document_name
                              )}`}
                              className="-mx-1 inline-flex min-h-11 max-w-[26rem] items-center rounded px-1 text-sm text-primary ui-hover-row ui-press focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-kntu-navy/40 dark:text-kntu-navyLight dark:focus-visible:ring-kntu-navyLight/40"
                              title={item.document_name}
                              data-testid={`audit-doc-link-${item.id}`}
                            >
                              <span className="truncate">{item.document_name}</span>
                            </Link>
                          ) : (
                            <span className="text-sm text-muted">سند حذف‌شده</span>
                          )}
                          <p className="text-meta text-muted">
                            {documentTypeLabel(item.document_type)}
                          </p>
                        </TD>

                        <TD label="نتیجه">
                          <Badge variant={result.variant} label={result.label} dot />
                        </TD>

                        <TD label="توضیح">
                          <span className="block max-w-[30rem] break-words text-sm text-subtle">
                            {item.detail || '—'}
                          </span>
                        </TD>
                      </TR>
                    )
                  })}
                </TBody>
              </Table>

              <Pagination
                page={data?.page || 1}
                pages={data?.pages || 1}
                total={data?.total || 0}
                onChange={(page) => setParam('page', page, { replace: true })}
              />
            </>
          )}
        </div>
      </section>
    </ContentContainer>
  )
}
