import { DocumentTextIcon, DocumentIcon } from '@heroicons/react/24/outline'
import Modal from '../ui/Modal'
import Badge from '../ui/Badge'

function formatBytes(bytes) {
  if (bytes == null) return '—'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('fa-IR', { year: 'numeric', month: 'long', day: 'numeric' })
}

function Row({ label, value }) {
  return (
    <div className="flex items-center justify-between py-2 border-b border-kntu-gray-100 dark:border-night-border last:border-0">
      <span className="text-sm text-kntu-gray-600 dark:text-night-muted">{label}</span>
      <span className="text-sm font-medium text-kntu-gray-900 dark:text-night-text">{value}</span>
    </div>
  )
}

function toFa(value) {
  return String(value ?? '').replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[Number(digit)])
}

export default function DocumentPreviewModal({ doc, open, onClose }) {
  if (!doc) return null
  const isPdf = doc.file_type === 'pdf'

  return (
    <Modal open={open} onClose={onClose} title="جزئیات سند" maxWidth="max-w-lg">
      <div className="flex items-center gap-3 mb-4">
        <div className="h-12 w-12 rounded-xl bg-kntu-navy/10 dark:bg-kntu-navyLight/10 flex items-center justify-center flex-shrink-0">
          {isPdf ? <DocumentIcon className="h-6 w-6 text-kntu-navy dark:text-kntu-navyLight" /> : <DocumentTextIcon className="h-6 w-6 text-kntu-navy dark:text-kntu-navyLight" />}
        </div>
        <div className="min-w-0">
          <p className="font-semibold text-kntu-gray-900 dark:text-night-text truncate">{doc.original_name}</p>
          <Badge value={doc.status} />
        </div>
      </div>

      <div className="rounded-lg border border-kntu-gray-200 dark:border-night-border px-4">
        <Row label="عنوان آیین‌نامه" value={doc.regulation_title || '—'} />
        <Row
          label="سال تصویب"
          value={
            doc.regulation_year
              ? `مصوب ${String(doc.regulation_year).replace(/\d/g, (d) => '۰۱۲۳۴۵۶۷۸۹'[Number(d)])}`
              : 'نامشخص'
          }
        />
        <Row label="تاریخ تصویب" value={doc.approval_date ? <span className="ltr">{doc.approval_date}</span> : '—'} />
        <Row label="مرجع تصویب" value={doc.issued_by || '—'} />
        <Row label="وضعیت نسخه" value={doc.is_current === false ? 'نسخه قدیمی' : 'نسخه جاری'} />
        <Row
          label="وضعیت شناسنامه"
          value={doc.metadata_confirmed ? 'تأییدشده توسط مسئول آموزش' : 'استخراج خودکار — در انتظار تأیید'}
        />
        <Row label="نوع فایل" value={isPdf ? 'PDF' : doc.file_type === 'markdown' ? 'Markdown' : doc.file_type} />
        <Row label="حجم" value={<span className="ltr">{formatBytes(doc.size_bytes)}</span>} />
        <Row label="بارگذاری توسط" value={doc.uploaded_by} />
        <Row label="تاریخ بارگذاری" value={formatDate(doc.uploaded_at)} />
        <Row label="شناسه ذخیره‌سازی" value={<span className="ltr text-xs">{doc.filename}</span>} />
      </div>

      {Array.isArray(doc.ocr_fallback_pages) && doc.ocr_fallback_pages.length > 0 && (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-800 dark:border-amber-800/40 dark:bg-amber-950/20 dark:text-amber-200">
          <p className="font-bold">این سند در {toFa(doc.ocr_fallback_pages.length)} صفحه با OCR جایگزین خوانده شده است.</p>
          <p className="mt-1">
            صفحات {doc.ocr_fallback_pages.map((page) => toFa(page)).join('، ')} با موتور محلی
            (Tesseract) استخراج شده‌اند و ممکن است چند کلمه یا خط نادرست باشند.
          </p>
        </div>
      )}

      <p className="text-xs text-kntu-gray-600 dark:text-night-muted mt-4 leading-relaxed bg-kntu-gray-50 dark:bg-night-800 rounded-lg p-3">
        پس از اتصال موتور پردازش، این سند به‌صورت سلسله‌مراتبی تکه‌بندی (chunking)، بُرداری‌سازی و در پایگاه برداری ایندکس می‌شود تا در پاسخ‌دهی قابل استناد باشد.
      </p>
    </Modal>
  )
}
