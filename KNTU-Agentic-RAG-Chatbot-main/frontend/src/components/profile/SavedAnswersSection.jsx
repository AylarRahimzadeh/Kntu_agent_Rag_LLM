import { useMemo, useState } from 'react'
import {
  ArrowPathIcon,
  BookmarkIcon,
  ArrowTopRightOnSquareIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  MagnifyingGlassIcon,
  TrashIcon,
} from '@heroicons/react/24/outline'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import Card from '../ui/Card'
import ConfirmDialog from '../ui/ConfirmDialog'
import EmptyState from '../ui/EmptyState'
import { Field, Input } from '../ui/Field'
import IconButton from '../ui/IconButton'
import Markdown from '../ui/Markdown'
import Modal from '../ui/Modal'
import Skeleton from '../ui/Skeleton'
import SectionHeading from './SectionHeading'
import { useToast } from '../../context/ToastContext'
import useResource from '../../hooks/useResource'
import * as authService from '../../services/authService'
import { formatFaDate, sourceCaption, sourceTitle } from '../../utils/profile'
import { toPersianDigits } from '../../utils/jalali'

function matches(item, query) {
  if (!query) return true
  const haystack = [
    item.question,
    item.answer,
    item.doc_version,
    ...(item.sources || []).flatMap((source) => [sourceTitle(source), sourceCaption(source)]),
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase()
  return haystack.includes(query.toLowerCase())
}

export default function SavedAnswersSection() {
  const toast = useToast()
  const answersResource = useResource(() => authService.getSavedAnswers())
  const answers = Array.isArray(answersResource.data) ? answersResource.data : []

  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(null)
  const [toDelete, setToDelete] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [result, setResult] = useState('')

  const filtered = useMemo(
    () => answers.filter((item) => matches(item, query.trim())),
    [answers, query]
  )

  const remove = async () => {
    if (!toDelete) return
    setDeleting(true)
    setResult('')
    try {
      await authService.deleteSavedAnswer(toDelete.id)
      toast.success('پاسخ از فهرست ذخیره‌شده‌ها حذف شد')
      setResult('پاسخ انتخاب‌شده از فهرست ذخیره‌شده‌ها حذف شد.')
      setToDelete(null)
      answersResource.reload()
    } catch (err) {
      const detail = err?.response?.data?.detail || 'حذف پاسخ ناموفق بود'
      toast.error(detail)
      setResult(detail)
      setToDelete(null)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <Card className="p-4 sm:p-5" data-testid="profile-saved">
      <SectionHeading
        icon={BookmarkIcon}
        title="پاسخ‌های ذخیره‌شده"
        description="پاسخ‌هایی که در گفتگو نشان کرده‌اید؛ قابل جستجو، مطالعه و حذف."
      />

      <div className="mb-4">
        <Field label="جستجو در پاسخ‌های ذخیره‌شده">
          <Input
            icon={MagnifyingGlassIcon}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="جستجو در پرسش، پاسخ یا منبع…"
            data-testid="saved-search"
          />
        </Field>
      </div>

      {result && (
        <p
          role="status"
          data-testid="saved-result"
          className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300"
        >
          {result}
        </p>
      )}

      {answersResource.loading ? (
        <div className="space-y-2" data-testid="saved-loading">
          {[0, 1, 2].map((index) => (
            <Skeleton key={index} className="h-20 w-full rounded-xl" />
          ))}
        </div>
      ) : answersResource.error ? (
        <div
          data-testid="saved-error"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"
        >
          <div className="flex items-start gap-2">
            <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 flex-shrink-0" aria-hidden="true" />
            <div className="min-w-0">
              <p className="font-medium">دریافت پاسخ‌های ذخیره‌شده ناموفق بود.</p>
              <p className="mt-1 text-xs">این خطا بخش‌های دیگر پروفایل را تحت تأثیر قرار نمی‌دهد.</p>
              <Button
                variant="outline"
                size="md"
                icon={ArrowPathIcon}
                className="mt-3"
                onClick={answersResource.reload}
                data-testid="saved-retry"
              >
                تلاش دوباره
              </Button>
            </div>
          </div>
        </div>
      ) : answers.length === 0 ? (
        <EmptyState
          compact
          icon={BookmarkIcon}
          title="هنوز پاسخی ذخیره نکرده‌اید"
          description="در گفتگو، کنار هر پاسخ دکمهٔ «نشان‌کردن» را بزنید تا اینجا فهرست شود."
        />
      ) : filtered.length === 0 ? (
        <EmptyState
          compact
          icon={MagnifyingGlassIcon}
          title="نتیجه‌ای پیدا نشد"
          description={`برای «${query.trim()}» پاسخی در ذخیره‌شده‌ها نیست.`}
          action={
            <Button variant="outline" size="md" onClick={() => setQuery('')}>
              پاک‌کردن جستجو
            </Button>
          }
        />
      ) : (
        <ul className="space-y-2" data-testid="saved-list">
          {filtered.map((item) => {
            const sourceCount = Array.isArray(item.sources) ? item.sources.length : 0
            return (
              <li
                key={item.id}
                data-testid={`saved-item-${item.id}`}
                className="relative rounded-xl border border-kntu-gray-200 bg-kntu-gray-50/60 p-3.5 pe-14 dark:border-night-border dark:bg-night-900/40"
              >
                <button
                  type="button"
                  onClick={() => setSelected(item)}
                  className="block w-full rounded text-start ui-press"
                  aria-label={`بازکردن پاسخ «${item.question}»`}
                  data-testid={`saved-open-${item.id}`}
                >
                  <span className="line-clamp-2 break-words text-sm font-semibold text-kntu-gray-900 dark:text-night-text">
                    {item.question}
                  </span>
                  <span className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-meta text-kntu-gray-600 dark:text-night-muted">
                    <span>{formatFaDate(item.created_at) || 'بدون تاریخ'}</span>
                    <span className="inline-flex items-center gap-1">
                      <DocumentTextIcon className="h-3.5 w-3.5" aria-hidden="true" />
                      {sourceCount > 0
                        ? `${toPersianDigits(sourceCount)} منبع`
                        : 'بدون منبع'}
                    </span>
                    {item.doc_version && <span>نسخهٔ سند: {item.doc_version}</span>}
                    <span className="inline-flex items-center gap-1 font-medium text-kntu-navy dark:text-kntu-navyLight">
                      <ArrowTopRightOnSquareIcon className="h-3.5 w-3.5" aria-hidden="true" />
                      مشاهده
                    </span>
                  </span>
                </button>
                <div className="absolute end-2 top-2">
                  <IconButton
                    danger
                    icon={TrashIcon}
                    label={`حذف پاسخ «${item.question}»`}
                    onClick={() => setToDelete(item)}
                    data-testid={`saved-delete-${item.id}`}
                  />
                </div>
              </li>
            )
          })}
        </ul>
      )}

      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected?.question || 'پاسخ ذخیره‌شده'}
        description={
          selected
            ? `${formatFaDate(selected.created_at) || 'بدون تاریخ'}${
                selected.doc_version ? ` • نسخهٔ سند: ${selected.doc_version}` : ''
              }`
            : undefined
        }
        size="lg"
        footer={
          <Button variant="secondary" onClick={() => setSelected(null)}>
            بستن پاسخ
          </Button>
        }
      >
        {selected && (
          <div className="space-y-4" data-testid="saved-answer-modal">
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                variant="info"
                label={`${toPersianDigits((selected.sources || []).length)} منبع`}
              />
              {selected.doc_version && (
                <Badge variant="neutral" label={`نسخهٔ ${selected.doc_version}`} />
              )}
            </div>

            <Markdown content={selected.answer || ''} className="text-sm leading-relaxed" />

            {(selected.sources || []).length > 0 && (
              <div className="rounded-xl border border-kntu-gray-200 p-3 dark:border-night-border">
                <h3 className="mb-2 text-sm font-semibold text-kntu-gray-900 dark:text-night-text">
                  منابع این پاسخ
                </h3>
                <ul className="space-y-2">
                  {selected.sources.map((source, index) => (
                    <li
                      key={`${sourceTitle(source)}-${index}`}
                      className="flex items-start gap-2 text-xs leading-relaxed text-kntu-gray-700 dark:text-night-muted"
                    >
                      <span className="mt-0.5 inline-flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-kntu-navy/10 text-meta font-semibold text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight">
                        {toPersianDigits(index + 1)}
                      </span>
                      <span className="min-w-0 break-words">
                        {sourceCaption(source) || `منبع ${toPersianDigits(index + 1)}`}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(toDelete)}
        onClose={() => {
          if (!deleting) setToDelete(null)
        }}
        onConfirm={remove}
        loading={deleting}
        danger
        confirmLabel="حذف پاسخ"
        title="حذف پاسخ ذخیره‌شده"
        message={`آیا پاسخ «${toDelete?.question || ''}» از فهرست ذخیره‌شده‌ها حذف شود؟ این عملیات قابل بازگشت نیست.`}
      />
    </Card>
  )
}
