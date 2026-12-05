import { useEffect, useMemo, useState } from 'react'
import { TrashIcon } from '@heroicons/react/24/outline'
import Button from '../../ui/Button'
import Modal from '../../ui/Modal'
import { Field, Input, Select, Textarea } from '../../ui/Field'
import {
  JALALI_MONTHS,
  isoFromJalali,
  jalaliFromIso,
  jalaaliMonthLength,
  toPersianDigits,
} from '../../../utils/jalali'
import { AUDIENCES, EVENT_TYPES } from './calendarUtils'

const inputClass =
  'h-11 rounded-lg border border-border bg-surface text-sm px-2 text-ink focus:outline-none focus-visible:outline-none focus:border-primary focus:ring-2 focus:ring-primary'

function DateSelects({ value, onChange, years, label }) {
  const days = jalaaliMonthLength(value.jy, value.jm)
  const set = (patch) => onChange({ ...value, ...patch })

  return (
    <fieldset>
      <legend className="mb-1 block text-xs font-medium text-subtle dark:text-night-muted">{label}</legend>
      <div className="flex items-center gap-1.5">
        <select
          className={inputClass}
          value={value.jd}
          onChange={(event) => set({ jd: Number(event.target.value) })}
          aria-label={`${label} — روز`}
        >
          {Array.from({ length: days }, (_, index) => index + 1).map((day) => (
            <option key={day} value={day}>{toPersianDigits(day)}</option>
          ))}
        </select>
        <select
          className={inputClass}
          value={value.jm}
          onChange={(event) => set({ jm: Number(event.target.value), jd: 1 })}
          aria-label={`${label} — ماه`}
        >
          {JALALI_MONTHS.map((month, index) => (
            <option key={month} value={index + 1}>{month}</option>
          ))}
        </select>
        <select
          className={inputClass}
          value={value.jy}
          onChange={(event) => set({ jy: Number(event.target.value), jd: 1 })}
          aria-label={`${label} — سال`}
        >
          {years.map((year) => (
            <option key={year} value={year}>{toPersianDigits(year)}</option>
          ))}
        </select>
      </div>
    </fieldset>
  )
}

export default function EventFormModal({
  open,
  initialDateIso,
  editing,
  years,
  onClose,
  onSubmit,
  onDelete,
}) {
  const initial = useMemo(() => {
    const base = editing?.start_date || initialDateIso
    const start = jalaliFromIso(base)
    const end = jalaliFromIso(editing?.end_date || base)
    return {
      title: editing?.title || '',
      description: editing?.description || '',
      event_type: editing?.event_type || 'add_drop',
      audience: editing?.audience || 'all',
      startJy: start.jy,
      startJm: start.jm,
      startJd: start.jd,
      multiDay: Boolean(editing?.end_date),
      endJy: end.jy,
      endJm: end.jm,
      endJd: end.jd,
    }
  }, [editing, initialDateIso])

  const [form, setForm] = useState(initial)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (open) {
      setForm(initial)
      setError('')
    }
  }, [open, initial])

  if (!open) return null

  const submit = async () => {
    const startIso = isoFromJalali(form.startJy, form.startJm, form.startJd)
    const endIso = form.multiDay
      ? isoFromJalali(form.endJy, form.endJm, form.endJd)
      : null
    if (!form.title.trim()) {
      setError('عنوان رویداد الزامی است.')
      return
    }
    if (endIso && endIso < startIso) {
      setError('تاریخ پایان نمی‌تواند قبل از شروع باشد.')
      return
    }
    setSaving(true)
    setError('')
    try {
      await onSubmit({
        title: form.title.trim(),
        description: form.description.trim() || null,
        event_type: form.event_type,
        audience: form.audience,
        start_date: startIso,
        end_date: endIso,
      })
      onClose()
    } catch (err) {
      setError(err?.response?.data?.detail || 'ذخیره رویداد ناموفق بود.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editing ? 'ویرایش رویداد تقویم' : 'افزودن رویداد تقویم'}
      description={editing ? 'تغییرات برای همهٔ مسئولان آموزش قابل مشاهده است.' : 'رویداد برای همهٔ مسئولان آموزش قابل مشاهده است.'}
      size="md"
      footer={
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          {editing ? (
            <Button variant="ghost" icon={TrashIcon} onClick={onDelete} className="!text-danger">
              حذف
            </Button>
          ) : (
            <span />
          )}
          <div className="flex items-center gap-2">
            <Button variant="secondary" onClick={onClose}>انصراف</Button>
            <Button onClick={submit} loading={saving}>ذخیره</Button>
          </div>
        </div>
      }
    >
      <div data-testid="calendar-event-form" className="space-y-4">
        <Field label="عنوان" required>
          <Input
            value={form.title}
            onChange={(event) => setForm({ ...form, title: event.target.value })}
            placeholder="مثلاً حذف و اضافه کارشناسی"
            required
            data-autofocus
            data-testid="calendar-event-title"
          />
        </Field>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="نوع رویداد">
            <Select
              value={form.event_type}
              onChange={(event) => setForm({ ...form, event_type: event.target.value })}
              data-testid="calendar-event-type"
            >
              {EVENT_TYPES.map((type) => (
                <option key={type.key} value={type.key}>{type.label}</option>
              ))}
            </Select>
          </Field>
          <Field label="مقطع">
            <Select
              value={form.audience}
              onChange={(event) => setForm({ ...form, audience: event.target.value })}
              data-testid="calendar-event-audience"
            >
              {AUDIENCES.map((audience) => (
                <option key={audience.key} value={audience.key}>{audience.label}</option>
              ))}
            </Select>
          </Field>
        </div>

        <DateSelects
          label="تاریخ شروع"
          years={years}
          value={{ jy: form.startJy, jm: form.startJm, jd: form.startJd }}
          onChange={(value) => setForm({ ...form, startJy: value.jy, startJm: value.jm, startJd: value.jd })}
        />

        <label className="flex min-h-11 items-center gap-2 text-sm text-ink">
          <input
            type="checkbox"
            checked={form.multiDay}
            onChange={(event) => setForm({ ...form, multiDay: event.target.checked })}
            className="h-5 w-5 rounded border-border text-primary focus:ring-primary dark:bg-night-900"
          />
          چندروزه است (تاریخ پایان دارد)
        </label>

        {form.multiDay && (
          <DateSelects
            label="تاریخ پایان"
            years={years}
            value={{ jy: form.endJy, jm: form.endJm, jd: form.endJd }}
            onChange={(value) => setForm({ ...form, endJy: value.jy, endJm: value.jm, endJd: value.jd })}
          />
        )}

        <Field label="توضیح (اختیاری)">
          <Textarea
            rows={3}
            value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
            placeholder="جزئیات، لینک یا نکته‌ای برای همکاران"
            data-testid="calendar-event-description"
          />
        </Field>

        {error && (
          <p role="alert" data-testid="calendar-event-error" className="text-xs text-danger">
            {error}
          </p>
        )}
      </div>
    </Modal>
  )
}
