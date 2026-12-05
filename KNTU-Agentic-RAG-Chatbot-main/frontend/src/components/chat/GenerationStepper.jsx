import { useEffect, useState } from 'react'
import { CheckIcon } from '@heroicons/react/24/solid'
import { CpuChipIcon } from '@heroicons/react/24/outline'
import Spinner from '../ui/Spinner'

/**
 * Live "system stages" shown while an answer is being produced.
 *
 * Compact, lightweight visual (small check / spinner / hollow dot per row) —
 * it lives inside the assistant bubble, so it carries no heavy box of its own.
 *
 * Stages (kept in sync with the backend):
 *   1. تحلیل پرسش و تشخیص نیت        — symbolic, auto-ticks (~0.5s)
 *   2. بازنویسی و گسترش پرس‌وجو      — symbolic, auto-ticks (~1.1s)
 *   3. بازیابی ترکیبی و بازرتبه‌بندی — REAL: active until /search returns sources
 *   4. سنتز پاسخ مستند              — REAL: spinner during TTFT, done on first token
 *
 * Driven by `phase` ('retrieving' | 'synthesizing' | 'streaming') and the
 * presence of `sources`. The retrieved-source card is rendered by the parent
 * BELOW this stepper, so it never reorders relative to the answer.
 */
export default function GenerationStepper({ phase, sources }) {
  // Symbolic stages 1 & 2 tick on a short timer so the flow feels alive even
  // before the backend responds. (Real intent/rewrite logic comes later.)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    const t1 = setTimeout(() => setTick(1), 500)
    const t2 = setTimeout(() => setTick(2), 1100)
    return () => { clearTimeout(t1); clearTimeout(t2) }
  }, [])

  const hasSources = sources != null

  const steps = [
    {
      label: 'تحلیل پرسش و تشخیص نیت',
      state: tick >= 1 ? 'done' : 'active',
      simulated: true,
    },
    {
      label: 'بازنویسی و گسترش پرس‌وجو',
      state: tick >= 2 ? 'done' : tick >= 1 ? 'active' : 'pending',
      simulated: true,
    },
    {
      label: 'بازیابی ترکیبی و بازرتبه‌بندی',
      state: hasSources ? 'done' : tick >= 2 ? 'active' : 'pending',
    },
    {
      label: 'سنتز پاسخ مستند',
      state: phase === 'streaming' ? 'done' : phase === 'synthesizing' ? 'active' : 'pending',
    },
  ]

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <CpuChipIcon className="h-4 w-4 text-kntu-navyLight" aria-hidden="true" />
        <span className="text-sm font-medium text-ink">مراحل پردازش سامانه</span>
        <span
          className="rounded-full bg-surfaceMuted px-2 py-0.5 text-meta text-muted"
          title="دو مرحلهٔ نخست برای نمایش جریان کار شبیه‌سازی می‌شوند؛ مراحل بازیابی و سنتز به رخداد واقعی متصل‌اند."
        >
          دو مرحلهٔ اول نمایشی
        </span>
      </div>
      <div className="space-y-2">
        {steps.map((s, i) => (
          <div
            key={i}
            className="flex items-center gap-2 text-meta transition-opacity duration-250"
            style={{ opacity: s.state === 'pending' ? 0.45 : 1 }}
          >
            {s.state === 'done' ? (
              <CheckIcon className="h-4 w-4 flex-shrink-0 text-success" aria-hidden="true" />
            ) : s.state === 'active' ? (
              <Spinner size="sm" className="flex-shrink-0 text-kntu-navyLight" />
            ) : (
              <span className="inline-block h-4 w-4 flex-shrink-0 rounded-full border border-border" aria-hidden="true" />
            )}
            <span className={s.state === 'pending' ? 'text-muted' : 'text-ink'}>
              {s.label}
            </span>
            {s.simulated && (
              <span className="rounded bg-surfaceMuted px-1.5 py-0.5 text-meta text-muted">نمایشی</span>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
