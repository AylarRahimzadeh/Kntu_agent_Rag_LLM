import { useCallback, useEffect, useState } from 'react'
import {
  ArrowPathIcon,
  DocumentIcon,
  DocumentTextIcon,
  PencilSquareIcon,
  QueueListIcon,
  ClockIcon,
  EyeIcon,
} from '@heroicons/react/24/outline'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import Modal from '../ui/Modal'
import EmptyState from '../ui/EmptyState'
import { SkeletonText } from '../ui/Skeleton'
import { getDocumentDetail } from '../../services/documentService'

const ACTION_TEXT = {
  upload: 'بارگذاری سند',
  publish: 'انتشار از ویزارد',
  reprocess: 'بازایندکس سند',
  reindex: 'بازسازی ایندکس',
  metadata: 'ویرایش شناسنامه',
  status: 'تغییر وضعیت',
}

function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('fa-IR', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function faNumber(value) {
  return String(value ?? '').replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[Number(digit)])
}

function Row({ label, children }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-borderSubtle py-2 last:border-0">
      <dt className="shrink-0 text-meta text-muted">{label}</dt>
      <dd className="min-w-0 break-words text-sm text-ink">{children || '—'}</dd>
    </div>
  )
}

function SectionTitle({ icon: Icon, children, aside }) {
  return (
    <div className="mb-2 flex items-center justify-between gap-3">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
        <Icon className="h-[18px] w-[18px] text-primary" aria-hidden="true" />
        {children}
      </h3>
      {aside}
    </div>
  )
}

export default function DocumentDetailsDrawer({
  doc,
  open,
  onClose,
  onEditMetadata,
  onReprocess,
  onChanged,
}) {
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)
  const [reprocessing, setReprocessing] = useState(false)

  const load = useCallback(() => {
    if (!doc?.id) return
    setLoading(true)
    setError(false)
    getDocumentDetail(doc.id)
      .then((data) => setDetail(data))
      .catch(() => setError(true))
      .finally(() => setLoading(false))
  }, [doc?.id])

  useEffect(() => {
    if (!open || !doc?.id) return
    setDetail(null)
    load()
  }, [open, doc?.id, load])

  const handleReprocess = async () => {
    if (!doc) return
    setReprocessing(true)
    try {
      await onReprocess?.(doc)
      load()
      onChanged?.()
    } finally {
      setReprocessing(false)
    }
  }

  const current = detail?.document || doc
  const isPdf = current?.file_type === 'pdf'
  const FileIcon = isPdf ? DocumentIcon : DocumentTextIcon

  return (
    <Modal
      open={open}
      onClose={onClose}
      placement="end"
      size="lg"
      maxWidth="max-w-xl"
      title="جزئیات سند"
      description="پیش‌نمایش، شناسنامه و تاریخچهٔ ایندکس"
      bodyClassName="space-y-6"
    >
      <div data-testid="document-details-drawer" className="space-y-6">
        {current && (
          <div className="flex items-start gap-3">
            <span className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight">
              <FileIcon className="h-6 w-6" aria-hidden="true" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="break-words font-semibold text-ink">{current.original_name}</p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <Badge value={current.status} dot />
                <Badge
                  variant={current.is_current === false ? 'neutral' : 'info'}
                  label={current.is_current === false ? 'نسخهٔ قدیمی' : 'نسخهٔ جاری'}
                />
                <Badge
                  variant={current.metadata_complete ? 'success' : 'warning'}
                  label={current.metadata_complete ? 'شناسنامه کامل' : 'شناسنامه ناقص'}
                  dot
                />
              </div>
            </div>
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          <Button
            variant="ghost"
            onClick={() => {
              onClose?.()
              onEditMetadata?.(current)
            }}
          >
            <PencilSquareIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            ویرایش شناسنامه
          </Button>
          <Button variant="ghost" onClick={handleReprocess} loading={reprocessing}>
            <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            بازایندکس
          </Button>
        </div>

        {loading && !detail ? (
          <div className="space-y-3" data-testid="document-details-loading">
            <SkeletonText lines={4} />
            <SkeletonText lines={6} />
          </div>
        ) : error ? (
          <div className="rounded-xl border border-danger/30 bg-danger/5 p-4" role="alert">
            <p className="text-sm font-medium text-danger">جزئیات سند دریافت نشد.</p>
            <p className="mt-1 text-meta text-muted">
              اتصال به سرور را بررسی کنید. فهرست اصلی صفحه مستقل از این بخش کار می‌کند.
            </p>
            <Button variant="ghost" className="mt-3" onClick={load}>
              تلاش دوباره
            </Button>
          </div>
        ) : detail ? (
          <>
            <section>
              <SectionTitle icon={EyeIcon}>پیش‌نمایش</SectionTitle>
              {detail.preview ? (
                <pre
                  dir="auto"
                  className="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-xl border border-borderSubtle bg-surfaceSubtle p-3 text-sm leading-relaxed text-ink"
                >
                  {detail.preview}
                </pre>
              ) : (
                <EmptyState
                  compact
                  icon={DocumentTextIcon}
                  title="پیش‌نمایش متنی در دسترس نیست"
                  description={detail.notes?.[0] || 'فایل در پایگاه دانش ذخیره شده است.'}
                />
              )}
              {detail.notes?.length > 0 && detail.preview && (
                <ul className="mt-2 space-y-1 text-meta text-muted">
                  {detail.notes.map((note) => (
                    <li key={note}>• {note}</li>
                  ))}
                </ul>
              )}
            </section>

            <section>
              <SectionTitle icon={DocumentTextIcon}>متادیتا</SectionTitle>
              <dl className="rounded-xl border border-borderSubtle bg-surface px-3">
                <Row label="عنوان آیین‌نامه">{current?.regulation_title}</Row>
                <Row label="سال تصویب">
                  {current?.regulation_year ? faNumber(current.regulation_year) : 'نامشخص'}
                </Row>
                <Row label="تاریخ تصویب">
                  {current?.approval_date ? <bdi>{current.approval_date}</bdi> : '—'}
                </Row>
                <Row label="مرجع تصویب">{current?.issued_by}</Row>
                <Row label="وضعیت شناسنامه">
                  {current?.metadata_confirmed ? 'تأییدشده توسط مسئول آموزش' : 'استخراج خودکار — در انتظار تأیید'}
                </Row>
                <Row label="نوع فایل">{isPdf ? 'PDF' : 'Markdown'}</Row>
                <Row label="حجم">{faNumber(current?.size_bytes ?? 0)} بایت</Row>
                <Row label="بارگذاری توسط">{current?.uploaded_by}</Row>
                <Row label="تاریخ بارگذاری">{formatDate(current?.uploaded_at)}</Row>
                <Row label="شناسهٔ موتور">
                  {current?.remote_doc_id ? <bdi className="font-mono text-xs">{current.remote_doc_id}</bdi> : '—'}
                </Row>
              </dl>
            </section>

            <section>
              <SectionTitle
                icon={QueueListIcon}
                aside={
                  <span className="text-meta text-muted">
                    {faNumber(detail.content_chunks)} تکه · {faNumber(detail.content_chars)} کاراکتر
                  </span>
                }
              >
                تکه‌ها (Chunks)
              </SectionTitle>
              {detail.chunks?.length ? (
                <ol className="max-h-80 space-y-2 overflow-y-auto pe-1" data-testid="document-chunks">
                  {detail.chunks.map((chunk) => (
                    <li key={chunk.id} className="rounded-lg border border-borderSubtle bg-surface p-3">
                      <div className="flex items-center justify-between gap-2">
                        <p className="truncate text-sm font-medium text-ink">
                          {chunk.heading || `تکهٔ ${faNumber(chunk.index)}`}
                        </p>
                        <span className="shrink-0 text-meta text-muted">
                          {faNumber(chunk.index)} · {faNumber(chunk.chars)} کاراکتر
                        </span>
                      </div>
                      {chunk.preview && (
                        <p className="mt-1 line-clamp-3 break-words text-meta leading-relaxed text-muted">
                          {chunk.preview}
                        </p>
                      )}
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="rounded-lg bg-surfaceSubtle p-3 text-sm text-muted">
                  تکه‌ای برای پیش‌نمایش پیدا نشد. این سند ممکن است هنوز ایندکس نشده باشد.
                </p>
              )}
              <p className="mt-2 text-meta leading-relaxed text-muted">
                این تکه‌بندی تقریبی و بر اساس ساختار Markdown است؛ تکه‌بندی نهایی موتور RAG ممکن است متفاوت باشد.
              </p>
            </section>

            <section>
              <SectionTitle icon={ClockIcon}>تاریخچهٔ ایندکس</SectionTitle>
              <ol className="space-y-3" data-testid="document-index-history">
                {detail.index_history.map((event) => (
                  <li key={`${event.id}-${event.created_at}`} className="flex gap-3">
                    <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-primary" aria-hidden="true" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <p className="text-sm font-medium text-ink">
                          {ACTION_TEXT[event.action] || event.action}
                        </p>
                        <Badge value={event.status} dot />
                        {event.synthetic && <Badge variant="neutral" label="تخمینی" />}
                      </div>
                      <p className="mt-0.5 break-words text-meta text-muted">
                        {event.detail}
                        {event.actor ? ` — ${event.actor}` : ''}
                      </p>
                      <time className="text-meta text-muted" dateTime={event.created_at}>
                        {formatDate(event.created_at)}
                      </time>
                    </div>
                  </li>
                ))}
              </ol>
            </section>
          </>
        ) : null}
      </div>
    </Modal>
  )
}
