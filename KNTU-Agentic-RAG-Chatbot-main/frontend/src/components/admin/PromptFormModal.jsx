import { useEffect, useState } from 'react'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import { Field, Input, Textarea, Select } from '../ui/Field'

const CATEGORY_OPTIONS = [
  'آیین‌نامه آموزشی',
  'ثبت‌نام و انتخاب واحد',
  'امتحانات و نمرات',
  'شهریه و امور مالی',
  'مرخصی و حذف ترم',
  'عمومی',
]

export default function PromptFormModal({ open, mode = 'create', prompt = null, onClose, onSubmit }) {
  const [promptText, setPromptText] = useState('')
  const [category, setCategory] = useState('آیین‌نامه آموزشی')
  const [customCategory, setCustomCategory] = useState('')
  const [displayOrder, setDisplayOrder] = useState(0)
  const [isActive, setIsActive] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})

  useEffect(() => {
    if (open) {
      setError('')
      setFieldErrors({})
      if (mode === 'edit' && prompt) {
        setPromptText(prompt.prompt_text || '')
        if (CATEGORY_OPTIONS.includes(prompt.category)) {
          setCategory(prompt.category)
          setCustomCategory('')
        } else {
          setCategory('دیگر')
          setCustomCategory(prompt.category || '')
        }
        setDisplayOrder(prompt.display_order ?? 0)
        setIsActive(prompt.is_active ?? true)
      } else {
        setPromptText('')
        setCategory('آیین‌نامه آموزشی')
        setCustomCategory('')
        setDisplayOrder(0)
        setIsActive(true)
      }
    }
  }, [open, mode, prompt])

  const handleSubmit = async (e) => {
    e.preventDefault()
    const text = promptText.trim()
    const nextErrors = {}

    if (!text) nextErrors.promptText = 'متن پرسش نمی‌تواند خالی باشد.'
    if (!category) nextErrors.category = 'دسته‌بندی را انتخاب کنید.'
    if (category === 'دیگر' && !customCategory.trim()) {
      nextErrors.customCategory = 'نام دستهٔ جدید را وارد کنید.'
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors)
      setError('')
      return
    }

    const finalCategory = category === 'دیگر' ? customCategory.trim() : category

    setSubmitting(true)
    setError('')
    setFieldErrors({})
    try {
      await onSubmit({
        prompt_text: text,
        category: finalCategory,
        display_order: Number(displayOrder) || 0,
        is_active: isActive,
      })
      onClose()
    } catch (err) {
      setError(err?.response?.data?.detail || 'خطا در ثبت اطلاعات')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={mode === 'edit' ? 'ویرایش پرسش متداول' : 'افزودن پرسش متداول جدید'}
      description="این پرسش در صفحهٔ دانشجو به‌عنوان پیشنهاد نمایش داده می‌شود."
      size="md"
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={submitting}>
            انصراف
          </Button>
          <Button
            type="submit"
            form="prompt-form"
            loading={submitting}
            data-testid="prompt-form-submit"
          >
            {mode === 'edit' ? 'ذخیره تغییرات' : 'افزودن پرسش'}
          </Button>
        </>
      }
    >
      <form
        id="prompt-form"
        onSubmit={handleSubmit}
        className="space-y-4"
        data-testid="prompt-form"
        noValidate
      >
        {error && (
          <div
            role="alert"
            className="rounded-lg border border-danger bg-red-50 p-3 text-xs text-danger dark:bg-red-950/40"
          >
            {error}
          </div>
        )}

        <Field
          label="متن پرسش"
          required
          error={fieldErrors.promptText}
          errorTestId="prompt-form-text-error"
        >
          <Textarea
            rows={3}
            value={promptText}
            onChange={(e) => {
              setPromptText(e.target.value)
              if (fieldErrors.promptText) {
                setFieldErrors((previous) => ({ ...previous, promptText: undefined }))
              }
            }}
            placeholder="مثلاً: حداقل واحد لازم برای فارغ‌التحصیلی چقدر است؟"
            data-autofocus
            data-testid="prompt-form-text"
          />
        </Field>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field
            label="دسته‌بندی"
            required
            error={fieldErrors.category}
            errorTestId="prompt-form-category-error"
          >
            <Select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value)
                if (fieldErrors.category) {
                  setFieldErrors((previous) => ({ ...previous, category: undefined }))
                }
              }}
              data-testid="prompt-form-category"
            >
              {CATEGORY_OPTIONS.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
              <option value="دیگر">سایر دسته‌ها...</option>
            </Select>
          </Field>

          {category === 'دیگر' && (
            <Field
              label="نام دسته جدید"
              required
              error={fieldErrors.customCategory}
              errorTestId="prompt-form-custom-category-error"
            >
              <Input
                value={customCategory}
                onChange={(e) => {
                  setCustomCategory(e.target.value)
                  if (fieldErrors.customCategory) {
                    setFieldErrors((previous) => ({ ...previous, customCategory: undefined }))
                  }
                }}
                placeholder="دسته‌بندی سفارشی"
                data-testid="prompt-form-custom-category"
              />
            </Field>
          )}

          <Field label="ترتیب نمایش (اولویت)">
            <Input
              type="number"
              min="0"
              value={displayOrder}
              onChange={(e) => setDisplayOrder(e.target.value)}
              data-testid="prompt-form-order"
            />
          </Field>
        </div>

        <div className="flex items-center gap-3 pt-1">
          <input
            id="isActiveCheck"
            type="checkbox"
            checked={isActive}
            onChange={(e) => setIsActive(e.target.checked)}
            className="h-4 w-4 rounded border-kntu-gray-300 text-kntu-navy focus:ring-kntu-navy dark:border-night-border dark:bg-night-900"
          />
          <label htmlFor="isActiveCheck" className="cursor-pointer text-sm font-medium text-ink">
            فعال و قابل نمایش برای دانشجویان
          </label>
        </div>
      </form>
    </Modal>
  )
}
