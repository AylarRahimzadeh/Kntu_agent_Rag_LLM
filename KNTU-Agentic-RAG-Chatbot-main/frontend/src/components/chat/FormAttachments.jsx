import { useState } from 'react'
import { ArrowDownTrayIcon, DocumentTextIcon } from '@heroicons/react/24/outline'
import { useToast } from '../../context/ToastContext'
import { downloadFormFile } from '../../services/formService'

const DEGREE_LABELS = {
  bachelor: 'کارشناسی',
  master: 'کارشناسی ارشد',
  doctorate: 'دکتری',
}

function formatLabel(form) {
  const ext = (form?.file_ext || '').replace(/^\./, '').toUpperCase()
  return ext ? `فرمت ${ext}` : 'فایل فرم'
}

function VersionAlternatives({ form, onDownload, busyId }) {
  const versions = form?.other_versions || []
  if (!versions.length) return null
  return (
    <div className="mt-2 border-t border-kntu-navy/15 pt-2 text-meta text-muted">
      <p className="mb-1">
        نسخهٔ دیگری از این فرم نیز موجود است؛ در صورت تمایل می‌توانید آن را دریافت کنید:
      </p>
      <div className="flex flex-wrap gap-1.5">
        {versions.map((version) => (
          <button
            key={version.doc_id}
            type="button"
            onClick={() => onDownload(version)}
            disabled={busyId === version.doc_id}
            className="inline-flex min-h-[36px] items-center gap-1 rounded-lg border border-borderSubtle bg-surface px-2.5 py-1 text-meta font-medium text-kntu-navy ui-hover-surface disabled:opacity-50 dark:text-kntu-navyLight"
          >
            <ArrowDownTrayIcon className="h-3.5 w-3.5" aria-hidden="true" />
            دریافت {version.version_label || `نسخه ${DEGREE_LABELS[version.degree] || ''}`.trim()} ({formatLabel(version)})
          </button>
        ))}
      </div>
    </div>
  )
}

/**
 * Deterministic form layers rendered under an assistant answer:
 *  - attachments: files sent because the student explicitly requested a form
 *  - offers: related forms the student can accept with one click
 */
export default function FormAttachments({ attachments = [], offers = [] }) {
  const toast = useToast()
  const [busyId, setBusyId] = useState(null)
  const [dismissed, setDismissed] = useState({})

  const handleDownload = async (form) => {
    if (!form?.doc_id) return
    setBusyId(form.doc_id)
    try {
      await downloadFormFile(form)
      toast.success('فایل فرم دانلود شد')
    } catch {
      toast.error('دریافت فایل فرم ناموفق بود')
    } finally {
      setBusyId(null)
    }
  }

  const visibleOffers = (offers || []).filter((offer) => !dismissed[offer.doc_id])
  if (!attachments?.length && !visibleOffers.length) return null

  return (
    <div className="mt-3 space-y-2" data-testid="form-attachments">
      {attachments.map((form) => (
        <div
          key={form.doc_id}
          className="rounded-lg border border-kntu-navy/25 bg-kntu-navy/5 p-3 dark:border-kntu-navyLight/30 dark:bg-kntu-navyLight/10"
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="flex items-center gap-1.5 text-meta font-semibold text-kntu-navy dark:text-kntu-navyLight">
                <DocumentTextIcon className="h-4 w-4 flex-shrink-0" aria-hidden="true" />
                فایل فرم پیوست شد
              </p>
              <p className="mt-0.5 text-sm font-medium text-ink">{form.title}</p>
              <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-meta text-muted">
                {form.degree && (
                  <span className="rounded bg-surfaceMuted px-1.5 py-0.5">
                    مقطع: {DEGREE_LABELS[form.degree] || form.degree}
                  </span>
                )}
                <span className="rounded bg-surfaceMuted px-1.5 py-0.5">{formatLabel(form)}</span>
                {form.version_label && (
                  <span className="rounded bg-surfaceMuted px-1.5 py-0.5">{form.version_label}</span>
                )}
              </p>
            </div>
            <button
              type="button"
              onClick={() => handleDownload(form)}
              disabled={busyId === form.doc_id}
              className="inline-flex min-h-[40px] flex-shrink-0 items-center gap-1.5 rounded-lg bg-kntu-navy px-3 py-1.5 text-sm font-medium text-white ui-press disabled:opacity-50"
            >
              <ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true" />
              {busyId === form.doc_id ? 'در حال دریافت…' : 'دریافت فایل'}
            </button>
          </div>
          <VersionAlternatives form={form} onDownload={handleDownload} busyId={busyId} />
        </div>
      ))}

      {visibleOffers.map((form) => (
        <div
          key={form.doc_id}
          className="rounded-lg border border-dashed border-kntu-navy/35 bg-surfaceSubtle p-3"
          data-testid="form-offer"
        >
          <p className="flex items-center gap-1.5 text-meta font-semibold text-kntu-navy dark:text-kntu-navyLight">
            <DocumentTextIcon className="h-4 w-4 flex-shrink-0" aria-hidden="true" />
            فرم مرتبط با این پرسش
          </p>
          <p className="mt-0.5 text-sm font-medium text-ink">
            {form.title}
            <span className="ms-1.5 text-meta font-normal text-muted">
              ({DEGREE_LABELS[form.degree] || form.degree} — {formatLabel(form)})
            </span>
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => handleDownload(form)}
              disabled={busyId === form.doc_id}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-kntu-navy px-3 py-1.5 text-sm font-medium text-white ui-press disabled:opacity-50"
            >
              <ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true" />
              {busyId === form.doc_id ? 'در حال دریافت…' : 'بله، فایل را بفرست'}
            </button>
            <button
              type="button"
              onClick={() => setDismissed((prev) => ({ ...prev, [form.doc_id]: true }))}
              className="inline-flex min-h-[40px] items-center rounded-lg border border-borderSubtle px-3 py-1.5 text-sm text-muted ui-hover-surface"
            >
              خیر، نیازی نیست
            </button>
          </div>
          <VersionAlternatives form={form} onDownload={handleDownload} busyId={busyId} />
        </div>
      ))}
    </div>
  )
}
