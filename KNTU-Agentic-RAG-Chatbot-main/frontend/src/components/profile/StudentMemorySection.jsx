import { useState } from 'react'
import {
  ArrowPathIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
  PlusIcon,
  SparklesIcon,
  TrashIcon,
} from '@heroicons/react/24/outline'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import Card from '../ui/Card'
import ConfirmDialog from '../ui/ConfirmDialog'
import EmptyState from '../ui/EmptyState'
import { Field, Input, Select } from '../ui/Field'
import IconButton from '../ui/IconButton'
import Skeleton from '../ui/Skeleton'
import SectionHeading from './SectionHeading'
import { useToast } from '../../context/ToastContext'
import useResource from '../../hooks/useResource'
import * as authService from '../../services/authService'
import {
  FACT_GROUPS,
  factGroupId,
  factKeyLabel,
  factSourceMeta,
  factWhy,
  formatFaDate,
} from '../../utils/profile'

const ADD_KEYS = [
  { value: 'term', label: 'ترم تحصیلی' },
  { value: 'entry_year', label: 'سال ورود' },
  { value: 'major', label: 'رشته تحصیلی' },
  { value: 'units_passed', label: 'واحدهای پاس‌شده' },
  { value: 'status', label: 'وضعیت تحصیلی' },
]

function FactRow({ fact, onDelete }) {
  const source = factSourceMeta(fact.source)
  const deletable = fact.source !== 'admin'

  return (
    <li
      data-testid={`fact-item-${fact.id}`}
      className="rounded-xl border border-kntu-gray-200 bg-kntu-gray-50/60 p-3.5 dark:border-night-border dark:bg-night-900/40"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-xs text-kntu-gray-600 dark:text-night-muted">{factKeyLabel(fact.key)}</p>
          <p className="mt-0.5 break-words text-sm font-semibold text-kntu-gray-900 dark:text-night-text">
            {fact.value}
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          <Badge variant={source.variant} label={source.label} />
          {deletable ? (
            <IconButton
              danger
              icon={TrashIcon}
              label={`حذف «${factKeyLabel(fact.key)}»`}
              onClick={() => onDelete(fact)}
              data-testid={`fact-delete-${fact.id}`}
            />
          ) : (
            <span
              className="inline-flex h-11 w-11 items-center justify-center text-kntu-gray-500 dark:text-night-muted"
              title="این مورد توسط مدیر آموزش ثبت شده و قابل حذف نیست"
            >
              <LockClosedIcon className="h-[18px] w-[18px]" aria-hidden="true" />
            </span>
          )}
        </div>
      </div>

      <p
        data-testid={`fact-why-${fact.id}`}
        className="mt-2 text-xs leading-relaxed text-kntu-gray-600 dark:text-night-muted"
      >
        <span className="font-medium text-kntu-gray-700 dark:text-night-text">
          چرا این را می‌داند؟
        </span>{' '}
        {factWhy(fact)}
      </p>

      <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-meta text-kntu-gray-600 dark:text-night-muted">
        <span>آخرین به‌روزرسانی: {formatFaDate(fact.updated_at) || '—'}</span>
        {fact.expires_term && <span>اعتبار تا ترم: {fact.expires_term}</span>}
      </div>
    </li>
  )
}

export default function StudentMemorySection() {
  const toast = useToast()
  const factsResource = useResource(() => authService.getStudentFacts())
  const facts = Array.isArray(factsResource.data) ? factsResource.data : []
  const deletableCount = facts.filter((fact) => fact.source !== 'admin').length

  const [confirm, setConfirm] = useState(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState('')

  const [newKey, setNewKey] = useState('term')
  const [newValue, setNewValue] = useState('')
  const [addError, setAddError] = useState('')
  const [adding, setAdding] = useState(false)

  const grouped = FACT_GROUPS.map((group) => ({
    ...group,
    items: facts.filter((fact) => factGroupId(fact.key) === group.id),
  })).filter((group) => group.items.length > 0)

  const deleteOne = async () => {
    if (!confirm || confirm.type !== 'one') return
    setBusy(true)
    setResult('')
    try {
      await authService.deleteStudentFact(confirm.fact.id)
      toast.success('مورد از حافظه حذف شد')
      setResult('مورد انتخاب‌شده از حافظهٔ دانشجو حذف شد.')
      setConfirm(null)
      factsResource.reload()
    } catch (err) {
      const detail = err?.response?.data?.detail || 'حذف مورد ناموفق بود'
      toast.error(detail)
      setResult(detail)
      setConfirm(null)
    } finally {
      setBusy(false)
    }
  }

  const clearAll = async () => {
    setBusy(true)
    setResult('')
    try {
      const response = await authService.clearAllStudentFacts()
      toast.success(response?.message || 'حافظهٔ شخصی پاک شد')
      setResult(
        'موارد شخصی و استنباط‌شده پاک شدند. موارد ثبت‌شده توسط مدیر آموزش دست‌نخورده ماندند.'
      )
      setConfirm(null)
      factsResource.reload()
    } catch (err) {
      const detail = err?.response?.data?.detail || 'پاک‌سازی حافظه ناموفق بود'
      toast.error(detail)
      setResult(detail)
      setConfirm(null)
    } finally {
      setBusy(false)
    }
  }

  const addFact = async (event) => {
    event.preventDefault()
    const value = newValue.trim()
    if (!value) {
      setAddError('مقدار را وارد کنید.')
      return
    }
    setAddError('')
    setAdding(true)
    try {
      await authService.addStudentFact({ key: newKey, value, source: 'declared' })
      toast.success('مورد جدید به حافظه اضافه شد')
      setNewValue('')
      setResult('مورد جدید با منبع «خودتان اعلام کرده‌اید» ثبت شد.')
      factsResource.reload()
    } catch (err) {
      const detail = err?.response?.data?.detail || 'ثبت مورد جدید ناموفق بود'
      setAddError(detail)
      toast.error(detail)
    } finally {
      setAdding(false)
    }
  }

  return (
    <Card className="p-4 sm:p-5" data-testid="profile-memory">
      <SectionHeading
        icon={SparklesIcon}
        title="حافظهٔ دانشجو"
        description="آنچه دستیار برای شخصی‌سازی پاسخ‌ها دربارهٔ شما می‌داند؛ منبع هر مورد مشخص است."
        action={
          <Button
            variant="outline"
            size="md"
            icon={TrashIcon}
            disabled={deletableCount === 0}
            onClick={() => setConfirm({ type: 'all' })}
            data-testid="memory-clear-all"
          >
            پاک‌سازی حافظهٔ شخصی
          </Button>
        }
      />

      <p className="mb-4 rounded-lg border border-kntu-gray-200 bg-kntu-gray-50 px-3 py-2 text-xs leading-relaxed text-kntu-gray-700 dark:border-night-border dark:bg-night-800 dark:text-night-muted">
        مواردی که با نشان «ثبت‌شده توسط مدیر» مشخص شده‌اند بخشی از پروندهٔ رسمی آموزش هستند و با
        «پاک‌سازی حافظهٔ شخصی» حذف نمی‌شوند.
      </p>

      {result && (
        <p
          role="status"
          data-testid="memory-result"
          className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300"
        >
          {result}
        </p>
      )}

      {factsResource.loading ? (
        <div className="space-y-2" data-testid="memory-loading">
          {[0, 1, 2].map((index) => (
            <Skeleton key={index} className="h-24 w-full rounded-xl" />
          ))}
        </div>
      ) : factsResource.error ? (
        <div
          data-testid="memory-error"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"
        >
          <div className="flex items-start gap-2">
            <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 flex-shrink-0" aria-hidden="true" />
            <div className="min-w-0">
              <p className="font-medium">دریافت حافظهٔ دانشجو ناموفق بود.</p>
              <p className="mt-1 text-xs">اتصال را بررسی کنید؛ سایر بخش‌های پروفایل مستقل هستند.</p>
              <Button
                variant="outline"
                size="md"
                icon={ArrowPathIcon}
                className="mt-3"
                onClick={factsResource.reload}
                data-testid="memory-retry"
              >
                تلاش دوباره
              </Button>
            </div>
          </div>
        </div>
      ) : facts.length === 0 ? (
        <EmptyState
          compact
          icon={SparklesIcon}
          title="حافظه خالی است"
          description="هنوز موردی دربارهٔ شما ثبت نشده است. می‌توانید یک مورد اعلامی اضافه کنید."
        />
      ) : (
        <div className="space-y-5">
          {grouped.map((group) => (
            <section key={group.id} data-testid={`memory-group-${group.id}`} aria-label={group.label}>
              <div className="mb-2 flex flex-wrap items-baseline justify-between gap-1">
                <h3 className="text-sm font-semibold text-kntu-gray-900 dark:text-night-text">
                  {group.label}
                </h3>
                <span className="text-meta text-kntu-gray-600 dark:text-night-muted">
                  {group.items.length} مورد
                </span>
              </div>
              <ul className="space-y-2">
                {group.items.map((fact) => (
                  <FactRow
                    key={fact.id}
                    fact={fact}
                    onDelete={(item) => setConfirm({ type: 'one', fact: item })}
                  />
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}

      <form
        onSubmit={addFact}
        className="mt-5 border-t border-kntu-gray-200 pt-4 dark:border-night-border"
        data-testid="memory-add-form"
      >
        <p className="mb-2 text-xs font-medium text-kntu-gray-700 dark:text-night-text">
          افزودن مورد اعلامی
        </p>
        <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_auto] sm:items-end">
          <Field label="موضوع">
            <Select
              value={newKey}
              onChange={(event) => setNewKey(event.target.value)}
              data-testid="memory-add-key"
            >
              {ADD_KEYS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="مقدار" error={addError} errorTestId="memory-add-error">
            <Input
              value={newValue}
              onChange={(event) => {
                setNewValue(event.target.value)
                setAddError('')
              }}
              placeholder="مثلاً ترم ۵ یا ورودی ۱۴۰۲"
              data-testid="memory-add-value"
            />
          </Field>
          <Button
            type="submit"
            variant="secondary"
            icon={PlusIcon}
            loading={adding}
            className="sm:mb-0"
            data-testid="memory-add-submit"
          >
            افزودن
          </Button>
        </div>
      </form>

      <ConfirmDialog
        open={Boolean(confirm)}
        onClose={() => {
          if (!busy) setConfirm(null)
        }}
        onConfirm={confirm?.type === 'all' ? clearAll : deleteOne}
        loading={busy}
        danger
        confirmLabel={confirm?.type === 'all' ? 'پاک‌سازی حافظه' : 'حذف مورد'}
        title={confirm?.type === 'all' ? 'پاک‌سازی حافظهٔ شخصی' : 'حذف از حافظهٔ دانشجو'}
        message={
          confirm?.type === 'all'
            ? 'همهٔ مواردی که خودتان اعلام کرده‌اید یا دستیار استنباط کرده است پاک می‌شوند. موارد ثبت‌شده توسط مدیر آموزش دست‌نخورده می‌مانند.'
            : `آیا «${confirm?.fact ? factKeyLabel(confirm.fact.key) : ''}» از حافظهٔ دانشجو حذف شود؟ این عملیات قابل بازگشت نیست.`
        }
      />
    </Card>
  )
}
