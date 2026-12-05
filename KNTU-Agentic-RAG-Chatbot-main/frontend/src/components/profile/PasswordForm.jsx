import { useState } from 'react'
import { ExclamationCircleIcon, KeyIcon } from '@heroicons/react/24/outline'
import Button from '../ui/Button'
import { Field, Input } from '../ui/Field'
import { useToast } from '../../context/ToastContext'
import * as authService from '../../services/authService'
import { toPersianDigits } from '../../utils/jalali'
import { passwordLevel, passwordScore } from '../../utils/profile'

const MIN_LENGTH = 8

/**
 * Change-password form shared by both profiles (roadmap 2.7).
 *
 * The strength meter is local and dependency-free: length + mixed case + digit
 * + symbol. Validation is inline; server errors (wrong current password, …)
 * stay inside the card so the user never loses their input.
 */
export default function PasswordForm({ testIdPrefix = 'password' }) {
  const toast = useToast()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [errors, setErrors] = useState({})
  const [backendError, setBackendError] = useState('')
  const [saving, setSaving] = useState(false)

  const score = passwordScore(next)
  const level = passwordLevel(score)
  const meterId = `${testIdPrefix}-strength`

  const validate = () => {
    const nextErrors = {}
    if (!current.trim()) nextErrors.current = 'گذرواژه فعلی را وارد کنید.'
    if (!next) nextErrors.next = 'گذرواژه جدید را وارد کنید.'
    else if (next.length < MIN_LENGTH) {
      nextErrors.next = `گذرواژه جدید باید حداقل ${toPersianDigits(MIN_LENGTH)} کاراکتر باشد.`
    } else if (next === current) {
      nextErrors.next = 'گذرواژه جدید نباید با گذرواژه فعلی یکسان باشد.'
    }
    if (!confirm) nextErrors.confirm = 'تکرار گذرواژه را وارد کنید.'
    else if (confirm !== next) nextErrors.confirm = 'تکرار گذرواژه با گذرواژه جدید مطابقت ندارد.'
    setErrors(nextErrors)
    return Object.keys(nextErrors).length === 0
  }

  const submit = async (event) => {
    event.preventDefault()
    setBackendError('')
    if (!validate()) return
    setSaving(true)
    try {
      await authService.changePassword(current, next)
      toast.success('گذرواژه با موفقیت تغییر کرد')
      setCurrent('')
      setNext('')
      setConfirm('')
      setErrors({})
    } catch (err) {
      const detail = err?.response?.data?.detail || 'تغییر گذرواژه ناموفق بود'
      setBackendError(detail)
      toast.error(detail)
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4" noValidate data-testid={`${testIdPrefix}-form`}>
      <div className="flex items-start gap-2 rounded-lg border border-kntu-gray-200 bg-kntu-gray-50 px-3 py-2 text-xs leading-relaxed text-kntu-gray-700 dark:border-night-border dark:bg-night-800 dark:text-night-muted">
        <KeyIcon className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
        <p>
          برای امنیت حساب، گذرواژه‌ای دست‌کم ۸ کاراکتری با حروف بزرگ و کوچک، رقم و نماد انتخاب
          کنید. پس از تغییر، همین گذرواژه برای ورود بعدی استفاده می‌شود.
        </p>
      </div>

      <Field label="گذرواژه فعلی" error={errors.current} errorTestId={`${testIdPrefix}-current-error`}>
        <Input
          type="password"
          value={current}
          onChange={(event) => {
            setCurrent(event.target.value)
            setErrors((previous) => ({ ...previous, current: undefined }))
          }}
          autoComplete="current-password"
          data-testid={`${testIdPrefix}-current`}
        />
      </Field>

      <Field
        label="گذرواژه جدید"
        error={errors.next}
        errorTestId={`${testIdPrefix}-next-error`}
        hint="حداقل ۸ کاراکتر؛ ترکیب حروف، رقم و نماد قدرت آن را بیشتر می‌کند."
      >
        <Input
          type="password"
          value={next}
          onChange={(event) => {
            setNext(event.target.value)
            setErrors((previous) => ({ ...previous, next: undefined }))
          }}
          autoComplete="new-password"
          aria-describedby={meterId}
          data-testid={`${testIdPrefix}-new`}
        />
      </Field>

      <div data-testid={meterId} data-score={score} className="space-y-1.5">
        <div className="flex gap-1" aria-hidden="true">
          {[0, 1, 2, 3].map((index) => (
            <span
              key={index}
              className={`h-1.5 flex-1 rounded-full ${
                next && index < score ? level.tone : 'bg-kntu-gray-200 dark:bg-night-700'
              }`}
            />
          ))}
        </div>
        <p className={`text-xs font-medium ${next ? level.text : 'text-kntu-gray-600 dark:text-night-muted'}`} aria-live="polite">
          {next ? `قدرت گذرواژه: ${level.label}` : 'قدرت گذرواژه پس از تایپ نمایش داده می‌شود.'}
        </p>
      </div>

      <Field
        label="تکرار گذرواژه جدید"
        error={errors.confirm}
        errorTestId={`${testIdPrefix}-confirm-error`}
      >
        <Input
          type="password"
          value={confirm}
          onChange={(event) => {
            setConfirm(event.target.value)
            setErrors((previous) => ({ ...previous, confirm: undefined }))
          }}
          autoComplete="new-password"
          data-testid={`${testIdPrefix}-confirm`}
        />
      </Field>

      {backendError && (
        <div
          role="alert"
          data-testid={`${testIdPrefix}-backend-error`}
          className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs leading-relaxed text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"
        >
          <ExclamationCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
          <span>{backendError}</span>
        </div>
      )}

      <div className="flex justify-end">
        <Button type="submit" loading={saving} loadingText="در حال ذخیره…" data-testid={`${testIdPrefix}-submit`}>
          تغییر گذرواژه
        </Button>
      </div>
    </form>
  )
}
