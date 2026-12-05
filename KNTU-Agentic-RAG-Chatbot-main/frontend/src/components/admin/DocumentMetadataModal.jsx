import { useEffect, useState } from 'react'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import { Field, Input } from '../ui/Field'
import { updateDocumentMetadata } from '../../services/documentService'
import { useToast } from '../../context/ToastContext'

function toEnDigits(value) {
  return String(value ?? '').replace(/[۰-۹٠-٩]/g, (ch) => {
    const code = ch.charCodeAt(0)
    if (code >= 0x06f0 && code <= 0x06f9) return String(code - 0x06f0)
    if (code >= 0x0660 && code <= 0x0669) return String(code - 0x0660)
    return ch
  })
}

export default function DocumentMetadataModal({ doc, open, onClose, onSaved }) {
  const toast = useToast()
  const [form, setForm] = useState({
    regulation_title: '',
    regulation_year: '',
    approval_date: '',
    issued_by: '',
    is_current: true,
  })
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!doc) return
    setForm({
      regulation_title: doc.regulation_title || '',
      regulation_year: doc.regulation_year ?? '',
      approval_date: doc.approval_date || '',
      issued_by: doc.issued_by || '',
      is_current: doc.is_current !== false,
    })
  }, [doc])

  const setField = (key, value) => setForm((prev) => ({ ...prev, [key]: value }))

  const handleSave = async () => {
    if (!doc) return
    setSaving(true)
    try {
      const rawYear = toEnDigits(form.regulation_year).trim()
      const updated = await updateDocumentMetadata(doc.id, {
        regulation_title: form.regulation_title.trim() || null,
        regulation_year: rawYear ? Number(rawYear) : null,
        approval_date: toEnDigits(form.approval_date).trim() || null,
        issued_by: form.issued_by.trim() || null,
        is_current: Boolean(form.is_current),
      })
      toast.success('شناسنامه سند ذخیره شد. در صورت اتصال موتور، سند دوباره ایندکس می‌شود.')
      onSaved?.(updated)
      onClose?.()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'خطا در ذخیره شناسنامه سند')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="شناسنامه آیین‌نامه"
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={saving}>
            انصراف
          </Button>
          <Button variant="primary" onClick={handleSave} loading={saving}>
            ذخیره شناسنامه
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        {doc && (
          <p className="text-xs text-muted">
            فایل: <bdi className="font-mono">{doc.original_name}</bdi>
          </p>
        )}

        <Field label="عنوان آیین‌نامه">
          <Input
            value={form.regulation_title}
            onChange={(e) => setField('regulation_title', e.target.value)}
            data-autofocus
          />
        </Field>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="سال تصویب">
            <Input
              inputMode="numeric"
              value={form.regulation_year}
              onChange={(e) => setField('regulation_year', e.target.value)}
              dir="ltr"
              placeholder="1392"
            />
          </Field>
          <Field label="تاریخ تصویب" hint="قالب: ۱۳۹۲/۱۰/۰۹">
            <Input
              value={form.approval_date}
              onChange={(e) => setField('approval_date', e.target.value)}
              dir="ltr"
              placeholder="1392/10/09"
            />
          </Field>
        </div>

        <Field label="مرجع تصویب">
          <Input
            value={form.issued_by}
            onChange={(e) => setField('issued_by', e.target.value)}
            placeholder="شورای آموزشی دانشگاه"
          />
        </Field>

        <label className="flex items-center gap-2 text-sm text-ink">
          <input
            type="checkbox"
            checked={Boolean(form.is_current)}
            onChange={(e) => setField('is_current', e.target.checked)}
            className="h-4 w-4 rounded border-kntu-gray-300 text-kntu-navy focus:ring-kntu-navy"
          />
          این سند نسخه جاری/معتبر آیین‌نامه است
        </label>

        <p className="rounded-lg bg-surfaceSubtle p-2.5 text-xs leading-relaxed text-muted">
          با ذخیره این شناسنامه، متادیتا در فایل مارک‌داون ثبت و سند با عنوان و سال جدید در موتور RAG بازایندکس می‌شود.
        </p>
      </div>
    </Modal>
  )
}
