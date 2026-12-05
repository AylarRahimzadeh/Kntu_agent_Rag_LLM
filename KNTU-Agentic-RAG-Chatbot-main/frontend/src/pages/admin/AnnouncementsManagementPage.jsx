import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  ArchiveBoxIcon,
  ArrowPathIcon,
  ArrowUturnLeftIcon,
  DocumentDuplicateIcon,
  ExclamationTriangleIcon,
  EyeIcon,
  MegaphoneIcon,
  PauseIcon,
  PencilSquareIcon,
  PlayIcon,
  PlusIcon,
  TrashIcon,
} from '@heroicons/react/24/outline'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import DropdownMenu from '../../components/ui/DropdownMenu'
import EmptyState from '../../components/ui/EmptyState'
import Skeleton, { SkeletonText } from '../../components/ui/Skeleton'
import AnnouncementFormModal from '../../components/admin/AnnouncementFormModal'
import { useToast } from '../../context/ToastContext'
import * as announcementService from '../../services/announcementService'
import {
  AUDIENCE_LABELS,
  PRIORITY_META,
  STATUS_META,
  formatAnnouncementDate,
  getAnnouncementStatus,
} from '../../utils/announcements'

const STAT_CARDS = [
  { key: 'total', label: 'کل اطلاعیه‌ها' },
  { key: 'active', label: 'فعال' },
  { key: 'scheduled', label: 'زمان‌بندی‌شده' },
  { key: 'archived', label: 'آرشیو' },
]

function StatCard({ label, value, testId }) {
  return (
    <div className="rounded-xl border border-borderSubtle bg-surface px-4 py-3">
      <p className="text-meta text-muted">{label}</p>
      <p
        data-testid={testId}
        className="mt-0.5 text-xl font-bold tabular-nums text-ink"
      >
        {value}
      </p>
    </div>
  )
}

function StatSkeleton() {
  return (
    <div className="rounded-xl border border-borderSubtle bg-surface px-4 py-3">
      <Skeleton className="h-3 w-16" />
      <Skeleton className="mt-2 h-6 w-10" />
    </div>
  )
}

function StatusBadge({ status }) {
  const meta = STATUS_META[status] || STATUS_META.inactive
  return (
    <Badge variant={meta.variant} dot>
      {meta.label}
    </Badge>
  )
}

function scheduleText(item) {
  const start = item.starts_at ? formatAnnouncementDate(item.starts_at) : ''
  const end = item.ends_at ? formatAnnouncementDate(item.ends_at) : ''
  if (start && end) return `از ${start} تا ${end}`
  if (start) return `از ${start}`
  if (end) return `تا ${end}`
  return 'بدون زمان‌بندی — انتشار فوری'
}

function previewNote(status) {
  if (status === 'scheduled') return 'هنوز زمان انتشار فرا نرسیده؛ در بنر عمومی دیده نمی‌شود.'
  if (status === 'expired') return 'بازهٔ انتشار پایان یافته؛ در بنر عمومی دیده نمی‌شود.'
  if (status === 'archived') return 'آرشیو شده است؛ در بنر عمومی دیده نمی‌شود.'
  if (status === 'inactive') return 'غیرفعال است؛ در بنر عمومی دیده نمی‌شود.'
  return 'این اطلاعیه همین حالا در بنر صفحهٔ اصلی دیده می‌شود.'
}

function BannerPreview({ item, status, testId = 'announcements-preview-banner' }) {
  const priority = PRIORITY_META[item.priority] || PRIORITY_META.medium
  return (
    <div className="space-y-3">
      <div
        data-testid={testId}
        className="relative overflow-hidden rounded-xl border border-borderSubtle bg-surface p-5 shadow-card sm:p-6"
      >
        <div className="flex flex-1 items-start gap-4">
          <span className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-surfaceMuted text-primary sm:mt-0">
            <MegaphoneIcon className="h-5 w-5 motion-safe:animate-bounce" aria-hidden="true" />
          </span>

          <div className="min-w-0 flex-1 space-y-2 text-start">
            <div className="flex flex-wrap items-center gap-2.5">
              <span
                data-testid="announcements-preview-title"
                className="break-words text-base font-bold text-ink sm:text-lg"
              >
                {item.title || 'عنوان اطلاعیه'}
              </span>
              {item.badge_text && <Badge variant="info">{item.badge_text}</Badge>}
            </div>
            <p
              data-testid="announcements-preview-content"
              className="whitespace-pre-wrap break-words text-body text-muted"
            >
              {item.content || 'متن اطلاعیه اینجا نمایش داده می‌شود.'}
            </p>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-borderSubtle pt-3">
          <Badge variant={priority.variant}>اولویت {priority.label}</Badge>
          <Badge variant="neutral">{AUDIENCE_LABELS[item.audience] || AUDIENCE_LABELS.all}</Badge>
          <StatusBadge status={status} />
        </div>
      </div>

      <p
        data-testid="announcements-preview-note"
        className={`rounded-lg px-3 py-2 text-meta ${
          status === 'active'
            ? 'bg-green-50 text-green-800 dark:bg-green-500/10 dark:text-green-300'
            : 'bg-surfaceMuted text-muted'
        }`}
      >
        {previewNote(status)}
      </p>
    </div>
  )
}

export default function AnnouncementsManagementPage() {
  const toast = useToast()
  const previewRef = useRef(null)

  const [items, setItems] = useState([])
  const [listLoading, setListLoading] = useState(true)
  const [listError, setListError] = useState(false)

  const [activeItems, setActiveItems] = useState([])
  const [activeLoading, setActiveLoading] = useState(true)
  const [activeError, setActiveError] = useState(false)

  const [selectedId, setSelectedId] = useState(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [draft, setDraft] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const loadList = useCallback(async () => {
    setListLoading(true)
    setListError(false)
    try {
      const data = await announcementService.listAnnouncements()
      setItems(Array.isArray(data) ? data : [])
    } catch {
      setListError(true)
      toast.error('خطا در دریافت لیست اطلاعیه‌ها')
    } finally {
      setListLoading(false)
    }
  }, [toast])

  const loadActive = useCallback(async () => {
    setActiveLoading(true)
    setActiveError(false)
    try {
      const data = await announcementService.getActiveAnnouncements()
      setActiveItems(Array.isArray(data) ? data : [])
    } catch {
      setActiveError(true)
    } finally {
      setActiveLoading(false)
    }
  }, [])

  useEffect(() => {
    loadList()
    loadActive()
  }, [loadList, loadActive])

  useEffect(() => {
    if (!items.length) {
      setSelectedId(null)
      return
    }
    setSelectedId((current) => (items.some((item) => item.id === current) ? current : items[0].id))
  }, [items])

  const stats = useMemo(() => {
    const result = { total: items.length, active: 0, scheduled: 0, archived: 0 }
    for (const item of items) {
      const status = getAnnouncementStatus(item)
      if (status === 'active') result.active += 1
      if (status === 'scheduled') result.scheduled += 1
      if (status === 'archived') result.archived += 1
    }
    return result
  }, [items])

  const selected = items.find((item) => item.id === selectedId) || null
  const fallbackActive = activeItems[0] || null
  const previewItem = draft || selected || (listError ? fallbackActive : null)
  const previewStatus = getAnnouncementStatus(previewItem)
  const previewLoading = !previewItem && (listLoading || activeLoading)
  const previewError = !previewItem && !previewLoading && activeError

  const openCreate = () => {
    setEditing(null)
    setDraft(null)
    setModalOpen(true)
  }

  const openEdit = (item) => {
    setEditing(item)
    setDraft(item)
    setSelectedId(item.id)
    setModalOpen(true)
  }

  const openPreview = (item) => {
    setSelectedId(item.id)
    setDraft(null)
    requestAnimationFrame(() => {
      previewRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    })
  }

  const closeModal = () => {
    setModalOpen(false)
    setEditing(null)
    setDraft(null)
  }

  const handleDraftChange = useCallback((next) => setDraft(next), [])

  const handleSubmit = async (payload) => {
    try {
      let saved
      if (editing) {
        saved = await announcementService.updateAnnouncement(editing.id, payload)
        toast.success('اطلاعیه با موفقیت به‌روزرسانی شد.')
      } else {
        saved = await announcementService.createAnnouncement(payload)
        toast.success('اطلاعیه جدید با موفقیت ثبت شد.')
      }
      closeModal()
      await Promise.all([loadList(), loadActive()])
      if (saved?.id) setSelectedId(saved.id)
    } catch {
      toast.error('ذخیرهٔ اطلاعیه با خطا مواجه شد.')
    }
  }

  const patchItem = async (item, payload, successMessage) => {
    try {
      await announcementService.updateAnnouncement(item.id, payload)
      toast.success(successMessage)
      await Promise.all([loadList(), loadActive()])
    } catch {
      toast.error('عملیات با خطا مواجه شد.')
    }
  }

  const handleDuplicate = async (item) => {
    try {
      const copy = await announcementService.createAnnouncement({
        title: `${item.title} (کپی)`.slice(0, 256),
        content: item.content,
        badge_text: item.badge_text || 'اطلاعیه',
        priority: item.priority || 'medium',
        audience: item.audience || 'all',
        starts_at: null,
        ends_at: null,
        is_active: false,
        is_archived: false,
        display_order: (item.display_order ?? 0) + 1,
      })
      toast.success('نسخهٔ کپی به‌صورت پیش‌نویس و غیرفعال ساخته شد.')
      await Promise.all([loadList(), loadActive()])
      if (copy?.id) setSelectedId(copy.id)
    } catch {
      toast.error('تکثیر اطلاعیه با خطا مواجه شد.')
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await announcementService.deleteAnnouncement(deleteTarget.id)
      toast.success('اطلاعیه با موفقیت حذف شد.')
      setDeleteTarget(null)
      await Promise.all([loadList(), loadActive()])
    } catch {
      toast.error('حذف اطلاعیه با خطا مواجه شد.')
    } finally {
      setDeleting(false)
    }
  }

  const menuItems = (item) => {
    const archived = Boolean(item.is_archived)
    return [
      { label: 'پیش‌نمایش', icon: EyeIcon, onClick: () => openPreview(item) },
      { label: 'ویرایش', icon: PencilSquareIcon, onClick: () => openEdit(item) },
      { label: 'تکثیر', icon: DocumentDuplicateIcon, onClick: () => handleDuplicate(item) },
      {
        label: archived ? 'بازگردانی از آرشیو' : 'آرشیو',
        icon: archived ? ArrowUturnLeftIcon : ArchiveBoxIcon,
        onClick: () =>
          patchItem(
            item,
            { is_archived: !archived },
            archived ? 'اطلاعیه از آرشیو بازگردانده شد.' : 'اطلاعیه آرشیو شد.'
          ),
      },
      {
        label: item.is_active ? 'غیرفعال‌کردن' : 'فعال‌کردن',
        icon: item.is_active ? PauseIcon : PlayIcon,
        onClick: () =>
          patchItem(
            item,
            { is_active: !item.is_active },
            item.is_active ? 'اطلاعیه غیرفعال شد.' : 'اطلاعیه فعال شد.'
          ),
      },
      { separator: true },
      {
        label: 'حذف',
        icon: TrashIcon,
        danger: true,
        onClick: () => setDeleteTarget(item),
      },
    ]
  }

  return (
    <ContentContainer size="wide" className="space-y-6 text-right" data-testid="announcements-page">
      <PageHeader
        title="مدیریت اطلاعیه‌ها"
        breadcrumb={[{ label: 'ارتباطات' }, { label: 'اطلاعیه‌ها' }]}
        description="اطلاعیه‌های بنر صفحهٔ اصلی را بنویسید، زمان‌بندی کنید و وضعیت انتشار آن‌ها را ببینید."
        actions={[
          {
            label: 'اطلاعیهٔ جدید',
            icon: PlusIcon,
            variant: 'primary',
            onClick: openCreate,
          },
        ]}
      />

      {listLoading ? (
        <div
          data-testid="announcements-stats-loading"
          className="grid grid-cols-2 gap-3 sm:grid-cols-4"
        >
          {STAT_CARDS.map((card) => (
            <StatSkeleton key={card.key} />
          ))}
        </div>
      ) : listError ? (
        <div
          data-testid="announcements-stats-error"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 dark:border-red-500/30 dark:bg-red-500/10"
        >
          <p className="flex items-center gap-2 text-sm text-danger">
            <ExclamationTriangleIcon className="h-5 w-5 shrink-0" aria-hidden="true" />
            آمار اطلاعیه‌ها دریافت نشد.
          </p>
          <Button variant="outline" size="sm" icon={ArrowPathIcon} onClick={loadList}>
            تلاش دوباره
          </Button>
        </div>
      ) : (
        <div data-testid="announcements-stats" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {STAT_CARDS.map((card) => (
            <StatCard
              key={card.key}
              label={card.label}
              value={stats[card.key]}
              testId={`announcements-stat-${card.key}`}
            />
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <section aria-labelledby="announcements-list-heading" className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2
              id="announcements-list-heading"
              className="text-section text-ink"
            >
              لیست اطلاعیه‌ها
            </h2>
            <p className="text-meta text-muted">
              {listLoading ? 'در حال دریافت…' : `${items.length} اطلاعیه`}
            </p>
          </div>

          {listLoading ? (
            <div data-testid="announcements-list-loading" className="space-y-3">
              {[0, 1, 2, 3].map((row) => (
                <div
                  key={row}
                  className="rounded-xl border border-borderSubtle bg-surface p-4"
                >
                  <div className="flex items-start gap-3">
                    <Skeleton className="mt-0.5 h-5 w-5 rounded" />
                    <div className="min-w-0 flex-1">
                      <Skeleton className="h-4 w-2/3" />
                      <SkeletonText lines={2} className="mt-3" />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          ) : listError ? (
            <div
              data-testid="announcements-list-error"
              className="rounded-xl border border-borderSubtle bg-surface"
            >
              <EmptyState
                icon={ExclamationTriangleIcon}
                title="فهرست اطلاعیه‌ها دریافت نشد"
                description="ارتباط با سرور برقرار نشد. دوباره تلاش کنید."
                action={
                  <Button variant="outline" icon={ArrowPathIcon} onClick={loadList}>
                    تلاش دوباره
                  </Button>
                }
              />
            </div>
          ) : items.length === 0 ? (
            <div
              data-testid="announcements-empty"
              className="rounded-xl border border-borderSubtle bg-surface"
            >
              <EmptyState
                icon={MegaphoneIcon}
                title="هنوز اطلاعیه‌ای ثبت نشده"
                description="اولین خبر یا اطلاعیهٔ سامانه را بنویسید تا در بنر صفحهٔ اصلی نمایش داده شود."
                action={
                  <Button icon={PlusIcon} onClick={openCreate}>
                    ثبت اولین اطلاعیه
                  </Button>
                }
              />
            </div>
          ) : (
            <ul data-testid="announcements-list" className="space-y-3">
              {items.map((item) => {
                const status = getAnnouncementStatus(item)
                const priority = PRIORITY_META[item.priority] || PRIORITY_META.medium
                const isSelected = item.id === selectedId
                return (
                  <li
                    key={item.id}
                    data-testid={`announcement-item-${item.id}`}
                    className={`flex items-start gap-1 rounded-xl border bg-surface p-2 transition-colors ${
                      isSelected
                        ? 'border-kntu-navy ring-2 ring-kntu-navy/20 dark:border-kntu-navyLight dark:ring-kntu-navyLight/30'
                        : 'border-borderSubtle ui-hover-row'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedId(item.id)
                        setDraft(null)
                      }}
                      aria-pressed={isSelected}
                      className="min-w-0 flex-1 rounded-lg p-2 text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-kntu-navy/40"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="break-words text-sm font-semibold text-ink">
                          {item.title}
                        </span>
                        <span data-testid={`announcement-status-${item.id}`}>
                          <StatusBadge status={status} />
                        </span>
                      </div>
                      <p className="mt-1 line-clamp-2 break-words text-sm text-muted">
                        {item.content}
                      </p>
                      <div className="mt-2 flex flex-wrap items-center gap-1.5">
                        <Badge variant="info">{item.badge_text || 'اطلاعیه'}</Badge>
                        <Badge variant={priority.variant}>اولویت {priority.label}</Badge>
                        <Badge variant="neutral">
                          {AUDIENCE_LABELS[item.audience] || AUDIENCE_LABELS.all}
                        </Badge>
                      </div>
                      <p className="mt-2 text-meta text-muted">{scheduleText(item)}</p>
                    </button>

                    <DropdownMenu
                      label={`گزینه‌های «${item.title}»`}
                      items={menuItems(item)}
                    />
                  </li>
                )
              })}
            </ul>
          )}
        </section>

        <aside
          ref={previewRef}
          aria-labelledby="announcements-preview-heading"
          className="min-w-0 xl:sticky xl:top-6 xl:self-start"
        >
          <div
            data-testid="announcements-preview"
            className="space-y-3 rounded-xl border border-borderSubtle bg-surfaceSubtle/50 p-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 px-1">
              <h2 id="announcements-preview-heading" className="text-sm font-bold text-ink">
                پیش‌نمایش بنر لندینگ
              </h2>
              {previewItem && <StatusBadge status={previewStatus} />}
            </div>

            {previewLoading ? (
              <div data-testid="announcements-preview-loading" className="space-y-3">
                <div className="rounded-xl border border-borderSubtle bg-surface p-5">
                  <div className="flex items-start gap-4">
                    <Skeleton className="h-11 w-11 rounded-xl" />
                    <div className="min-w-0 flex-1 space-y-2">
                      <Skeleton className="h-5 w-2/3" />
                      <SkeletonText lines={2} />
                    </div>
                  </div>
                </div>
              </div>
            ) : previewError ? (
              <div
                data-testid="announcements-preview-error"
                className="rounded-xl border border-borderSubtle bg-surface"
              >
                <EmptyState
                  compact
                  icon={ExclamationTriangleIcon}
                  title="پیش‌نمایش دریافت نشد"
                  description="اطلاعیه‌های عمومی در دسترس نیستند."
                  action={
                    <Button variant="outline" size="sm" icon={ArrowPathIcon} onClick={loadActive}>
                      تلاش دوباره
                    </Button>
                  }
                />
              </div>
            ) : previewItem ? (
              <BannerPreview item={previewItem} status={previewStatus} />
            ) : (
              <div
                data-testid="announcements-preview-empty"
                className="rounded-xl border border-borderSubtle bg-surface"
              >
                <EmptyState
                  compact
                  icon={MegaphoneIcon}
                  title="کارتی برای نمایش نیست"
                  description="با انتخاب یا ساخت یک اطلاعیه، پیش‌نمایش بنر اینجا زنده می‌شود."
                />
              </div>
            )}

            {draft && modalOpen && (
              <p className="px-1 text-meta text-muted">
                پیش‌نمایش با تغییرات ذخیره‌نشدهٔ فرم هم‌خوان است.
              </p>
            )}
          </div>
        </aside>
      </div>

      <AnnouncementFormModal
        open={modalOpen}
        onClose={closeModal}
        onSubmit={handleSubmit}
        initialData={editing}
        onDraftChange={handleDraftChange}
      />

      <ConfirmDialog
        open={deleteTarget != null}
        title="حذف اطلاعیه"
        message={
          deleteTarget
            ? `آیا از حذف «${deleteTarget.title}» اطمینان دارید؟ این عملیات قابل بازگشت نیست.`
            : ''
        }
        confirmLabel="حذف"
        danger
        loading={deleting}
        onConfirm={confirmDelete}
        onClose={() => setDeleteTarget(null)}
      />
    </ContentContainer>
  )
}
