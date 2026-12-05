import { useEffect, useRef, useState } from 'react'
import {
  ArrowPathIcon,
  CheckCircleIcon,
  CloudArrowUpIcon,
  DocumentArrowDownIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import Button from '../../components/ui/Button'
import Spinner from '../../components/ui/Spinner'
import { createJob } from '../../services/ingestionService'
import { useToast } from '../../context/ToastContext'
import {
  MAX_FILE_SIZE_BYTES,
  MAX_FILE_SIZE_MB,
  SAMPLE_PDF_HREF,
  SAMPLE_PDF_NAME,
  formatFileSize,
  toFa,
} from '../../utils/ingestion'

// Step 1 — upload and convert. This is the only place in the app that calls
// POST /api/ingestion/jobs; review and publish only use the existing job
// endpoints. The upload bar is driven by axios' real onUploadProgress.
export default function ConverterStep({ onJobCreated, onCancel, onDirtyChange }) {
  const toast = useToast()
  const [file, setFile] = useState(null)
  const [dragging, setDragging] = useState(false)
  const [phase, setPhase] = useState('idle') // idle | uploading | processing
  const [uploadPct, setUploadPct] = useState(0)
  const [error, setError] = useState('')
  const inputRef = useRef(null)

  const isBusy = phase === 'uploading' || phase === 'processing'

  useEffect(() => {
    onDirtyChange?.(Boolean(file))
  }, [file, onDirtyChange])

  const openPicker = () => {
    if (!isBusy) inputRef.current?.click()
  }

  const handleFileSelect = (selectedFile) => {
    if (!selectedFile || isBusy) return
    if (!selectedFile.name.toLowerCase().endsWith('.pdf')) {
      setError('تنها فایل‌های با پسوند .pdf مجاز هستند.')
      return
    }
    if (selectedFile.size <= 0) {
      setError('فایل انتخابی خالی است.')
      return
    }
    if (selectedFile.size > MAX_FILE_SIZE_BYTES) {
      setError(`حجم فایل نباید بیشتر از ${toFa(MAX_FILE_SIZE_MB)} مگابایت باشد.`)
      return
    }
    setError('')
    setFile(selectedFile)
  }

  const handleRemoveFile = () => {
    if (isBusy) return
    setFile(null)
    setError('')
    if (inputRef.current) inputRef.current.value = ''
  }

  const handleDrop = (event) => {
    event.preventDefault()
    setDragging(false)
    if (event.dataTransfer.files && event.dataTransfer.files[0]) {
      handleFileSelect(event.dataTransfer.files[0])
    }
  }

  const handleStartConversion = async () => {
    if (!file || isBusy) return
    setError('')
    setPhase('uploading')
    setUploadPct(0)
    try {
      const job = await createJob(file, (event) => {
        if (event.total && event.total > 0) {
          const pct = Math.min(100, Math.round((event.loaded * 100) / event.total))
          setUploadPct(pct)
          if (pct >= 100) setPhase('processing')
        } else {
          // Some browsers do not report a total; move straight to processing.
          setPhase('processing')
        }
      })
      toast.success('فایل با موفقیت تبدیل شد و ساختار اولیه استخراج گردید.')
      onJobCreated?.(job)
    } catch (err) {
      const msg =
        err.response?.data?.detail ||
        'خطا در تبدیل فایل PDF. لطفاً مطمئن شوید فایل متنی است و رمز ندارد.'
      setError(msg)
      toast.error(msg)
      setPhase('idle')
    }
  }

  return (
    <div className="space-y-5">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_310px]">
        {/* Drop zone: drag & drop, click and keyboard all open the picker. */}
        <div
          role="button"
          tabIndex={isBusy ? -1 : 0}
          aria-label="انتخاب فایل PDF آیین‌نامه"
          aria-disabled={isBusy || undefined}
          data-testid="upload-dropzone"
          onDragOver={(event) => {
            event.preventDefault()
            if (!isBusy) setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          onClick={openPicker}
          onKeyDown={(event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault()
              openPicker()
            }
          }}
          className={`min-h-[280px] sm:min-h-[320px] rounded-2xl border-2 border-dashed p-6 sm:p-10 flex flex-col items-center justify-center text-center transition-all ui-hover-border focus:outline-none focus-visible:ring-2 focus-visible:ring-kntu-navy/40 dark:focus-visible:ring-kntu-navyLight/40 ${
            isBusy ? 'cursor-default opacity-70' : 'cursor-pointer'
          } ${
            dragging
              ? 'border-kntu-navy bg-kntu-navy/5 dark:border-kntu-navyLight dark:bg-kntu-navyLight/10'
              : 'border-kntu-gray-300 dark:border-night-border bg-white dark:bg-night-850'
          }`}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="hidden"
            disabled={isBusy}
            data-testid="upload-input"
            onChange={(event) => handleFileSelect(event.target.files?.[0])}
          />
          <div className="h-16 w-16 mb-4 rounded-2xl bg-kntu-navy/10 dark:bg-kntu-navyLight/15 text-kntu-navy dark:text-kntu-navyLight flex items-center justify-center">
            <CloudArrowUpIcon className="h-8 w-8" aria-hidden="true" />
          </div>
          <h2 className="text-base sm:text-lg font-bold text-kntu-gray-900 dark:text-night-text mb-2">
            فایل PDF آیین‌نامه را اینجا رها کنید
          </h2>
          <p className="text-xs sm:text-sm text-kntu-gray-600 dark:text-night-muted max-w-md">
            یا برای انتخاب فایل کلیک کنید. با کیبورد روی این کادر بروید و Enter بزنید.
          </p>
          <span className="mt-4 inline-flex items-center gap-2 h-11 px-4 rounded-lg bg-kntu-navy/5 dark:bg-night-800 text-xs sm:text-sm font-medium text-kntu-navy dark:text-night-text">
            <DocumentTextIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            PDF (متنی یا اسکن‌شده)، حداکثر {toFa(MAX_FILE_SIZE_MB)} مگابایت
          </span>
        </div>

        {/* Persistent upload guide (replaces the intro page checklist here). */}
        <aside
          className="rounded-xl border border-kntu-gray-200 dark:border-night-border bg-white dark:bg-night-850 p-4 space-y-3"
          data-testid="upload-guide"
        >
          <h2 className="text-sm font-bold text-kntu-gray-900 dark:text-night-text">
            پیش از بارگذاری
          </h2>
          <ul className="space-y-2.5 text-xs leading-relaxed text-kntu-gray-700 dark:text-night-text">
            <li className="flex items-start gap-2">
              <DocumentTextIcon className="h-[18px] w-[18px] shrink-0 text-kntu-navy dark:text-kntu-navyLight" aria-hidden="true" />
              <span>PDF متنی و تصویر اسکن‌شده هر دو پشتیبانی می‌شوند.</span>
            </li>
            <li className="flex items-start gap-2">
              <CloudArrowUpIcon className="h-[18px] w-[18px] shrink-0 text-kntu-navy dark:text-kntu-navyLight" aria-hidden="true" />
              <span>
                حجم فایل حداکثر {toFa(MAX_FILE_SIZE_MB)} مگابایت است؛ فایل‌های
                بزرگ‌تر به‌صورت خودکار تکه‌تکه تبدیل می‌شوند.
              </span>
            </li>
            <li className="flex items-start gap-2">
              <LockClosedIcon className="h-[18px] w-[18px] shrink-0 text-kntu-navy dark:text-kntu-navyLight" aria-hidden="true" />
              <span>فایل نباید رمز عبور داشته باشد.</span>
            </li>
          </ul>
          <a
            href={SAMPLE_PDF_HREF}
            download={SAMPLE_PDF_NAME}
            data-testid="wizard-sample-download"
            className="inline-flex items-center gap-2 h-11 px-3 rounded-lg text-xs font-medium text-kntu-navy dark:text-kntu-navyLight ui-hover-row"
          >
            <DocumentArrowDownIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            دانلود نمونهٔ PDF متنی
          </a>
        </aside>
      </div>

      {file && (
        <div
          className="flex flex-col sm:flex-row sm:items-center gap-3 rounded-xl border border-kntu-navy/20 dark:border-night-border bg-kntu-navy/5 dark:bg-night-800 p-3 sm:p-4"
          data-testid="selected-file-card"
        >
          <div className="h-11 w-11 rounded-lg bg-white dark:bg-night-900 text-kntu-navy dark:text-kntu-navyLight flex items-center justify-center shrink-0 border border-kntu-gray-200 dark:border-night-border">
            <DocumentTextIcon className="h-6 w-6" aria-hidden="true" />
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-bold text-kntu-gray-900 dark:text-night-text break-all">
              {file.name}
            </p>
            <p className="text-xs text-kntu-gray-600 dark:text-night-muted mt-0.5">
              {formatFileSize(file.size)} · PDF
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Button
              variant="secondary"
              size="md"
              onClick={(event) => {
                event.stopPropagation()
                openPicker()
              }}
              disabled={isBusy}
              icon={ArrowPathIcon}
              data-testid="change-file"
            >
              تغییر فایل
            </Button>
            <Button
              variant="ghost"
              size="md"
              onClick={handleRemoveFile}
              disabled={isBusy}
              aria-label="حذف فایل انتخاب‌شده"
              data-testid="remove-file"
            >
              <XMarkIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              <span className="sm:hidden">حذف</span>
            </Button>
          </div>
        </div>
      )}

      {(phase === 'uploading' || phase === 'processing') && (
        <div
          className="p-4 sm:p-5 rounded-xl border border-kntu-navy/15 dark:border-night-border bg-white dark:bg-night-850 space-y-2"
          aria-busy="true"
          aria-live="polite"
          data-testid="upload-progress"
        >
          <div className="flex items-center justify-between gap-3 text-xs font-medium text-kntu-gray-700 dark:text-night-text">
            <span>
              {phase === 'uploading'
                ? 'در حال ارسال فایل به سرور…'
                : 'در حال تبدیل PDF به مارک‌داون با هوش مصنوعی…'}
            </span>
            <span className="tabular-nums font-bold">{toFa(uploadPct)}٪</span>
          </div>
          <div
            role="progressbar"
            aria-valuenow={uploadPct}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="پیشرفت بارگذاری فایل"
            className="h-2.5 w-full bg-kntu-gray-200 dark:bg-night-700 rounded-full overflow-hidden"
          >
            <div
              className={`h-full rounded-full transition-all duration-250 ease-out ${
                phase === 'processing'
                  ? 'bg-kntu-green'
                  : 'bg-kntu-navy dark:bg-kntu-navyLight'
              }`}
              style={{ width: `${uploadPct}%` }}
            />
          </div>
          {phase === 'processing' && (
            <div className="flex items-center gap-2 text-xs text-kntu-gray-600 dark:text-night-muted pt-1">
              <Spinner size="sm" />
              <span>محتوای سند در حال پردازش است؛ این مرحله ممکن است چند لحظه طول بکشد.</span>
            </div>
          )}
        </div>
      )}

      {error && (
        <div
          role="alert"
          data-testid="upload-error"
          className="p-4 rounded-xl bg-red-50 dark:bg-red-500/10 border border-red-200 dark:border-red-500/30 text-red-700 dark:text-red-400 text-xs sm:text-sm flex items-start gap-2"
        >
          <ExclamationTriangleIcon className="h-5 w-5 flex-shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      <div className="flex flex-col-reverse sm:flex-row sm:items-center justify-between gap-3 pt-4 border-t border-kntu-gray-200 dark:border-night-border">
        <Button variant="ghost" size="md" onClick={onCancel} disabled={isBusy}>
          انصراف
        </Button>
        <Button
          variant="primary"
          size="md"
          onClick={handleStartConversion}
          disabled={!file || isBusy}
          loading={isBusy}
          loadingText={
            phase === 'uploading' ? 'در حال ارسال فایل…' : 'در حال تبدیل PDF به مارک‌داون…'
          }
          icon={CheckCircleIcon}
          data-testid="start-conversion"
          className="w-full sm:w-auto"
        >
          تبدیل و رفتن به بازبینی ساختار
        </Button>
      </div>
    </div>
  )
}
