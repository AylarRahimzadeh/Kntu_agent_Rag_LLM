import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowPathIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  ClipboardDocumentCheckIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  XCircleIcon,
} from '@heroicons/react/24/outline'
import Button from '../../components/ui/Button'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import { getJobPreview } from '../../services/ingestionService'
import { toFa, summarizePreview } from '../../utils/ingestion'

function ChecklistRow({ ok, title, detail, itemKey }) {
  return (
    <li className="flex items-start gap-2 py-2" data-testid={itemKey ? `checklist-${itemKey}` : undefined} data-ok={ok ? 'true' : 'false'}>
      {ok ? (
        <CheckCircleIcon className="h-5 w-5 shrink-0 text-kntu-green" aria-hidden="true" />
      ) : (
        <XCircleIcon className="h-5 w-5 shrink-0 text-red-600 dark:text-red-400" aria-hidden="true" />
      )}
      <div className="min-w-0">
        <p className={`text-xs sm:text-sm font-medium ${ok ? 'text-kntu-gray-900 dark:text-night-text' : 'text-red-700 dark:text-red-300'}`}>
          {title}
        </p>
        {detail && <p className="text-xs text-kntu-gray-600 dark:text-night-muted mt-0.5">{detail}</p>}
      </div>
    </li>
  )
}

// Step 3 — final publish checklist + success summary. The checklist is built
// from the same preview payload the review step uses; approving is the only
// write action and it reuses POST /ingestion/jobs/{id}/approve.
export default function PublishStep({
  job,
  onReset,
  onApprove,
  onBackToReview,
  onCancel,
  approving,
  error,
}) {
  const navigate = useNavigate()
  const [preview, setPreview] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  const [confirmOpen, setConfirmOpen] = useState(false)

  const isIndexed = job?.status === 'INDEXED'

  useEffect(() => {
    if (!job?.id) return undefined
    let cancelled = false
    setLoading(true)
    setLoadError('')
    getJobPreview(job.id)
      .then((data) => {
        if (!cancelled) setPreview(data)
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadError(err.response?.data?.detail || 'خطا در دریافت خلاصهٔ اعتبارسنجی')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [job?.id, reloadKey])

  const summary = useMemo(() => summarizePreview(preview, job), [preview, job])

  const checklist = [
    {
      key: 'metadata',
      title: 'فراداده تأیید شده است',
      ok: summary.metadataComplete,
      detail: summary.metadataComplete
        ? `${summary.title} — مصوب ${toFa(summary.year)}`
        : 'عنوان/سال تصویب را در شناسنامهٔ آیین‌نامه تکمیل و تأیید کنید.',
    },
    {
      key: 'warnings',
      title: 'هشدار مسدودکننده وجود ندارد',
      ok: summary.textCoverageOk && summary.blockingWarnings.length === 0,
      detail:
        summary.textCoverageOk && summary.blockingWarnings.length === 0
          ? 'پوشش متن کامل است.'
          : `${toFa(summary.blockingWarnings.length)} هشدار مسدودکننده یا نقص پوشش متن باقی مانده است.`,
    },
    {
      key: 'nodes',
      title: 'گره‌های لازم تأیید شده‌اند',
      ok: summary.review.pending === 0,
      detail:
        summary.review.pending === 0
          ? `${toFa(summary.review.total)} مورد (ماده/تبصره/جدول) تأیید شده است.`
          : `${toFa(summary.review.pending)} مورد (ماده/تبصره/جدول) هنوز تأیید نشده است؛ از این تعداد ${toFa(summary.tables.pending)} جدول است.`,
    },
    {
      key: 'publish',
      title: 'انتشار و نمایه‌سازی قابل انجام است',
      ok: summary.canPublish,
      detail: summary.statusBlocked
        ? 'وضعیت فعلی عملیات اجازهٔ انتشار نمی‌دهد.'
        : 'همهٔ پیش‌نیازهای انتشار برقرار است.',
    },
  ]
  const allOk = checklist.every((item) => item.ok)

  const docTitle = summary.title || job?.metadata?.regulation_title || job?.original_filename || ''
  const docSearch = encodeURIComponent(docTitle || job?.original_filename || '')

  const handleConfirm = async () => {
    const ok = await onApprove?.()
    if (ok) setConfirmOpen(false)
  }

  if (isIndexed) {
    return (
      <div className="py-6 max-w-3xl mx-auto text-center space-y-5 animate-fadeInUp" data-testid="publish-success">
        <div className="h-20 w-20 mx-auto rounded-3xl bg-green-100 dark:bg-green-950/40 text-kntu-green flex items-center justify-center border-2 border-green-300 dark:border-green-800">
          <CheckCircleIcon className="h-12 w-12" aria-hidden="true" />
        </div>

        <div>
          <h2 className="text-xl sm:text-2xl font-extrabold text-kntu-gray-900 dark:text-night-text mb-2">
            آیین‌نامه با موفقیت منتشر و نمایه‌سازی شد
          </h2>
          <p className="text-xs sm:text-sm text-kntu-gray-600 dark:text-night-muted max-w-lg mx-auto leading-relaxed">
            ساختار مواد، تبصره‌ها و قطعات متن به پایگاه دانش اضافه شدند و هم‌اکنون در پاسخ‌دهی
            هوشمند به دانشجویان قابل استفاده‌اند.
          </p>
        </div>

        <div className="bg-white dark:bg-night-850 p-4 sm:p-5 rounded-2xl border border-kntu-gray-200 dark:border-night-border text-right shadow-card">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
            <div>
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">شناسهٔ سند</p>
              <p className="text-xs sm:text-sm font-mono font-bold text-kntu-navy dark:text-kntu-navyLight break-all">
                {job?.doc_id || `job-${job?.id}`}
              </p>
            </div>
            <div>
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">عنوان / سال</p>
              <p className="text-xs sm:text-sm font-bold text-kntu-gray-900 dark:text-night-text">
                {docTitle || '—'}
                {summary.year !== '' && summary.year != null ? ` — مصوب ${toFa(summary.year)}` : ''}
              </p>
            </div>
            <div>
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">تعداد گره‌ها</p>
              <p className="text-xs sm:text-sm font-bold tabular-nums text-kntu-gray-900 dark:text-night-text">
                {loading ? '…' : summary.nodeCount != null ? toFa(summary.nodeCount) : '—'}
              </p>
            </div>
            <div>
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">فایل اصلی</p>
              <p className="text-xs sm:text-sm text-kntu-gray-900 dark:text-night-text break-all">
                {job?.original_filename || '—'}
              </p>
            </div>
          </div>
          {job?.md_sha256 && (
            <div className="mt-3 pt-3 border-t border-kntu-gray-100 dark:border-night-border">
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">چک‌سام SHA-256</p>
              <p className="text-xs font-mono text-kntu-gray-600 dark:text-night-muted truncate">
                {job.md_sha256}
              </p>
            </div>
          )}
        </div>

        <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-center gap-2 pt-2">
          <Button
            variant="secondary"
            size="md"
            icon={DocumentTextIcon}
            onClick={() => navigate(`/admin/documents?search=${docSearch}`)}
          >
            مشاهدهٔ سند در اسناد
          </Button>
          <Button
            variant="primary"
            size="md"
            icon={ChatBubbleLeftRightIcon}
            onClick={() => navigate('/admin/chat')}
          >
            آزمایش در چت
          </Button>
          <Button
            variant="ghost"
            size="md"
            icon={ArrowPathIcon}
            onClick={onReset}
            data-testid="upload-next"
          >
            بارگذاری بعدی
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-5" data-testid="publish-step">
      <div>
        <h2 className="text-lg sm:text-xl font-bold text-kntu-gray-900 dark:text-night-text flex items-center gap-2">
          <ClipboardDocumentCheckIcon className="h-6 w-6 text-kntu-navy dark:text-kntu-navyLight" aria-hidden="true" />
          انتشار در پایگاه دانش
        </h2>
        <p className="text-xs sm:text-sm text-kntu-gray-600 dark:text-night-muted mt-1">
          پیش از تأیید نهایی، چک‌لیست زیر را بررسی کنید. تأیید شما سند را برای دانشجویان فعال می‌کند.
        </p>
      </div>

      {loading ? (
        <div className="space-y-3" data-testid="publish-loading" aria-busy="true">
          <div className="skeleton h-40 w-full rounded-xl" />
          <div className="skeleton h-20 w-full rounded-xl" />
        </div>
      ) : loadError ? (
        <div
          className="p-4 rounded-xl bg-red-50 dark:bg-red-950/20 border border-red-200 dark:border-red-800/40 space-y-2"
          data-testid="publish-error"
        >
          <p className="text-sm font-bold text-red-800 dark:text-red-300 flex items-center gap-2">
            <ExclamationTriangleIcon className="h-5 w-5" aria-hidden="true" />
            خلاصهٔ اعتبارسنجی دریافت نشد
          </p>
          <p className="text-xs text-red-700 dark:text-red-200/90">{loadError}</p>
          <Button
            variant="secondary"
            size="md"
            onClick={() => setReloadKey((value) => value + 1)}
            icon={ArrowPathIcon}
          >
            تلاش دوباره
          </Button>
        </div>
      ) : (
        <>
          <div
            className="rounded-xl border border-kntu-gray-200 dark:border-night-border bg-white dark:bg-night-850 p-4"
            data-testid="publish-checklist"
          >
            <ul className="divide-y divide-kntu-gray-100 dark:divide-night-border">
              {checklist.map((item) => (
                <ChecklistRow key={item.key} itemKey={item.key} ok={item.ok} title={item.title} detail={item.detail} />
              ))}
            </ul>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
            <div className="rounded-lg bg-kntu-gray-50 dark:bg-night-900 p-2.5 border border-kntu-gray-200 dark:border-night-border">
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">تعداد گره‌ها</p>
              <p className="text-sm font-bold tabular-nums mt-0.5">{toFa(summary.nodeCount)}</p>
            </div>
            <div className="rounded-lg bg-kntu-gray-50 dark:bg-night-900 p-2.5 border border-kntu-gray-200 dark:border-night-border">
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">هشدارها</p>
              <p className="text-sm font-bold tabular-nums mt-0.5">{toFa(summary.warningsCount)}</p>
            </div>
            <div className="rounded-lg bg-kntu-gray-50 dark:bg-night-900 p-2.5 border border-kntu-gray-200 dark:border-night-border">
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">تأییدنشده</p>
              <p className="text-sm font-bold tabular-nums mt-0.5">{toFa(summary.review.pending)}</p>
            </div>
            <div className="rounded-lg bg-kntu-gray-50 dark:bg-night-900 p-2.5 border border-kntu-gray-200 dark:border-night-border">
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">فراداده</p>
              <p className="text-sm font-bold mt-0.5">
                {summary.metadataComplete ? 'کامل' : 'ناقص'}
              </p>
            </div>
          </div>

          {error && (
            <div
              role="alert"
              className="p-3 rounded-xl bg-red-50 dark:bg-red-950/20 border border-red-200 dark:border-red-800/40 text-xs text-red-700 dark:text-red-300 flex items-start gap-2"
              data-testid="publish-approve-error"
            >
              <ExclamationTriangleIcon className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-4 border-t border-kntu-gray-200 dark:border-night-border">
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="ghost" size="md" onClick={onCancel}>
                انصراف
              </Button>
              <Button
                variant="secondary"
                size="md"
                onClick={onBackToReview}
                disabled={approving}
              >
                بازگشت به بازبینی
              </Button>
            </div>
            <Button
              variant="primary"
              size="md"
              onClick={() => setConfirmOpen(true)}
              disabled={!allOk || approving}
              data-testid="open-final-confirm"
              icon={CheckCircleIcon}
              className="w-full sm:w-auto"
            >
              تأیید و انتشار قطعی
            </Button>
          </div>
        </>
      )}

      <ConfirmDialog
        open={confirmOpen}
        title="تأیید نهایی انتشار"
        message={`سند «${docTitle || job?.original_filename}» پس از تأیید مستقیماً در موتور RAG نمایه‌سازی می‌شود و در پاسخ‌دهی به دانشجویان استفاده خواهد شد.`}
        confirmLabel="تأیید و انتشار قطعی"
        cancelLabel="بازبینی بیشتر"
        loading={approving}
        onConfirm={handleConfirm}
        onClose={() => !approving && setConfirmOpen(false)}
      >
        <div data-testid="final-confirm-checklist" className="rounded-lg border border-kntu-gray-200 dark:border-night-border p-3">
          <p className="text-xs font-bold text-kntu-gray-900 dark:text-night-text mb-1">
            چک‌لیست انتشار
          </p>
          <ul className="divide-y divide-kntu-gray-100 dark:divide-night-border">
            {checklist.map((item) => (
              <ChecklistRow key={item.key} itemKey={`confirm-${item.key}`} ok={item.ok} title={item.title} />
            ))}
          </ul>
        </div>
        {error && (
          <p className="text-xs text-danger flex items-start gap-1.5">
            <ExclamationTriangleIcon className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            {error}
          </p>
        )}
      </ConfirmDialog>
    </div>
  )
}
