import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowUpTrayIcon,
  CheckCircleIcon,
  DocumentArrowUpIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'
import Button from '../ui/Button'
import Modal from '../ui/Modal'
import DocumentUploadZone from './DocumentUploadZone'

function ChoiceCard({ icon: Icon, title, description, action, primary = false }) {
  return (
    <div
      className={`flex h-full flex-col gap-3 rounded-xl border p-4 ${
        primary
          ? 'border-kntu-navy/30 bg-kntu-navy/5 dark:border-kntu-navyLight/30 dark:bg-kntu-navyLight/10'
          : 'border-borderSubtle bg-surface'
      }`}
    >
      <span
        className={`grid h-10 w-10 place-items-center rounded-lg ${
          primary
            ? 'bg-kntu-navy text-white dark:bg-kntu-navyLight dark:text-night-950'
            : 'bg-surfaceMuted text-primary'
        }`}
      >
        <Icon className="h-5 w-5" aria-hidden="true" />
      </span>
      <div className="flex-1">
        <p className="text-sm font-semibold text-ink">{title}</p>
        <p className="mt-1 text-meta leading-relaxed text-muted">{description}</p>
      </div>
      {action}
    </div>
  )
}

export default function DocumentUploadModal({ open, onClose, onUploaded, startInQuick = false }) {
  const [mode, setMode] = useState(startInQuick ? 'quick' : 'choose')
  const [uploadedCount, setUploadedCount] = useState(0)

  useEffect(() => {
    if (!open) return
    setMode(startInQuick ? 'quick' : 'choose')
    setUploadedCount(0)
  }, [open, startInQuick])

  const handleUploaded = (docs) => {
    const list = Array.isArray(docs) ? docs : [docs]
    setUploadedCount(list.length)
    onUploaded?.(list)
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={mode === 'quick' ? 'بارگذاری سریع' : 'افزودن سند'}
      description={
        mode === 'quick'
          ? 'فایل‌های Markdown بعد از بارگذاری در موتور RAG ایندکس می‌شوند.'
          : 'برای آیین‌نامه‌ها ویزارد را انتخاب کنید؛ برای فایل‌های آمادهٔ متنی، بارگذاری سریع مناسب است.'
      }
      size="lg"
      footer={
        <>
          {mode === 'quick' && uploadedCount === 0 && (
            <Button variant="ghost" onClick={() => setMode('choose')}>
              بازگشت به انتخاب مسیر
            </Button>
          )}
          <Button variant="ghost" onClick={onClose}>
            بستن
          </Button>
        </>
      }
    >
      <div data-testid="document-upload-modal">
        {mode === 'choose' ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <ChoiceCard
              primary
              icon={SparklesIcon}
              title="ویزارد آیین‌نامه (مسیر اصلی)"
              description="بارگذاری PDF، تبدیل هوشمند، استخراج ساختار تبصره‌ها و بازبینی پیش از انتشار."
              action={
                <Link
                  to="/officer/ingest/wizard"
                  onClick={onClose}
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-kntu-navy px-4 text-sm font-medium text-white shadow-sm ui-hover-primary ui-press dark:bg-kntu-navyLight dark:text-night-950"
                  data-testid="upload-open-wizard"
                >
                  <SparklesIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                  شروع ویزارد
                </Link>
              }
            />
            <ChoiceCard
              icon={DocumentArrowUpIcon}
              title="بارگذاری سریع"
              description="افزودن فایل‌های .md، .pdf، .txt یا .docx که از قبل آماده شده‌اند."
              action={
                <Button
                  variant="ghost"
                  onClick={() => setMode('quick')}
                  data-testid="upload-open-quick"
                >
                  <ArrowUpTrayIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                  انتخاب فایل
                </Button>
              }
            />
          </div>
        ) : uploadedCount > 0 ? (
          <div className="rounded-xl border border-success/30 bg-success/5 p-5 text-center animate-fadeIn">
            <CheckCircleIcon className="mx-auto h-10 w-10 text-success" aria-hidden="true" />
            <p className="mt-3 text-sm font-semibold text-ink">
              {uploadedCount.toLocaleString('fa-IR')} سند بارگذاری شد
            </p>
            <p className="mt-1 text-meta text-muted">
              فهرست و آمار پایین به‌صورت خودکار به‌روزرسانی شدند. اگر سندی در وضعیت خطا ماند، از منوی
              سه‌نقطهٔ همان ردیف «بازایندکس» را بزنید.
            </p>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              <Button variant="primary" onClick={() => setUploadedCount(0)}>
                بارگذاری سند دیگر
              </Button>
              <Button variant="ghost" onClick={onClose}>
                بستن
              </Button>
            </div>
          </div>
        ) : (
          <DocumentUploadZone onUploaded={handleUploaded} />
        )}
      </div>
    </Modal>
  )
}
