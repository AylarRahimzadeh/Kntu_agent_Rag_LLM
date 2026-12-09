import { useEffect, useMemo, useState } from 'react'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import { Field, Input, Select } from '../ui/Field'
import { updateDocumentMetadata } from '../../services/documentService'
import * as datasetService from '../../services/datasetService'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'

const STATUS_OPTIONS = [
  { value: 'current', label: 'جاری' },
  { value: 'superseded', label: 'منسوخ' },
  { value: 'archived', label: 'بایگانی‌شده' },
  { value: 'amended', label: 'اصلاح‌شده' },
  { value: 'draft', label: 'پیش‌نویس' },
]

function toEnDigits(value) {
  return String(value ?? '').replace(/[۰-۹٠-٩]/g, (ch) => {
    const code = ch.charCodeAt(0)
    if (code >= 0x06f0 && code <= 0x06f9) return String(code - 0x06f0)
    if (code >= 0x0660 && code <= 0x0669) return String(code - 0x0660)
    return ch
  })
}

function isValidJalaliInput(value) {
  const text = toEnDigits(value).trim()
  if (!text || text === '-') return true
  const match = /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$/.exec(text)
  if (!match) return false
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  return year < 1700 && month >= 1 && month <= 12 && day >= 1 && day <= 31
}

function emptyToDash(value) {
  const text = toEnDigits(value).trim()
  return text ? text : '-'
}

export default function DocumentMetadataModal({
  doc,
  open,
  onClose,
  onSaved,
  variant = 'document',
}) {
  const toast = useToast()
  const { currentUser } = useAuth()
  const isSuper = currentUser?.admin_level === 'super'
  const isDataset = variant === 'dataset'

  const [documentForm, setDocumentForm] = useState({
    regulation_title: '',
    regulation_year: '',
    approval_date: '',
    issued_by: '',
    is_current: true,
  })
  const [datasetForm, setDatasetForm] = useState({
    status: 'current',
    approval_date: '-',
    amendment_date: '-',
    effective_date: '-',
    valid_until: '-',
    parent_doc_id: '-',
    amends: '-',
    supersedes: '-',
    superseded_by: '-',
  })
  const [saving, setSaving] = useState(false)
  const [reindexPending, setReindexPending] = useState(false)

  useEffect(() => {
    if (!doc) return
    setReindexPending(Boolean(doc.reindex_pending))
    if (isDataset) {
      setDatasetForm({
        status: doc.status || 'current',
        approval_date: doc.approval_date || '-',
        amendment_date: doc.amendment_date || '-',
        effective_date: doc.effective_date || '-',
        valid_until: doc.valid_until || '-',
        parent_doc_id: doc.parent_doc_id || '-',
        amends: doc.amends || '-',
        supersedes: doc.supersedes || '-',
        superseded_by: doc.superseded_by || '-',
      })
      return
    }
    setDocumentForm({
      regulation_title: doc.regulation_title || '',
      regulation_year: doc.regulation_year ?? '',
      approval_date: doc.approval_date || '',
      issued_by: doc.issued_by || '',
      is_current: doc.is_current !== false,
    })
  }, [doc, isDataset])

  const setDocumentField = (key, value) =>
    setDocumentForm((prev) => ({ ...prev, [key]: value }))
  const setDatasetField = (key, value) =>
    setDatasetForm((prev) => ({ ...prev, [key]: value }))

  const parentApprovalDate = useMemo(
    () => doc?.parent_approval_date || doc?.parent?.approval_date || '-',
    [doc],
  )

  const handleSave = async () => {
    if (!doc) return
    if (isDataset && !isSuper) {
      toast.error('ویرایش فراداده فقط توسط سوپروایزر مجاز است')
      return
    }
    const dateFields = isDataset
      ? ['approval_date', 'amendment_date', 'effective_date', 'valid_until']
      : ['approval_date']
    for (const field of dateFields) {
      const value = isDataset ? datasetForm[field] : documentForm[field]
      if (!isValidJalaliInput(value)) {
        toast.error('تاریخ باید شمسی و به قالب YYYY/MM/DD باشد')
        return
      }
    }

    setSaving(true)
    try {
      if (isDataset) {
        const updated = await datasetService.patchDocumentMetadata(doc.doc_id, {
          status: datasetForm.status,
          approval_date: emptyToDash(datasetForm.approval_date),
          amendment_date: emptyToDash(datasetForm.amendment_date),
          effective_date: emptyToDash(datasetForm.effective_date),
          valid_until: emptyToDash(datasetForm.valid_until),
          parent_doc_id: emptyToDash(datasetForm.parent_doc_id),
          amends: emptyToDash(datasetForm.amends),
          supersedes: emptyToDash(datasetForm.supersedes),
          superseded_by: emptyToDash(datasetForm.superseded_by),
        })
        const pending = Boolean(
          updated.reindex_pending || updated.metadata_update?.reindex_pending,
        )
        setReindexPending(pending)
        toast.success(
          pending
            ? 'فراداده ذخیره شد؛ بازسازی ایندکس/موتور لازم است.'
            : 'فراداده ذخیره شد.',
        )
        onSaved?.(updated)
        onClose?.()
        return
      }

      const rawYear = toEnDigits(documentForm.regulation_year).trim()
      const updated = await updateDocumentMetadata(doc.id, {
        regulation_title: documentForm.regulation_title.trim() || null,
        regulation_year: rawYear ? Number(rawYear) : null,
        approval_date: toEnDigits(documentForm.approval_date).trim() || null,
        issued_by: documentForm.issued_by.trim() || null,
        is_current: Boolean(documentForm.is_current),
      })
      toast.success('شناسنامه سند ذخیره شد. در صورت اتصال موتور، سند دوباره ایندکس می‌شود.')
      onSaved?.(updated)
      onClose?.()
    } catch (err) {
      const detail = err.response?.data?.detail
      const message =
        detail?.errors?.[0]?.message ||
        (typeof detail === 'string' ? detail : null) ||
        'خطا در ذخیره فراداده سند'
      toast.error(message)
    } finally {
      setSaving(false)
    }
  }

  const title = isDataset ? 'ویرایش فراداده سند' : 'شناسنامه آیین‌نامه'
  const fileLabel = isDataset ? doc?.source_path : doc?.original_name

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={saving}>
            انصراف
          </Button>
          <Button
            variant="primary"
            onClick={handleSave}
            loading={saving}
            disabled={isDataset && !isSuper}
          >
            ذخیره
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        {doc && (
          <p className="text-xs text-muted">
            {isDataset ? 'فایل' : 'سند'}:{' '}
            <bdi className="font-mono">{fileLabel || doc.doc_id || doc.id}</bdi>
          </p>
        )}

        {isDataset && !isSuper && (
          <p className="rounded-lg bg-amber-50 p-2.5 text-xs text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
            ویرایش فراداده فقط توسط سوپروایزر (مدیر کل سامانه) مجاز است.
          </p>
        )}

        {isDataset ? (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="وضعیت">
                <Select
                  value={datasetForm.status}
                  onChange={(e) => setDatasetField('status', e.target.value)}
                  disabled={!isSuper}
                >
                  {STATUS_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="تاریخ تصویب" hint="شمسی: YYYY/MM/DD">
                <Input
                  value={datasetForm.approval_date}
                  onChange={(e) => setDatasetField('approval_date', e.target.value)}
                  dir="ltr"
                  placeholder="1402/07/01"
                  disabled={!isSuper}
                />
              </Field>
              <Field label="تاریخ الحاقیه/اصلاحیه" hint="شمسی: YYYY/MM/DD">
                <Input
                  value={datasetForm.amendment_date}
                  onChange={(e) => setDatasetField('amendment_date', e.target.value)}
                  dir="ltr"
                  placeholder="1394/02/01"
                  disabled={!isSuper}
                />
              </Field>
              <Field label="تاریخ اجرا" hint="شمسی: YYYY/MM/DD">
                <Input
                  value={datasetForm.effective_date}
                  onChange={(e) => setDatasetField('effective_date', e.target.value)}
                  dir="ltr"
                  placeholder="1402/07/01"
                  disabled={!isSuper}
                />
              </Field>
              <Field label="اعتبار تا" hint="شمسی: YYYY/MM/DD">
                <Input
                  value={datasetForm.valid_until}
                  onChange={(e) => setDatasetField('valid_until', e.target.value)}
                  dir="ltr"
                  placeholder="-"
                  disabled={!isSuper}
                />
              </Field>
              <Field label="سند والد" hint="doc_id؛ خالی یعنی ندارد">
                <Input
                  value={datasetForm.parent_doc_id}
                  onChange={(e) => setDatasetField('parent_doc_id', e.target.value)}
                  dir="ltr"
                  placeholder="doctorate-regulation-001"
                  disabled={!isSuper}
                />
              </Field>
              <Field label="تاریخ تصویب سند والد" hint="فقط‌خواندنی از ردیف والد">
                <Input value={parentApprovalDate} dir="ltr" disabled />
              </Field>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <Field label="amends" hint="doc_id">
                <Input
                  value={datasetForm.amends}
                  onChange={(e) => setDatasetField('amends', e.target.value)}
                  dir="ltr"
                  placeholder="-"
                  disabled={!isSuper}
                />
              </Field>
              <Field label="supersedes" hint="doc_id">
                <Input
                  value={datasetForm.supersedes}
                  onChange={(e) => setDatasetField('supersedes', e.target.value)}
                  dir="ltr"
                  placeholder="-"
                  disabled={!isSuper}
                />
              </Field>
              <Field label="superseded_by" hint="doc_id">
                <Input
                  value={datasetForm.superseded_by}
                  onChange={(e) => setDatasetField('superseded_by', e.target.value)}
                  dir="ltr"
                  placeholder="-"
                  disabled={!isSuper}
                />
              </Field>
            </div>

            {reindexPending && (
              <p className="rounded-lg bg-amber-50 p-2.5 text-xs leading-relaxed text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                reindex_pending فعال است؛ پس از تأیید، chunks/index موتور باید
                بازسازی شود.
              </p>
            )}
            <p className="rounded-lg bg-surfaceSubtle p-2.5 text-xs leading-relaxed text-muted">
              تاریخ‌ها شمسی هستند و هیچ تبدیل میلادی انجام نمی‌شود. خالی یا `-`
              یعنی تاریخ ثبت نشده است.
            </p>
          </>
        ) : (
          <>
            <Field label="عنوان آیین‌نامه">
              <Input
                value={documentForm.regulation_title}
                onChange={(e) => setDocumentField('regulation_title', e.target.value)}
                data-autofocus
              />
            </Field>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="سال تصویب">
                <Input
                  inputMode="numeric"
                  value={documentForm.regulation_year}
                  onChange={(e) => setDocumentField('regulation_year', e.target.value)}
                  dir="ltr"
                  placeholder="1392"
                />
              </Field>
              <Field label="تاریخ تصویب" hint="قالب: ۱۳۹۲/۱۰/۰۹">
                <Input
                  value={documentForm.approval_date}
                  onChange={(e) => setDocumentField('approval_date', e.target.value)}
                  dir="ltr"
                  placeholder="1392/10/09"
                />
              </Field>
            </div>

            <Field label="مرجع تصویب">
              <Input
                value={documentForm.issued_by}
                onChange={(e) => setDocumentField('issued_by', e.target.value)}
                placeholder="شورای آموزشی دانشگاه"
              />
            </Field>

            <label className="flex items-center gap-2 text-sm text-ink">
              <input
                type="checkbox"
                checked={Boolean(documentForm.is_current)}
                onChange={(e) => setDocumentField('is_current', e.target.checked)}
                className="h-4 w-4 rounded border-kntu-gray-300 text-kntu-navy focus:ring-kntu-navy"
              />
              این سند نسخه جاری/معتبر آیین‌نامه است
            </label>

            <p className="rounded-lg bg-surfaceSubtle p-2.5 text-xs leading-relaxed text-muted">
              با ذخیره این شناسنامه، متادیتا در فایل مارک‌داون ثبت و سند با عنوان و سال جدید در موتور RAG بازایندکس می‌شود.
            </p>
          </>
        )}
      </div>
    </Modal>
  )
}
