import { useEffect, useState } from 'react'
import { BookmarkIcon, TrashIcon } from '@heroicons/react/24/outline'
import Card from '../ui/Card'
import { useToast } from '../../context/ToastContext'
import * as authService from '../../services/authService'

const FA_DIGITS = '۰۱۲۳۴۵۶۷۸۹'

function toFa(value) {
  return String(value ?? '').replace(/\d/g, (d) => FA_DIGITS[Number(d)])
}

function sourceBasis(sources) {
  const seen = new Set()
  const items = []
  for (const source of sources || []) {
    const title = source.regulation_title || source.doc_name
    const year = source.regulation_year
    const key = `${title}|${year || ''}`
    if (!title || seen.has(key)) continue
    seen.add(key)
    items.push({ title, year })
  }
  return items
}

export default function SavedAnswersCard() {
  const toast = useToast()
  const [answers, setAnswers] = useState([])
  const [loading, setLoading] = useState(true)

  const loadAnswers = () => {
    authService
      .getSavedAnswers()
      .then(setAnswers)
      .catch(() => toast.error('خطا در دریافت پاسخ‌های نشان‌شده'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadAnswers()
  }, [])

  const handleDelete = async (id) => {
    try {
      await authService.deleteSavedAnswer(id)
      toast.success('پاسخ از لیست نشان‌شده‌ها حذف شد.')
      loadAnswers()
    } catch {
      toast.error('حذف با خطا مواجه شد.')
    }
  }

  return (
    <Card className="p-6 space-y-4">
      <div className="flex items-center gap-2 border-b border-kntu-gray-100 dark:border-night-border pb-3">
        <BookmarkIcon className="h-5 w-5 text-kntu-navy dark:text-kntu-navyLight" />
        <h3 className="font-bold text-base text-kntu-gray-900 dark:text-night-text">
          پاسخ‌های نشان‌شده (Saved Answers)
        </h3>
      </div>

      <div className="space-y-3">
        {loading ? (
          <div className="text-xs text-kntu-gray-500 py-4 text-center">در حال بارگذاری...</div>
        ) : answers.length === 0 ? (
          <div className="text-xs text-kntu-gray-500 py-4 text-center bg-kntu-gray-50 dark:bg-night-900 rounded-xl">
            هیچ پاسخی نشان نشده است.
          </div>
        ) : (
          answers.map((item) => (
            <div
              key={item.id}
              className="p-4 rounded-xl border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50/50 dark:bg-night-900/50 space-y-2 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-bold text-kntu-navy dark:text-kntu-navyLight">
                  {item.question}
                </span>
                <button
                  type="button"
                  onClick={() => handleDelete(item.id)}
                  aria-label={`حذف پاسخ ذخیره‌شده «${item.question}»`}
                  className="p-1 rounded-lg text-red-500 hover:bg-red-50 dark:hover:bg-red-950/40 transition-colors"
                >
                  <TrashIcon className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
              <p className="text-kntu-gray-800 dark:text-night-text leading-relaxed whitespace-pre-line">
                {item.answer}
              </p>
              {sourceBasis(item.sources).length > 0 && (
                <div className="pt-2 border-t border-kntu-gray-200 dark:border-night-border text-xs text-kntu-gray-600 dark:text-night-muted flex flex-wrap gap-x-2 gap-y-1">
                  <span className="font-bold text-kntu-navy dark:text-kntu-navyLight">مبنای پاسخ:</span>
                  {sourceBasis(item.sources).map((basis, idx) => (
                    <span key={`${basis.title}-${basis.year}-${idx}`}>
                      {basis.title}
                      {basis.year ? ` (مصوب ${toFa(basis.year)})` : ''}
                      {idx < sourceBasis(item.sources).length - 1 ? '،' : ''}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </Card>
  )
}
