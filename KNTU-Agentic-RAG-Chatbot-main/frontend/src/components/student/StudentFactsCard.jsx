import { useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'motion/react'
import {
  TrashIcon,
  PlusIcon,
  ShieldCheckIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'
import Card from '../ui/Card'
import Button from '../ui/Button'
import Badge from '../ui/Badge'
import { useToast } from '../../context/ToastContext'
import * as authService from '../../services/authService'

export default function StudentFactsCard() {
  const toast = useToast()
  const [facts, setFacts] = useState([])
  const [loading, setLoading] = useState(true)

  const [newKey, setNewKey] = useState('term')
  const [newValue, setNewValue] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const loadFacts = () => {
    authService
      .getStudentFacts()
      .then(setFacts)
      .catch(() => toast.error('خطا در دریافت حافظه دانشجو'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadFacts()
  }, [])

  const handleAddFact = async (e) => {
    e.preventDefault()
    if (!newValue.trim()) return

    setSubmitting(true)
    try {
      await authService.addStudentFact({
        key: newKey,
        value: newValue.trim(),
        source: 'declared',
      })
      toast.success('اطلاعات با موفقیت به حافظه اضافه شد.')
      setNewValue('')
      loadFacts()
    } catch {
      toast.error('ثبت اطلاعات با خطا مواجه شد.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleDeleteFact = async (id, source) => {
    if (source === 'admin') {
      toast.error('اطلاعات رسمی آموزش قابل حذف نیستند.')
      return
    }
    try {
      await authService.deleteStudentFact(id)
      toast.success('مورد با موفقیت از حافظه حذف شد.')
      loadFacts()
    } catch {
      toast.error('حذف اطلاعات با خطا مواجه شد.')
    }
  }

  const handleClearAll = async () => {
    try {
      await authService.clearAllStudentFacts()
      toast.success('حافظه اظهاری با موفقیت پاکسازی شد.')
      loadFacts()
    } catch {
      toast.error('پاکسازی حافظه با خطا مواجه شد.')
    }
  }

  const KEY_LABELS = {
    term: 'ترم تحصیلی',
    entry_year: 'سال ورود',
    major: 'رشته تحصیلی',
    units_passed: 'واحدهای پاس‌شده',
    status: 'وضعیت مشروطی/تحصیلی',
  }

  return (
    <Card className="p-6 space-y-5">
      <div className="flex items-center justify-between border-b border-kntu-gray-100 dark:border-night-border pb-3">
        <div className="flex items-center gap-2">
          <SparklesIcon className="h-5 w-5 text-kntu-navy dark:text-kntu-navyLight" />
          <h3 className="font-bold text-base text-kntu-gray-900 dark:text-night-text">
            آنچه دستیار درباره شما می‌داند (حافظه دانشجو)
          </h3>
        </div>
        {facts.some((f) => f.source !== 'admin') && (
          <Button variant="outline" onClick={handleClearAll} className="text-xs text-red-600 dark:text-red-400 border-red-200 dark:border-red-900 hover:bg-red-50 dark:hover:bg-red-950/40">
            پاکسازی حافظه شخصی
          </Button>
        )}
      </div>

      <p className="text-xs text-kntu-gray-600 dark:text-night-muted leading-relaxed">
        این اطلاعات برای شخصی‌سازی پاسخ‌ها و انتخاب صحیح آیین‌نامه مربوط به شما استفاده می‌شود. اطلاعات رسمی آموزش (با نشان تایید) قابل تغییر توسط دانشجو نیستند.
      </p>

      {/* Facts List */}
      <div className="space-y-2">
        {loading ? (
          <div className="text-xs text-kntu-gray-500 py-4 text-center">در حال بارگذاری...</div>
        ) : facts.length === 0 ? (
          <div className="text-xs text-kntu-gray-500 py-4 text-center bg-kntu-gray-50 dark:bg-night-900 rounded-xl">
            هیچ اطلاعاتی در حافظه ثبت نشده است.
          </div>
        ) : (
          <AnimatePresence>
            {facts.map((f) => (
              <motion.div
                key={f.id}
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                exit={{ opacity: 0, height: 0, scale: 0.95 }}
                transition={{ duration: 0.2 }}
                className="overflow-hidden"
              >
                <div className="flex items-center justify-between p-3 rounded-xl border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50/50 dark:bg-night-900/50 text-xs">
                  <div className="flex items-center gap-3">
                    <span className="font-semibold text-kntu-gray-700 dark:text-night-muted">
                      {KEY_LABELS[f.key] || f.key}:
                    </span>
                    <span className="font-bold text-kntu-gray-900 dark:text-night-text">
                      {f.value}
                    </span>
                    {f.source === 'admin' ? (
                      <span className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-md bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-400 font-medium">
                        <ShieldCheckIcon className="h-3 w-3" />
                        رسمی آموزش
                      </span>
                    ) : (
                      <span className="text-xs px-2 py-0.5 rounded-md bg-kntu-gray-200 dark:bg-night-800 text-kntu-gray-600 dark:text-night-muted">
                        اظهارشده
                      </span>
                    )}
                  </div>

                  {f.source !== 'admin' && (
                    <button
                      type="button"
                      onClick={() => handleDeleteFact(f.id, f.source)}
                      aria-label={`حذف حافظهٔ «${KEY_LABELS[f.key] || f.key}: ${f.value}»`}
                      className="p-1 rounded-lg text-red-500 hover:bg-red-50 dark:hover:bg-red-950/40 transition-colors"
                    >
                      <TrashIcon className="h-4 w-4" aria-hidden="true" />
                    </button>
                  )}
                </div>
              </motion.div>
            ))}
          </AnimatePresence>
        )}
      </div>

      {/* Add Fact Form */}
      <form onSubmit={handleAddFact} className="flex flex-col sm:flex-row items-center gap-3 pt-2">
        <select
          value={newKey}
          onChange={(e) => setNewKey(e.target.value)}
          className="w-full sm:w-1/3 text-xs p-2.5 rounded-xl border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50 dark:bg-night-900 text-kntu-gray-900 dark:text-night-text focus:outline-none focus:border-kntu-navy"
        >
          <option value="term">ترم تحصیلی</option>
          <option value="entry_year">سال ورود</option>
          <option value="major">رشته تحصیلی</option>
          <option value="units_passed">واحدهای پاس‌شده</option>
          <option value="status">وضعیت مشروطی/تحصیلی</option>
        </select>

        <input
          type="text"
          value={newValue}
          onChange={(e) => setNewValue(e.target.value)}
          placeholder="مقدار (مثلاً ترم ۵ یا ورودی ۱۴۰۲)..."
          className="w-full sm:w-2/3 text-xs p-2.5 rounded-xl border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50 dark:bg-night-900 text-kntu-gray-900 dark:text-night-text focus:outline-none focus:border-kntu-navy"
        />

        <Button type="submit" variant="primary" disabled={submitting} className="w-full sm:w-auto text-xs whitespace-nowrap flex items-center justify-center gap-1">
          <PlusIcon className="h-4 w-4" />
          <span>افزودن</span>
        </Button>
      </form>
    </Card>
  )
}
