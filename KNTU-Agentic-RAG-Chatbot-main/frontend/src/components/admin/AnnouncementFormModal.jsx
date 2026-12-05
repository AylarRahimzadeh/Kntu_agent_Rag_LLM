import { useEffect, useState } from 'react'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import { Field, Input, Textarea, Select } from '../ui/Field'
import {
  AUDIENCE_OPTIONS,
  PRIORITY_OPTIONS,
  fromLocalDateTimeInput,
  toLocalDateTimeInput,
} from '../../utils/announcements'

const TITLE_MAX = 256
const CONTENT_MAX = 800
const AUDIENCES = AUDIENCE_OPTIONS.map((option) => option.value)

export default function AnnouncementFormModal({
  open,
  onClose,
  onSubmit,
  initialData,
  onDraftChange,
}) {
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [badgeText, setBadgeText] = useState('اطلاعیه')
  const [priority, setPriority] = useState('medium')
  const [audience, setAudience] = useState('all')
  const [startsAt, setStartsAt] = useState('')
  const [endsAt, setEndsAt] = useState('')
  const [isActive, setIsActive] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [errors, setErrors] = useState({})

  useEffect(() => {
    if (initialData) {
      setTitle(initialData.title || '')
      setContent(initialData.content || '')
      setBadgeText(initialData.badge_text || 'اطلاعیه')
      setPriority(initialData.priority || 'medium')
      setAudience(initialData.audience || 'all')
      setStartsAt(toLocalDateTimeInput(initialData.starts_at))
      setEndsAt(toLocalDateTimeInput(initialData.ends_at))
      setIsActive(initialData.is_active ?? true)
    } else {
      setTitle('')
      setContent('')
      setBadgeText('اطلاعیه')
      setPriority('medium')
      setAudience('all')
      setStartsAt('')
      setEndsAt('')
      setIsActive(true)
    }
    setErrors({})
  }, [initialData, open])

  // Live preview: the parent mirrors this draft into the landing banner while
  // the modal is open, so unsaved edits are visible immediately.
  useEffect(() => {
    if (!open) return
    onDraftChange?.({
      title,
      content,
      badge_text: badgeText,
      priority,
      audience,
      starts_at: fromLocalDateTimeInput(startsAt),
      ends_at: fromLocalDateTimeInput(endsAt),
      is_active: isActive,
      is_archived: initialData?.is_archived ?? false,
    })
  }, [
    open,
    title,
    content,
    badgeText,
    priority,
    audience,
    startsAt,
    endsAt,
    isActive,
    initialData,
    onDraftChange,
  ])

  const validate = () => {
    const next = {}
    const trimmedTitle = title.trim()
    const trimmedContent = content.trim()

    if (!trimmedTitle) next.title = 'عنوان اطلاعیه را وارد کنید.'
    else if (trimmedTitle.length > TITLE_MAX) next.title = `عنوان حداکثر ${TITLE_MAX} کاراکتر است.`

    if (!trimmedContent) next.content = 'متن اطلاعیه را وارد کنید.'
    else if (trimmedContent.length > CONTENT_MAX)
      next.content = `متن حداکثر ${CONTENT_MAX} کاراکتر است.`

    if (!AUDIENCES.includes(audience)) next.audience = 'مخاطب هدف را انتخاب کنید.'

    const start = fromLocalDateTimeInput(startsAt)
    const end = fromLocalDateTimeInput(endsAt)
    if (start && end && new Date(end).getTime() <= new Date(start).getTime()) {
      next.endsAt = 'زمان پایان باید بعد از زمان شروع باشد.'
    }

    setErrors(next)
    return Object.keys(next).length === 0
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (!validate()) return

    setSubmitting(true)
    try {
      await onSubmit({
        title: title.trim(),
        content: content.trim(),
        badge_text: badgeText.trim() || 'اطلاعیه',
        priority,
        audience,
        starts_at: fromLocalDateTimeInput(startsAt),
        ends_at: fromLocalDateTimeInput(endsAt),
        is_active: isActive,
      })
      onClose()
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={initialData ? 'ویرایش اطلاعیه' : 'ثبت اطلاعیه جدید'}
      description="اطلاعیهٔ فعال در بنر صفحهٔ اصلی نمایش داده می‌شود."
      size="lg"
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={submitting}>
            انصراف
          </Button>
          <Button type="submit" form="announcement-form" loading={submitting}>
            {initialData ? 'ذخیره تغییرات' : 'ثبت اطلاعیه'}
          </Button>
        </>
      }
    >
      <form
        id="announcement-form"
        data-testid="announcement-form"
        onSubmit={handleSubmit}
        noValidate
        className="space-y-4"
      >
        <Field
          label="عنوان اطلاعیه"
          required
          error={errors.title}
          errorTestId="announcement-form-title-error"
          labelAction={
            <span
              data-testid="announcement-title-counter"
              dir="ltr"
              className={`text-meta tabular-nums ${
                title.length > TITLE_MAX ? 'text-danger' : 'text-muted'
              }`}
            >
              {title.length} / {TITLE_MAX}
            </span>
          }
        >
          <Input
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="مثلاً: شروع ثبت‌نام اینترنتی ورودی‌های جدید..."
            maxLength={TITLE_MAX}
            data-autofocus
            data-testid="announcement-form-title"
          />
        </Field>

        <Field
          label="متن کامل اطلاعیه"
          required
          hint="لحن پیشنهادی: رسمی، کوتاه و روشن؛ خبر را در یک یا دو جمله بگویید و از اصطلاح‌های مبهم پرهیز کنید."
          error={errors.content}
          errorTestId="announcement-form-content-error"
          labelAction={
            <span
              data-testid="announcement-content-counter"
              dir="ltr"
              className={`text-meta tabular-nums ${
                content.length > CONTENT_MAX ? 'text-danger' : 'text-muted'
              }`}
            >
              {content.length} / {CONTENT_MAX}
            </span>
          }
        >
          <Textarea
            rows={4}
            value={content}
            onChange={(event) => setContent(event.target.value)}
            placeholder="شرح دقیق خبر یا اطلاعیه..."
            maxLength={CONTENT_MAX}
            data-testid="announcement-form-content"
          />
        </Field>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="برچسب / نشان">
            <Input
              value={badgeText}
              onChange={(event) => setBadgeText(event.target.value)}
              placeholder="مثلاً: فوری، مهم، تقویم آموزشی"
              maxLength={64}
              data-testid="announcement-form-badge"
            />
          </Field>

          <Field label="سطح اولویت">
            <Select
              value={priority}
              onChange={(event) => setPriority(event.target.value)}
              data-testid="announcement-form-priority"
            >
              {PRIORITY_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
        </div>

        <Field
          label="مخاطب هدف"
          required
          hint="در نسخهٔ فعلی، مخاطب برای گزارش و فیلتر مدیریتی ذخیره می‌شود؛ بنر عمومی بر اساس آن محدود نمی‌شود."
          error={errors.audience}
          errorTestId="announcement-form-audience-error"
        >
          <Select
            value={audience}
            onChange={(event) => setAudience(event.target.value)}
            data-testid="announcement-form-audience"
          >
            {AUDIENCE_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
        </Field>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field
            label="انتشار از"
            hint="خالی بگذارید تا بلافاصله منتشر شود."
            error={errors.startsAt}
            errorTestId="announcement-form-starts-error"
          >
            <Input
              type="datetime-local"
              dir="ltr"
              value={startsAt}
              onChange={(event) => setStartsAt(event.target.value)}
              className="text-start"
              data-testid="announcement-form-starts"
            />
          </Field>

          <Field
            label="انتشار تا"
            hint="خالی بگذارید تا بدون پایان بماند."
            error={errors.endsAt}
            errorTestId="announcement-form-ends-error"
          >
            <Input
              type="datetime-local"
              dir="ltr"
              value={endsAt}
              onChange={(event) => setEndsAt(event.target.value)}
              className="text-start"
              data-testid="announcement-form-ends"
            />
          </Field>
        </div>

        <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border border-borderSubtle px-3 py-2">
          <input
            type="checkbox"
            checked={isActive}
            onChange={(event) => setIsActive(event.target.checked)}
            className="h-5 w-5 rounded border-kntu-gray-300 text-kntu-navy focus:ring-kntu-navy dark:border-night-border"
          />
          <span className="text-sm font-medium text-ink">
            نمایش در بنر صفحهٔ اصلی (فعال)
          </span>
        </label>
      </form>
    </Modal>
  )
}
