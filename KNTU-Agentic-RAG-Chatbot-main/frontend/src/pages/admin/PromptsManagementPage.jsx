import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  ArrowDownIcon,
  ArrowPathIcon,
  ArrowUpIcon,
  Bars3Icon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  ExclamationTriangleIcon,
  InboxIcon,
  InformationCircleIcon,
  MagnifyingGlassIcon,
  PencilSquareIcon,
  PlusIcon,
  QueueListIcon,
  SparklesIcon,
  TrashIcon,
  XCircleIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import DropdownMenu from '../../components/ui/DropdownMenu'
import EmptyState from '../../components/ui/EmptyState'
import { Field, Input, Select } from '../../components/ui/Field'
import Skeleton, { SkeletonText } from '../../components/ui/Skeleton'
import Toggle from '../../components/ui/Toggle'
import Tooltip from '../../components/ui/Tooltip'
import Num from '../../components/ui/Num'
import PromptFormModal from '../../components/admin/PromptFormModal'
import useResource from '../../hooks/useResource'
import { useToast } from '../../context/ToastContext'
import * as adminService from '../../services/adminService'
import * as chatService from '../../services/chatService'

function sortPrompts(list) {
  return [...list].sort(
    (a, b) => (a.display_order ?? 0) - (b.display_order ?? 0) || (a.id ?? 0) - (b.id ?? 0)
  )
}

function readFilters(searchParams) {
  return {
    q: searchParams.get('q') || '',
    category: searchParams.get('category') || '',
  }
}

function StatCard({ icon: Icon, label, value, tone = 'primary', loading, testId }) {
  const tones = {
    primary: 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight',
    success: 'bg-success/10 text-success',
    neutral: 'bg-surfaceMuted text-muted',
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
          <Num value={value} />
        </p>
      )}
    </div>
  )
}

// Matches the card markup in components/chat/SuggestedQuestions.jsx so the
// admin preview is the same card a student actually sees in chat/dashboard.
function PreviewCard({ prompt }) {
  return (
    <div
      className="flex min-h-[76px] flex-col justify-between gap-2 rounded-xl border border-border bg-surface px-4 py-3 text-start text-body leading-relaxed text-ink ui-hover-border ui-hover-shadow"
      data-testid={`prompt-preview-${prompt.id}`}
    >
      <span className="break-words font-medium">{prompt.prompt_text}</span>
      {prompt.category && (
        <span className="self-start rounded-md bg-surfaceMuted px-2 py-0.5 text-meta text-muted">
          {prompt.category}
        </span>
      )}
    </div>
  )
}

export default function PromptsManagementPage() {
  const toast = useToast()
  const [searchParams, setSearchParams] = useSearchParams()
  const filters = useMemo(() => readFilters(searchParams), [searchParams])

  const list = useResource(() => adminService.getPrompts(), [])
  const stats = useResource(() => adminService.getPrompts(), [])
  const preview = useResource(() => chatService.getSuggested(), [])

  const [items, setItems] = useState(null)
  const [searchInput, setSearchInput] = useState(filters.q)
  const [reordering, setReordering] = useState(false)
  const [togglingIds, setTogglingIds] = useState([])
  const [draggedId, setDraggedId] = useState(null)
  const [dragOverId, setDragOverId] = useState(null)

  const [modalOpen, setModalOpen] = useState(false)
  const [modalMode, setModalMode] = useState('create')
  const [selectedPrompt, setSelectedPrompt] = useState(null)
  const [deleteId, setDeleteId] = useState(null)
  const [deleting, setDeleting] = useState(false)

  useEffect(() => {
    if (list.data) setItems(sortPrompts(list.data))
  }, [list.data])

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

  const categories = useMemo(() => {
    const values = new Set((items || []).map((prompt) => prompt.category).filter(Boolean))
    if (filters.category) values.add(filters.category)
    return Array.from(values).sort((a, b) => a.localeCompare(b, 'fa'))
  }, [items, filters.category])

  const filtered = useMemo(() => {
    let result = items || []
    if (filters.category) {
      result = result.filter((prompt) => prompt.category === filters.category)
    }
    const query = filters.q.trim().toLowerCase()
    if (query) {
      result = result.filter((prompt) =>
        [prompt.prompt_text, prompt.category]
          .filter(Boolean)
          .some((value) => String(value).toLowerCase().includes(query))
      )
    }
    return result
  }, [items, filters])

  const activeFilters = Boolean(filters.q || filters.category)
  const statsSource = items ?? stats.data
  const totalCount = statsSource?.length ?? 0
  const activeCount = statsSource?.filter((prompt) => prompt.is_active).length ?? 0
  const inactiveCount = totalCount - activeCount

  const activePrompts = useMemo(() => {
    if (items !== null) return sortPrompts(items.filter((prompt) => prompt.is_active))
    return sortPrompts(preview.data?.prompts || [])
  }, [items, preview.data])

  const listLoading = list.loading && items === null
  const listError = list.error && items === null
  const statsLoading = !statsSource && stats.loading
  const statsError = stats.error && !statsSource
  const previewLoading = items === null && preview.loading
  const previewError = items === null && preview.error

  const clearFilters = () => setSearchParams(new URLSearchParams())

  const openCreate = () => {
    setModalMode('create')
    setSelectedPrompt(null)
    setModalOpen(true)
  }

  const openEdit = (prompt) => {
    setModalMode('edit')
    setSelectedPrompt(prompt)
    setModalOpen(true)
  }

  const refreshAux = () => {
    stats.reload()
    preview.reload()
  }

  const handleSave = async (payload) => {
    if (modalMode === 'create') {
      const created = await adminService.createPrompt(payload)
      setItems((previous) => sortPrompts([...(previous || []), created]))
      toast.success('پرسش متداول جدید با موفقیت ایجاد شد.')
    } else if (selectedPrompt) {
      const updated = await adminService.updatePrompt(selectedPrompt.id, payload)
      setItems((previous) =>
        sortPrompts(
          (previous || []).map((prompt) => (prompt.id === updated.id ? { ...prompt, ...updated } : prompt))
        )
      )
      toast.success('تغییرات پرسش متداول ذخیره شد.')
    }
    refreshAux()
  }

  const handleToggle = async (prompt) => {
    if (togglingIds.includes(prompt.id)) return
    const snapshot = items
    const nextActive = !prompt.is_active

    setItems((previous) =>
      (previous || []).map((item) =>
        item.id === prompt.id ? { ...item, is_active: nextActive } : item
      )
    )
    setTogglingIds((previous) => [...previous, prompt.id])

    try {
      const updated = await adminService.updatePrompt(prompt.id, { is_active: nextActive })
      setItems((previous) =>
        (previous || []).map((item) => (item.id === updated.id ? { ...item, ...updated } : item))
      )
      toast.success(nextActive ? 'پرسش برای دانشجویان فعال شد.' : 'پرسش غیرفعال شد.')
      refreshAux()
    } catch (error) {
      setItems(snapshot)
      toast.error(error?.response?.data?.detail || 'تغییر وضعیت ناموفق بود؛ تغییر برگردانده شد.')
    } finally {
      setTogglingIds((previous) => previous.filter((id) => id !== prompt.id))
    }
  }

  const persistOrder = async (next, previous) => {
    setItems(next)
    setReordering(true)
    try {
      await adminService.reorderPrompts(
        next.map((prompt, index) => ({ id: prompt.id, display_order: index }))
      )
      toast.success('ترتیب پرسش‌ها ذخیره شد.')
      setItems((current) =>
        current ? current.map((prompt, index) => ({ ...prompt, display_order: index })) : current
      )
    } catch (error) {
      setItems(previous)
      toast.error(error?.response?.data?.detail || 'ذخیرهٔ ترتیب ناموفق بود؛ ترتیب قبلی برگردانده شد.')
    } finally {
      setReordering(false)
    }
  }

  const movePrompt = (sourceId, targetId) => {
    if (reordering || items === null || sourceId === targetId) return
    const sourceIndex = items.findIndex((prompt) => prompt.id === sourceId)
    const targetIndex = items.findIndex((prompt) => prompt.id === targetId)
    if (sourceIndex < 0 || targetIndex < 0) return

    const next = [...items]
    const [moved] = next.splice(sourceIndex, 1)
    next.splice(targetIndex, 0, moved)
    persistOrder(
      next.map((prompt, index) => ({ ...prompt, display_order: index })),
      items
    )
  }

  const moveByStep = (prompt, step) => {
    const index = filtered.findIndex((item) => item.id === prompt.id)
    const target = filtered[index + step]
    if (!target) return
    movePrompt(prompt.id, target.id)
  }

  const startDrag = (event, prompt) => {
    if (reordering) return
    setDraggedId(prompt.id)
    event.dataTransfer?.setData('text/plain', String(prompt.id))
    if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
  }

  const dragOver = (event, prompt) => {
    if (!draggedId || draggedId === prompt.id) return
    event.preventDefault()
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
    if (dragOverId !== prompt.id) setDragOverId(prompt.id)
  }

  const dropOn = (event, prompt) => {
    event.preventDefault()
    const sourceId = draggedId
    setDraggedId(null)
    setDragOverId(null)
    if (sourceId && sourceId !== prompt.id) movePrompt(sourceId, prompt.id)
  }

  const endDrag = () => {
    setDraggedId(null)
    setDragOverId(null)
  }

  const confirmDelete = async () => {
    if (!deleteId) return
    setDeleting(true)
    try {
      await adminService.deletePrompt(deleteId)
      setItems((previous) => (previous || []).filter((prompt) => prompt.id !== deleteId))
      toast.success('پرسش متداول با موفقیت حذف شد.')
      refreshAux()
    } catch (error) {
      toast.error(error?.response?.data?.detail || 'حذف پرسش با خطا مواجه شد.')
    } finally {
      setDeleting(false)
      setDeleteId(null)
    }
  }

  const deleteTarget = items?.find((prompt) => prompt.id === deleteId)

  return (
    <ContentContainer size="wide" className="space-y-6" data-testid="prompts-page">
      <PageHeader
        title="مدیریت پرسش‌های متداول"
        breadcrumb="پایگاه دانش"
        description="پرسش‌های پیشنهادی صفحهٔ دانشجو و چت را مدیریت کنید؛ ترتیب، دسته و وضعیت نمایش همین‌جا تعیین می‌شود."
        actions={[
          {
            label: 'آزمایش در چت',
            icon: ChatBubbleLeftRightIcon,
            to: '/admin/chat',
          },
          {
            label: 'پرسش جدید',
            icon: PlusIcon,
            onClick: openCreate,
            variant: 'primary',
          },
        ]}
      />

      <section aria-label="آمار پرسش‌های متداول" data-testid="prompts-stats">
        {statsError ? (
          <div
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warning/30 bg-warning/5 px-4 py-3"
            data-testid="prompts-stats-error"
          >
            <p className="flex items-center gap-2 text-sm text-ink">
              <ExclamationTriangleIcon className="h-[18px] w-[18px] text-warning" aria-hidden="true" />
              آمار پرسش‌ها دریافت نشد؛ فهرست پایین مستقل از این بخش است.
            </p>
            <Button variant="ghost" onClick={stats.reload}>
              <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              تلاش دوباره
            </Button>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <StatCard
              icon={QueueListIcon}
              label="کل پرسش‌ها"
              value={totalCount}
              loading={statsLoading}
              testId="prompts-stat-total"
            />
            <StatCard
              icon={CheckCircleIcon}
              label="فعال (نمایش به دانشجو)"
              value={activeCount}
              tone="success"
              loading={statsLoading}
              testId="prompts-stat-active"
            />
            <StatCard
              icon={XCircleIcon}
              label="غیرفعال"
              value={inactiveCount}
              tone="neutral"
              loading={statsLoading}
              testId="prompts-stat-inactive"
            />
          </div>
        )}
        <p
          className="mt-2 flex items-start gap-1.5 text-meta text-muted"
          data-testid="prompts-usage-note"
        >
          <InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            رهگیری استفاده هنوز فعال نیست؛ فقط آمار قابل استخراج از خود پرسش‌ها (کل، فعال و غیرفعال)
            نمایش داده می‌شود.
          </span>
        </p>
      </section>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_360px] xl:items-start">
        <div className="min-w-0 space-y-4">
          <div className="rounded-xl border border-borderSubtle bg-surface p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-ink">جستجو و فیلتر</h2>
              {activeFilters && (
                <Button
                  variant="ghost"
                  onClick={clearFilters}
                  data-testid="prompts-clear-filters"
                >
                  <XMarkIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                  پاک کردن فیلترها
                </Button>
              )}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="جستجو">
                <Input
                  value={searchInput}
                  onChange={(event) => setSearchInput(event.target.value)}
                  placeholder="متن پرسش یا دسته…"
                  icon={MagnifyingGlassIcon}
                  data-testid="prompts-search"
                />
              </Field>
              <Field label="دسته‌بندی">
                <Select
                  value={filters.category}
                  onChange={(event) => setParam('category', event.target.value)}
                  data-testid="prompts-filter-category"
                >
                  <option value="">همهٔ دسته‌ها</option>
                  {categories.map((category) => (
                    <option key={category} value={category}>
                      {category}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <p className="mt-2 text-meta text-muted">
              جستجو و فیلتر در آدرس صفحه ذخیره می‌شوند و با refresh و Back/Forward باقی می‌مانند.
            </p>
          </div>

          <div className="rounded-xl border border-borderSubtle bg-surface p-4" data-testid="prompts-list">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-ink">
                فهرست پرسش‌ها{' '}
                <span className="font-normal text-muted">
                  (<Num value={filtered.length} />)
                </span>
              </h2>
              <p className="text-meta text-muted">
                {reordering ? 'در حال ذخیرهٔ ترتیب…' : 'ترتیب را با کشیدن دسته یا دکمه‌های بالا/پایین تغییر دهید.'}
              </p>
            </div>

            {listLoading ? (
              <div className="space-y-2.5" aria-hidden="true">
                {Array.from({ length: 4 }).map((_, index) => (
                  <div key={index} className="rounded-xl border border-borderSubtle bg-surface p-4">
                    <SkeletonText lines={2} />
                  </div>
                ))}
              </div>
            ) : listError ? (
              <div data-testid="prompts-list-error">
                <EmptyState
                  icon={ExclamationTriangleIcon}
                  title="فهرست پرسش‌ها دریافت نشد"
                  description="اتصال به سرور را بررسی کنید. آمار و پیش‌نمایش سمت چپ مستقل از این فهرست بارگذاری می‌شوند."
                  action={
                    <Button variant="primary" onClick={list.reload}>
                      <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                      تلاش دوباره
                    </Button>
                  }
                />
              </div>
            ) : items !== null && items.length === 0 ? (
              <div data-testid="prompts-empty">
                <EmptyState
                  icon={InboxIcon}
                  title="هنوز پرسشی ثبت نشده است"
                  description="با افزودن نخستین پرسش، کارت آن در صفحهٔ دانشجو و چت نمایش داده می‌شود."
                  action={
                    <Button variant="primary" onClick={openCreate}>
                      <PlusIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                      افزودن نخستین پرسش
                    </Button>
                  }
                />
              </div>
            ) : filtered.length === 0 ? (
              <div data-testid="prompts-empty-filtered">
                <EmptyState
                  icon={MagnifyingGlassIcon}
                  title="پرسشی با این فیلتر پیدا نشد"
                  description="عبارت جستجو را کوتاه‌تر کنید یا فیلتر دسته را پاک کنید."
                  action={
                    <>
                      <Button variant="ghost" onClick={clearFilters}>
                        پاک کردن فیلترها
                      </Button>
                      <Button variant="primary" onClick={openCreate}>
                        <PlusIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                        پرسش جدید
                      </Button>
                    </>
                  }
                />
              </div>
            ) : (
              <ul className="space-y-2.5">
                {filtered.map((prompt, index) => {
                  const isToggling = togglingIds.includes(prompt.id)
                  const isDragging = draggedId === prompt.id
                  const isDragOver = dragOverId === prompt.id
                  return (
                    <li
                      key={prompt.id}
                      data-testid={`prompt-card-${prompt.id}`}
                      onDragOver={(event) => dragOver(event, prompt)}
                      onDrop={(event) => dropOn(event, prompt)}
                      className={`rounded-xl border bg-surface p-3 transition-colors sm:p-4 ${
                        isDragOver
                          ? 'border-primary bg-kntu-navy/5 dark:bg-kntu-navyLight/10'
                          : 'border-borderSubtle'
                      } ${isDragging ? 'opacity-60' : ''}`}
                    >
                      <div className="flex items-start gap-2">
                        <button
                          type="button"
                          draggable={!reordering}
                          onDragStart={(event) => startDrag(event, prompt)}
                          onDragEnd={endDrag}
                          aria-label={`کشیدن برای جابه‌جایی «${prompt.prompt_text}»`}
                          data-testid={`prompt-drag-${prompt.id}`}
                          className="inline-flex h-11 w-11 shrink-0 cursor-grab items-center justify-center rounded-lg text-muted ui-hover-icon ui-press active:cursor-grabbing disabled:opacity-40"
                          disabled={reordering}
                        >
                          <Bars3Icon className="h-5 w-5" aria-hidden="true" />
                        </button>

                        <div className="min-w-0 flex-1">
                          <p className="break-words text-sm font-medium leading-relaxed text-ink sm:text-body">
                            {prompt.prompt_text}
                          </p>
                          <div className="mt-2 flex flex-wrap items-center gap-1.5">
                            <Badge variant="info" label={prompt.category || 'عمومی'} />
                            <Badge
                              variant={prompt.is_active ? 'success' : 'neutral'}
                              label={prompt.is_active ? 'فعال' : 'غیرفعال'}
                              dot
                            />
                            <span className="text-meta text-muted">
                              ترتیب <Num value={prompt.display_order} />
                            </span>
                          </div>
                        </div>

                        <DropdownMenu
                          label={`گزینه‌های «${prompt.prompt_text}»`}
                          items={[
                            {
                              key: 'edit',
                              label: 'ویرایش',
                              icon: PencilSquareIcon,
                              onClick: () => openEdit(prompt),
                            },
                            {
                              key: 'toggle',
                              label: prompt.is_active ? 'غیرفعال کردن' : 'فعال کردن',
                              icon: prompt.is_active ? XCircleIcon : CheckCircleIcon,
                              disabled: isToggling,
                              onClick: () => handleToggle(prompt),
                            },
                            { separator: true },
                            {
                              key: 'delete',
                              label: 'حذف',
                              icon: TrashIcon,
                              danger: true,
                              onClick: () => setDeleteId(prompt.id),
                            },
                          ]}
                        />
                      </div>

                      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-borderSubtle pt-2 sm:ps-10">
                        <div className="flex items-center gap-1">
                          <Tooltip content="جابه‌جایی به بالا">
                            <button
                              type="button"
                              onClick={() => moveByStep(prompt, -1)}
                              disabled={index === 0 || reordering}
                              aria-label={`جابه‌جایی «${prompt.prompt_text}» به بالا`}
                              data-testid={`prompt-up-${prompt.id}`}
                              className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-subtle ui-hover-icon ui-press disabled:opacity-30"
                            >
                              <ArrowUpIcon className="h-5 w-5" aria-hidden="true" />
                            </button>
                          </Tooltip>
                          <Tooltip content="جابه‌جایی به پایین">
                            <button
                              type="button"
                              onClick={() => moveByStep(prompt, 1)}
                              disabled={index === filtered.length - 1 || reordering}
                              aria-label={`جابه‌جایی «${prompt.prompt_text}» به پایین`}
                              data-testid={`prompt-down-${prompt.id}`}
                              className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-subtle ui-hover-icon ui-press disabled:opacity-30"
                            >
                              <ArrowDownIcon className="h-5 w-5" aria-hidden="true" />
                            </button>
                          </Tooltip>
                          {reordering && (
                            <span className="text-meta text-muted" aria-live="polite">
                              ذخیره…
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          <span className="text-meta text-muted">
                            {prompt.is_active ? 'نمایش به دانشجو' : 'پنهان از دانشجو'}
                          </span>
                          <div
                            className="flex h-11 w-11 items-center justify-center"
                            data-testid={`prompt-toggle-${prompt.id}`}
                          >
                            <Toggle
                              checked={!!prompt.is_active}
                              onChange={() => handleToggle(prompt)}
                              disabled={isToggling}
                              ariaLabel={
                                prompt.is_active
                                  ? `غیرفعال‌کردن «${prompt.prompt_text}»`
                                  : `فعال‌کردن «${prompt.prompt_text}»`
                              }
                            />
                          </div>
                        </div>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </div>

        <aside
          className="min-w-0 space-y-3 xl:sticky xl:top-6 xl:self-start"
          aria-label="پیش‌نمایش کارت دانشجو"
          data-testid="prompts-preview"
        >
          <div className="rounded-xl border border-borderSubtle bg-surface p-4">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
                <SparklesIcon className="h-[18px] w-[18px] text-kntu-navy dark:text-kntu-navyLight" aria-hidden="true" />
                پیش‌نمایش کارت دانشجو
              </h2>
              <Badge variant="info" label={<Num value={activePrompts.length} />} />
            </div>
            <p className="mb-3 text-meta leading-relaxed text-muted">
              همین کارت‌ها با همین متن و دسته در صفحهٔ دانشجو و چت نمایش داده می‌شوند.
            </p>

            {previewLoading ? (
              <div className="space-y-2.5" aria-hidden="true">
                {Array.from({ length: 3 }).map((_, index) => (
                  <div key={index} className="rounded-xl border border-borderSubtle p-4">
                    <SkeletonText lines={2} />
                  </div>
                ))}
              </div>
            ) : previewError ? (
              <div data-testid="prompts-preview-error">
                <EmptyState
                  compact
                  icon={ExclamationTriangleIcon}
                  title="پیش‌نمایش دریافت نشد"
                  description="فهرست پرسش‌ها مستقل از این بخش است."
                  action={
                    <Button variant="ghost" onClick={preview.reload}>
                      <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                      تلاش دوباره
                    </Button>
                  }
                />
              </div>
            ) : activePrompts.length === 0 ? (
              <div data-testid="prompts-preview-empty">
                <EmptyState
                  compact
                  icon={InboxIcon}
                  title="کارتی برای نمایش نیست"
                  description="با فعال‌کردن یک پرسش، همان کارت بلافاصله اینجا دیده می‌شود."
                />
              </div>
            ) : (
              <div className="max-h-[62vh] space-y-2.5 overflow-y-auto pe-1" data-testid="prompts-preview-cards">
                {activePrompts.map((prompt) => (
                  <PreviewCard key={prompt.id} prompt={prompt} />
                ))}
              </div>
            )}
          </div>

          <p className="flex items-start gap-1.5 rounded-lg border border-borderSubtle bg-surfaceMuted px-3 py-2 text-meta leading-relaxed text-muted">
            <InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            رهگیری کلیک/استفاده هنوز فعال نیست؛ پیش‌نمایش فقط وضعیت فعلی پرسش‌ها را نشان می‌دهد.
          </p>
        </aside>
      </div>

      <PromptFormModal
        open={modalOpen}
        mode={modalMode}
        prompt={selectedPrompt}
        onClose={() => setModalOpen(false)}
        onSubmit={handleSave}
      />

      <ConfirmDialog
        open={deleteId != null}
        title="حذف پرسش متداول"
        message={
          deleteTarget
            ? `آیا از حذف «${deleteTarget.prompt_text}» اطمینان دارید؟ این عملیات قابل بازگشت نیست.`
            : 'آیا از حذف این پرسش متداول اطمینان دارید؟'
        }
        confirmLabel="حذف"
        danger
        loading={deleting}
        onConfirm={confirmDelete}
        onClose={() => {
          if (!deleting) setDeleteId(null)
        }}
      />
    </ContentContainer>
  )
}
