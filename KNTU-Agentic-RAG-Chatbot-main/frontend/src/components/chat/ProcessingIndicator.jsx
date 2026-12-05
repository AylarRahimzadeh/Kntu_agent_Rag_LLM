import { useEffect, useState } from 'react'
import { CheckIcon } from '@heroicons/react/24/solid'
import { CpuChipIcon } from '@heroicons/react/24/outline'
import Spinner from '../ui/Spinner'

const STEPS = [
  'تحلیل پرسش و تشخیص نیت',
  'بازنویسی و گسترش پرس‌وجو',
  'بازیابی ترکیبی (BM25 + برداری)',
  'بازرتبه‌بندی با Cross-Encoder',
  'سنتز پاسخ مستند',
]

function Dots() {
  return (
    <span className="inline-flex items-center gap-1 text-kntu-navy dark:text-kntu-navyLight">
      <span className="typing-dot" />
      <span className="typing-dot" />
      <span className="typing-dot" />
    </span>
  )
}

function AgentThinking() {
  const [active, setActive] = useState(0)
  useEffect(() => {
    const id = setInterval(() => setActive((a) => Math.min(a + 1, STEPS.length - 1)), 340)
    return () => clearInterval(id)
  }, [])

  return (
    <div className="flex justify-end animate-fadeIn">
      <div className="bg-white dark:bg-night-850 border border-kntu-gray-200 dark:border-night-border rounded-2xl rounded-tr-sm px-4 py-3 border-l-4 border-l-kntu-navyLight w-full max-w-sm">
        <div className="flex items-center gap-2 mb-3">
          <CpuChipIcon className="h-4 w-4 text-kntu-navyLight" />
          <span className="text-sm font-medium text-kntu-gray-900 dark:text-night-text">پردازش چند-عاملی</span>
        </div>
        <div className="space-y-2">
          {STEPS.map((s, i) => (
            <div key={i} className="flex items-center gap-2 text-xs transition-opacity duration-250" style={{ opacity: i <= active ? 1 : 0.45 }}>
              {i < active ? (
                <CheckIcon className="h-4 w-4 text-kntu-green flex-shrink-0" />
              ) : i === active ? (
                <Spinner size="sm" className="text-kntu-navyLight flex-shrink-0" />
              ) : (
                <span className="h-4 w-4 rounded-full border border-kntu-gray-300 dark:border-night-600 inline-block flex-shrink-0" />
              )}
              <span className={i <= active ? 'text-kntu-gray-900 dark:text-night-text' : 'text-kntu-gray-600 dark:text-night-muted'}>
                {s}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

export default function ProcessingIndicator({ mode = 'rag' }) {
  if (mode === 'multi') return <AgentThinking />
  return (
    <div className="flex justify-end animate-fadeIn">
      <div className="bg-white dark:bg-night-850 border border-kntu-gray-200 dark:border-night-border rounded-2xl rounded-tr-sm px-4 py-3 flex items-center gap-3 border-l-4 border-l-kntu-navy dark:border-l-kntu-navyLight">
        <Dots />
        <span className="text-kntu-gray-600 dark:text-night-muted text-sm">در حال پردازش...</span>
      </div>
    </div>
  )
}
